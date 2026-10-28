"""
Integrationstests des Prototyps: alle Erweiterungen im Zusammenspiel.

Szenario (vgl. Anforderung): Registrierung, Gruppe in EUR, Beitritt, Demo-Beleg in THB,
Artikelzuordnung, Umrechnung, Salden, Analyse nach Kategorie, Rückzahlung, Ausgleich.
Alle Wechselkurse kommen aus Test-Anbietern – es gibt keine Netzwerkzugriffe.
"""
import re
from datetime import date
from decimal import Decimal

import pytest

from app import create_app, db
from app.currency.rates import RateQuote
from app.currency.service import set_rate_provider
from app.models import Expense, ExchangeRate, Group, Receipt, User
from app.receipts.demo import DemoReceiptExtractor
from app.receipts.providers import set_extractor
from app.upgrades import pending_changes, run_upgrades
from conftest import TEST_PASSWORD, balances_by_name, logout, settlements_for
from legacy_db import create_legacy_db


class FixedRates:
    """Fester Kurs pro Währungspaar; protokolliert die abgefragten Daten."""
    name = 'frankfurter'

    def __init__(self, rates):
        self.rates = rates
        self.calls = []

    def get_rate(self, base, quote, on_date):
        self.calls.append((base, quote, on_date))
        return RateQuote(Decimal(self.rates[(base, quote)]), on_date, self.name)


def register_and_login(client, username):
    client.post('/register', data={'username': username, 'email': f'{username}@example.org',
                                   'password': TEST_PASSWORD, 'password2': TEST_PASSWORD})
    client.post('/login', data={'username': username, 'password': TEST_PASSWORD})


def user_id(app, username):
    with app.app_context():
        return User.query.filter_by(username=username).one().id


# ---------------------------------------------------------------- Gesamtablauf

def test_complete_flow_demo_receipt_in_foreign_currency(client, app, tmp_path):
    app.config['RECEIPT_UPLOAD_DIR'] = str(tmp_path / 'uploads')
    set_extractor(app, DemoReceiptExtractor())
    rates = FixedRates({('THB', 'EUR'): '0.025'})
    set_rate_provider(app, rates)

    # 1.–3. Registrierung, Gruppe in EUR, Beitritt per Einladungscode
    register_and_login(client, 'alice')
    client.post('/groups/create', data={'name': 'Bangkok', 'currency': 'EUR'})
    with app.app_context():
        group = Group.query.one()
        group_id, code = group.id, group.invite_code
        assert group.currency == 'EUR'
    for name in ['bob', 'carol']:
        logout(client)
        register_and_login(client, name)
        assert client.post('/groups/join', data={'invite_code': code}).status_code == 302
    alice, bob, carol = (user_id(app, n) for n in ['alice', 'bob', 'carol'])
    logout(client)
    client.post('/login', data={'username': 'alice', 'password': TEST_PASSWORD})

    # 4. Demo-Beleg in THB verarbeiten (simulierte, gekennzeichnete Erkennung)
    client.post(f'/groups/{group_id}/receipts/demo/baan-thai-thb')
    with app.app_context():
        receipt = Receipt.query.one()
        receipt_id = receipt.id
        assert (receipt.currency, receipt.stated_total_cents, receipt.category) == ('THB', 77000, 'restaurant')
        assert [i.total_cents for i in receipt.items] == [18000, 22000, 12000, 18000, 7000]
    page = client.get(f'/groups/{group_id}/receipts/{receipt_id}').get_data(as_text=True)
    assert 'Simulierte Erkennung (Demo-Modus)' in page and 'Pad Thai' in page

    # 5. Artikel zuordnen (Servicegebühr ohne Zuordnung = anteilig)
    rows = [('Pad Thai', '180.00', 'item', [alice]), ('Green Curry', '220.00', 'item', [bob]),
            ('Mango Sticky Rice', '120.00', 'item', [carol]), ('Singha Beer', '180.00', 'item', [alice, bob]),
            ('Service Charge 10%', '70.00', 'fee', [])]
    data = {'title': 'Baan Thai Restaurant', 'date': '2026-03-12', 'paid_by': str(alice), 'currency': 'THB',
            'receipt_total': '770.00', 'category': 'restaurant', 'action': 'confirm', 'delete_image': '1'}
    for i, (desc, total, kind, users) in enumerate(rows):
        data.update({f'item-{i}-description': desc, f'item-{i}-total': total, f'item-{i}-kind': kind,
                     f'item-{i}-users': [str(u) for u in users]})
    response = client.post(f'/groups/{group_id}/receipts/{receipt_id}/submit', data=data)
    assert response.status_code == 302 and response.headers['Location'].endswith(f'/groups/{group_id}')

    # 6. Umrechnung in EUR zum Belegdatum, Originalbetrag und Kurs nachvollziehbar gespeichert
    assert rates.calls == [('THB', 'EUR', date(2026, 3, 12))]
    with app.app_context():
        expense = Expense.query.one()
        shares = {p.user_id: p.share_cents for p in expense.participants}
        assert (expense.amount_cents, expense.original_currency, expense.original_amount_minor) == (1925, 'THB', 77000)
        assert (Decimal(expense.exchange_rate), expense.rate_date, expense.category) == \
            (Decimal('0.025'), date(2026, 3, 12), 'restaurant')
        # THB-Anteile 297/341/132 (inkl. anteiliger Gebühr) exakt auf 19,25 € verteilt
        assert shares == {alice: 743, bob: 852, carol: 330} and sum(shares.values()) == 1925
        assert db.session.get(Receipt, receipt_id).image_filename is None

    # 7. Salden automatisch aktualisiert
    assert balances_by_name(app, group_id) == {'alice': 1182, 'bob': -852, 'carol': -330}
    page = client.get(f'/groups/{group_id}').get_data(as_text=True)
    assert '19.25 €' in page and '770.00 ฿' in page and '1 THB = 0.025 EUR' in page

    # 8. Analyse berücksichtigt die Ausgabe in der Kategorie Restaurants
    page = client.get(f'/groups/{group_id}/analytics?category=restaurant').get_data(as_text=True)
    assert '19.25 €' in page and 'Restaurants' in page and '100.0 %' in page

    # 9. Rückzahlung (Bob an Alice)
    client.post(f'/groups/{group_id}/settlements/add', data={
        'paid_by': str(bob), 'recipient': str(alice), 'amount': '8.52', 'date': '2026-03-13'})

    # 10. Offene Salden und Ausgleichszahlungen aktualisiert; Rückzahlung ist keine Ausgabe
    assert balances_by_name(app, group_id) == {'alice': 330, 'bob': 0, 'carol': -330}
    assert settlements_for(app, group_id) == [('carol', 'alice', 330)]
    page = client.get(f'/groups/{group_id}/analytics').get_data(as_text=True)
    assert 'Gesamtausgaben' in page and '19.25 €' in page and '8.52 €' in page
    page = client.get(f'/groups/{group_id}/settlements').get_data(as_text=True)
    assert f'paid_by={carol}&amp;recipient={alice}&amp;amount=3.30' in page


def test_jpy_group_flow(client, app):
    set_rate_provider(app, FixedRates({('EUR', 'JPY'): '160'}))
    register_and_login(client, 'aiko')
    client.post('/groups/create', data={'name': 'Tokio', 'currency': 'JPY'})
    with app.app_context():
        group_id, code = Group.query.one().id, Group.query.one().invite_code
    for name in ['ben', 'chen']:
        logout(client)
        register_and_login(client, name)
        client.post('/groups/join', data={'invite_code': code})
    aiko, ben, chen = (user_id(app, n) for n in ['aiko', 'ben', 'chen'])
    logout(client)
    client.post('/login', data={'username': 'aiko', 'password': TEST_PASSWORD})

    client.post(f'/groups/{group_id}/expenses/add', data={
        'title': 'Ramen', 'amount': '3000', 'currency': 'JPY', 'date': '2026-04-02', 'paid_by': str(aiko),
        'split_type': 'equal', 'participants': [str(aiko), str(ben), str(chen)], 'category': 'restaurant'})
    client.post(f'/groups/{group_id}/expenses/add', data={
        'title': 'Souvenir', 'amount': '10.00', 'currency': 'EUR', 'date': '2026-04-03', 'paid_by': str(ben),
        'split_type': 'equal', 'participants': [str(aiko), str(ben)], 'category': 'leisure'})
    with app.app_context():
        assert [e.amount_cents for e in Expense.query.order_by(Expense.id)] == [3000, 1600]

    assert balances_by_name(app, group_id) == {'aiko': 1200, 'ben': -200, 'chen': -1000}
    assert settlements_for(app, group_id) == [('chen', 'aiko', 1000), ('ben', 'aiko', 200)]

    page = client.get(f'/groups/{group_id}/settlements').get_data(as_text=True)
    assert '1000 ¥' in page and '.00 ¥' not in page
    assert f'paid_by={chen}&amp;recipient={aiko}&amp;amount=1000"' in page   # „Als bezahlt eintragen“ ohne Nachkommastellen
    form = client.get(f'/groups/{group_id}/settlements/add?paid_by={chen}&recipient={aiko}&amount=1000').get_data(as_text=True)
    assert 'value="1000"' in form and 'step="1"' in form

    page = client.get(f'/groups/{group_id}/analytics').get_data(as_text=True)
    assert '4600 ¥' in page and '"decimals": 0' in page and '"symbol": "\\u00a5"' in page
    page = client.get(f'/groups/{group_id}').get_data(as_text=True)
    assert '+1200 ¥' in page and '10.00 €' in page


def test_overview_never_sums_currencies(client, app, make_user, make_group, make_expense):
    a = make_user('Alice')
    eur = make_group('EUR-Gruppe', a)
    jpy = make_group('JPY-Gruppe', a, invite_code='jpy-code')
    with app.app_context():
        db.session.get(Group, jpy).currency = 'JPY'
        db.session.commit()
    make_expense(eur, a, 1000, {a: 1000})
    make_expense(jpy, a, 5000, {a: 5000})
    client.post('/login', data={'username': 'Alice', 'password': TEST_PASSWORD})
    page = client.get('/analytics').get_data(as_text=True)
    assert '10.00 €' in page and '5000 ¥' in page
    assert '60.00' not in page and '5010' not in page
    page = client.get('/dashboard').get_data(as_text=True)
    assert '10.00 €' in page and '5000 ¥' in page


def test_demo_exchange_rates_are_labelled(client, app, make_user, make_group):
    app.config['FX_PROVIDER'] = 'demo'
    a = make_user('Alice')
    group_id = make_group('Reise', a)
    client.post('/login', data={'username': 'Alice', 'password': TEST_PASSWORD})
    client.post(f'/groups/{group_id}/expenses/add', data={
        'title': 'Tuk-Tuk', 'amount': '385', 'currency': 'THB', 'date': '2026-03-10', 'paid_by': str(a),
        'split_type': 'equal', 'participants': [str(a)]})
    with app.app_context():
        expense = Expense.query.one()
        assert (expense.amount_cents, expense.rate_source) == (1000, 'demo')  # 385 THB / 38.50
    page = client.get(f'/groups/{group_id}').get_data(as_text=True)
    assert 'Demo-Kurs' in page
    data = client.get(f'/groups/{group_id}/exchange-rate?currency=THB&date=2026-03-10').get_json()
    assert data['source'] == 'demo' and 'Demo-Kurs' in data['source_label']


# ---------------------------------------------------------------- Demo-Daten

def test_seed_demo_data_only_into_empty_database(app):
    from app.demo_data import seed_demo_data
    from app.routes.expenses import calculate_balances
    with app.app_context():
        result = seed_demo_data()
        assert result['groups'] == 3
        for group in Group.query.all():
            balances = dict(calculate_balances(group))
            assert sum(balances.values()) == 0
            for expense in group.expenses:
                assert sum(p.share_cents for p in expense.participants) == expense.amount_cents
        thai = Group.query.filter_by(name='Thailand-Reise').one()
        assert any(e.rate_source == 'demo' for e in thai.expenses)
        with pytest.raises(RuntimeError, match='leere'):
            seed_demo_data()

    client = app.test_client()
    client.post('/login', data={'username': 'anna', 'password': 'demo1234'})
    with app.app_context():
        ids = [g.id for g in Group.query.all()]
    for url in ['/dashboard', '/analytics'] + [f'/groups/{i}' for i in ids] + [f'/groups/{i}/analytics' for i in ids]:
        response = client.get(url)
        assert response.status_code in (200, 302), url


def test_seed_demo_cli_refuses_existing_data(app, make_user):
    make_user('Bestand')
    result = app.test_cli_runner().invoke(args=['seed-demo'])
    assert result.exit_code != 0 and 'leere' in result.output
    with app.app_context():
        assert User.query.count() == 1


# ---------------------------------------------------------------- Migration aller Erweiterungen

def test_full_migration_of_populated_legacy_database(tmp_path):
    db_path = create_legacy_db(tmp_path / 'moneymates.db')
    app = create_app({'TESTING': True, 'SECRET_KEY': 'test', 'WTF_CSRF_ENABLED': False,
                      'SQLALCHEMY_DATABASE_URI': f'sqlite:///{db_path}', 'RECEIPT_UPLOAD_DIR': str(tmp_path / 'up')})
    with app.app_context():
        result = run_upgrades()
        assert result['backup'] and (tmp_path / result['backup'].split('\\')[-1].split('/')[-1]).exists()
        assert {'exchange_rate', 'receipt', 'receipt_item', 'receipt_item_assignment'} <= set(result['created_tables'])
        assert {'Spalte group.currency hinzufügen', 'Spalte expense.category hinzufügen',
                'Spalte expense.original_currency hinzufügen'} <= set(result['added_columns'])
        assert pending_changes() == ([], [])
        assert run_upgrades() == {'created_tables': [], 'added_columns': [], 'backup': None}

        group = db.session.get(Group, 1)
        assert group.currency == 'EUR'
        assert {(e.amount_cents, e.category, e.original_currency) for e in group.expenses} == \
            {(3000, 'other', None), (1000, 'other', None)}
    assert balances_by_name(app, 1) == {'Alice': 500, 'Bob': -500}

    client = app.test_client()
    with client.session_transaction() as session:
        session['_user_id'] = '1'
        session['_fresh'] = True
    for url in ['/dashboard', '/analytics', '/groups/1', '/groups/1/analytics', '/groups/1/receipts',
                '/groups/1/settlements', '/groups/1/expenses/add']:
        assert client.get(url).status_code == 200, url
    with app.app_context():
        db.engine.dispose()


# ---------------------------------------------------------------- Sicherheit auf allen Feature-Seiten

def test_csrf_tokens_on_all_feature_forms(tmp_path):
    from werkzeug.security import generate_password_hash
    from app.models import GroupMember
    app = create_app({'TESTING': True, 'SECRET_KEY': 'csrf', 'SQLALCHEMY_DATABASE_URI': 'sqlite://',
                      'WTF_CSRF_ENABLED': True, 'RECEIPT_UPLOAD_DIR': str(tmp_path / 'up'), 'RECEIPT_PROVIDER': 'demo'})
    with app.app_context():
        db.create_all()
        user = User(username='alice', email='a@x.org', password=generate_password_hash(TEST_PASSWORD))
        db.session.add(user)
        db.session.flush()
        group = Group(name='WG', invite_code='abc', created_by=user.id, currency='EUR')
        db.session.add(group)
        db.session.flush()
        db.session.add(GroupMember(user_id=user.id, group_id=group.id))
        db.session.commit()
        gid = group.id

    client = app.test_client()
    token = re.search(r'name="csrf_token" value="([^"]+)"', client.get('/login').get_data(as_text=True)).group(1)
    client.post('/login', data={'username': 'alice', 'password': TEST_PASSWORD, 'csrf_token': token})

    # Ohne Token wird auch der Demo-Beleg nicht verarbeitet
    client.post(f'/groups/{gid}/receipts/demo/trattoria-eur')
    with app.app_context():
        assert Receipt.query.count() == 0
    page = client.get(f'/groups/{gid}/receipts').get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    client.post(f'/groups/{gid}/receipts/demo/trattoria-eur', data={'csrf_token': token})
    with app.app_context():
        receipt_id = Receipt.query.one().id

    for url in [f'/groups/{gid}', f'/groups/{gid}/receipts', f'/groups/{gid}/receipts/{receipt_id}',
                f'/groups/{gid}/analytics', '/analytics', f'/groups/{gid}/expenses/add']:
        page = client.get(url).get_data(as_text=True)
        for form in re.findall(r'<form[^>]*method="post"[^>]*>(.*?)</form>', page, flags=re.S | re.I):
            assert 'name="csrf_token"' in form, url


def test_receipt_images_protected_across_groups(client, app, tmp_path, make_user, make_group):
    app.config['RECEIPT_UPLOAD_DIR'] = str(tmp_path / 'up')
    set_extractor(app, DemoReceiptExtractor())
    a = make_user('Alice')
    m = make_user('Mallory')
    group_a = make_group('A', a)
    make_group('M', m, invite_code='m-code')
    client.post('/login', data={'username': 'Alice', 'password': TEST_PASSWORD})
    client.post(f'/groups/{group_a}/receipts/demo/familymart-jpy')
    with app.app_context():
        receipt_id = Receipt.query.one().id
    assert client.get(f'/groups/{group_a}/receipts/{receipt_id}/image').status_code == 200
    logout(client)
    client.post('/login', data={'username': 'Mallory', 'password': TEST_PASSWORD})
    assert client.get(f'/groups/{group_a}/receipts/{receipt_id}/image').status_code == 302
    assert client.get('/static/demo/receipts/demo-familymart-jpy.png').status_code == 200  # Demo-Bilder sind öffentlich
