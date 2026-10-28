"""Tests für die Mehrwährungsunterstützung (feature/multi-currency)."""
import urllib.error
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app import create_app, db
from app.currency.money import (allocate, convert_minor, format_money, format_rate, from_minor,
                                normalize_rate, parse_minor, parse_rate)
from app.currency.rates import FrankfurterProvider, RateQuote, RateUnavailable
from app.currency.service import get_exchange_rate, set_rate_provider
from app.models import ExchangeRate, Expense, Group
from app.upgrades import run_upgrades
from conftest import login, logout, balances_by_name, settlements_for
from legacy_db import create_legacy_db


class FakeProvider:
    """Kursanbieter für Tests: feste Kurse, zählt Aufrufe, kann Ausfälle simulieren."""
    name = 'frankfurter'

    def __init__(self, rates=None, rate_date=None, fail=False):
        self.rates = rates or {}
        self.rate_date = rate_date
        self.fail = fail
        self.calls = []

    def get_rate(self, base, quote, on_date):
        self.calls.append((base, quote, on_date))
        if self.fail:
            raise RateUnavailable('Kursanbieter ist nicht erreichbar.')
        if (base, quote) not in self.rates:
            raise RateUnavailable(f'Für {base}/{quote} veröffentlicht der Anbieter keinen Kurs.')
        return RateQuote(Decimal(self.rates[(base, quote)]), self.rate_date or on_date, self.name)


@pytest.fixture
def fx(app):
    provider = FakeProvider({('THB', 'EUR'): '0.025', ('USD', 'EUR'): '0.9', ('EUR', 'JPY'): '162.03'})
    set_rate_provider(app, provider)
    return provider


@pytest.fixture
def wg(make_user, make_group):
    alice = make_user('Alice')
    bob = make_user('Bob')
    return alice, bob, make_group('Reise', alice, [bob])


def _post_expense(client, group_id, **data):
    payload = {'title': 'Test', 'date': '2025-03-14', 'split_type': 'equal'}
    payload.update(data)
    return client.post(f'/groups/{group_id}/expenses/add', data=payload)


# ---------------------------------------------------------------- Geldarithmetik

@pytest.mark.parametrize('value, code, expected', [
    ('12,5', 'EUR', 1250),
    ('12.345', 'EUR', 1235),      # kaufmännisch gerundet wie bisher parse_cents
    ('0.005', 'EUR', 1),
    ('1000', 'JPY', 1000),
    ('12.5', 'JPY', 13),          # Yen hat keine Nachkommastellen
    ('1.2345', 'KWD', 1235),      # Kuwait-Dinar hat drei Nachkommastellen
    ('1,5', 'KWD', 1500),
    ('abc', 'EUR', None),
    ('NaN', 'EUR', None),
    ('Infinity', 'EUR', None),
    ('', 'EUR', None),
])
def test_parse_minor(value, code, expected):
    assert parse_minor(value, code) == expected


def test_parse_minor_matches_legacy_parse_cents():
    from app.routes.expenses import parse_cents
    for value in ['0.01', '12.50', '12,345', '99.995', '1000']:
        assert parse_minor(value, 'EUR') == parse_cents(value)


def test_minor_unit_formatting():
    assert from_minor(1234, 'EUR') == Decimal('12.34')
    assert from_minor(1234, 'JPY') == Decimal('1234')
    assert from_minor(1234, 'KWD') == Decimal('1.234')
    assert format_money(1250, 'EUR') == '12.50 €'
    assert format_money(1500, 'JPY') == '1500 ¥'
    assert format_money(1235, 'KWD') == '1.235 KWD'
    assert format_money(1500, 'EUR', signed=True) == '+15.00 €'
    assert format_money(-1500, 'EUR', signed=True) == '-15.00 €'
    assert format_money(0, 'EUR', signed=True) == '0.00 €'


def test_parse_rate():
    assert parse_rate('0,0256') == Decimal('0.0256')
    assert parse_rate('0') is None
    assert parse_rate('-1') is None
    assert parse_rate('x') is None
    assert format_rate(Decimal('0.025606227437')) == '0.0256062'


def test_convert_minor_rounding():
    assert convert_minor(100000, 'THB', 'EUR', Decimal('0.025606')) == 2561   # 25.606 -> 25.61
    assert convert_minor(1, 'USD', 'EUR', Decimal('0.5')) == 1                # 0.005 -> 0.01 (HALF_UP)
    assert convert_minor(1000, 'JPY', 'EUR', Decimal('0.00617')) == 617       # 6.17
    assert convert_minor(1234, 'EUR', 'JPY', Decimal('162.03')) == 1999       # 1999.45 -> 1999
    assert convert_minor(1000, 'EUR', 'KWD', Decimal('0.33333')) == 3333      # 3.3333 -> 3.333
    assert convert_minor(1234, 'EUR', 'EUR', Decimal('1')) == 1234


def test_allocate_is_exact():
    assert allocate(1000, {1: 1, 2: 1, 3: 1}) == {1: 334, 2: 333, 3: 333}
    assert allocate(2560, {1: 60000, 2: 40000}) == {1: 1536, 2: 1024}
    assert allocate(1500, {5: 1200, 7: 300}) == {5: 1200, 7: 300}  # ohne Umrechnung unverändert
    result = allocate(1001, {1: 333, 2: 333, 3: 335})
    assert sum(result.values()) == 1001
    with pytest.raises(ValueError):
        allocate(100, {1: 0})


# ---------------------------------------------------------------- Kursanbieter

def test_frankfurter_cross_rate(monkeypatch):
    provider = FrankfurterProvider()
    seen = {}

    def fake_fetch(url):
        seen['url'] = url
        return {'amount': 1.0, 'base': 'EUR', 'date': '2024-03-15',
                'rates': {'THB': Decimal('39.053'), 'USD': Decimal('1.0892')}}

    monkeypatch.setattr(provider, '_fetch', fake_fetch)
    quote = provider.get_rate('THB', 'USD', date(2024, 3, 16))
    assert seen['url'].endswith('/2024-03-16?base=EUR&symbols=THB,USD')
    assert quote.rate_date == date(2024, 3, 15)  # Wochenende -> letzter veröffentlichter Kurs
    assert quote.rate == normalize_rate(Decimal('1.0892') / Decimal('39.053'))
    assert str(quote.rate).startswith('0.0278903029216')

    eur = provider.get_rate('THB', 'EUR', date(2024, 3, 16)).rate
    assert convert_minor(100000, 'THB', 'EUR', eur) == 2561  # 1000 / 39.053 = 25.606...


def test_frankfurter_uses_latest_for_today(monkeypatch):
    provider = FrankfurterProvider(base_url='https://example.test/v1/')
    urls = []
    monkeypatch.setattr(provider, '_fetch', lambda url: urls.append(url) or
                        {'date': date.today().isoformat(), 'rates': {'USD': 1.1}})
    provider.get_rate('EUR', 'USD', date.today())
    assert urls == ['https://example.test/v1/latest?base=EUR&symbols=USD']


def test_frankfurter_errors(monkeypatch):
    provider = FrankfurterProvider()
    monkeypatch.setattr(provider, '_fetch', lambda url: {'date': '2024-03-15', 'rates': {}})
    with pytest.raises(RateUnavailable):
        provider.get_rate('AED', 'EUR', date(2024, 3, 15))
    monkeypatch.setattr(provider, '_fetch', lambda url: {'unexpected': True})
    with pytest.raises(RateUnavailable):
        provider.get_rate('USD', 'EUR', date(2024, 3, 15))


def test_frankfurter_network_failure(monkeypatch):
    def boom(*args, **kwargs):
        raise urllib.error.URLError('offline')
    monkeypatch.setattr('urllib.request.urlopen', boom)
    with pytest.raises(RateUnavailable):
        FrankfurterProvider().get_rate('USD', 'EUR', date(2024, 3, 15))


# ---------------------------------------------------------------- Kurs-Zwischenspeicher

def test_rate_cache_for_past_dates(app, fx):
    with app.app_context():
        day = date(2024, 3, 15)
        quote, _ = get_exchange_rate('THB', 'EUR', day)
        db.session.commit()
        assert quote.rate == Decimal('0.025')
        assert ExchangeRate.query.count() == 1

        fx.fail = True  # Anbieter fällt aus -> Zwischenspeicher wird genutzt
        quote, _ = get_exchange_rate('THB', 'EUR', day)
        assert quote.rate == Decimal('0.025')
        assert len(fx.calls) == 1


def test_rate_not_cached_for_today(app, fx):
    with app.app_context():
        get_exchange_rate('THB', 'EUR', date.today())
        db.session.commit()
        assert ExchangeRate.query.count() == 0


def test_identity_needs_no_provider(app, fx):
    with app.app_context():
        quote, fetched_at = get_exchange_rate('EUR', 'EUR', date(2024, 1, 1))
        assert quote.rate == 1 and quote.source == 'identity' and fetched_at is None
    assert fx.calls == []


# ---------------------------------------------------------------- Ausgaben in Fremdwährung

def test_create_group_with_currency(client, app, make_user):
    make_user('Alice')
    login(client, 'Alice')
    client.post('/groups/create', data={'name': 'Japan', 'currency': 'jpy'})
    assert client.post('/groups/create', data={'name': 'Fake', 'currency': 'XXX'}).status_code == 200
    with app.app_context():
        assert [(g.name, g.currency) for g in Group.query.all()] == [('Japan', 'JPY')]


def test_group_default_currency_is_eur(client, app, make_user):
    make_user('Alice')
    login(client, 'Alice')
    client.post('/groups/create', data={'name': 'WG'})
    with app.app_context():
        assert Group.query.one().currency == 'EUR'


def test_foreign_expense_equal_split(client, app, fx, wg):
    alice, bob, group_id = wg
    login(client, 'Alice')
    response = _post_expense(client, group_id, amount='1000', currency='THB', paid_by=str(alice),
                             participants=[str(alice), str(bob)])
    assert response.status_code == 302

    with app.app_context():
        expense = Expense.query.one()
        assert expense.amount_cents == 2500
        assert expense.original_currency == 'THB'
        assert expense.original_amount_minor == 100000
        assert Decimal(expense.exchange_rate) == Decimal('0.025')
        assert expense.rate_date == date(2025, 3, 14)
        assert expense.rate_source == 'frankfurter'
        assert expense.rate_fetched_at is not None
        assert expense.is_converted
        assert sum(p.share_cents for p in expense.participants) == 2500
    assert fx.calls == [('THB', 'EUR', date(2025, 3, 14))]
    assert balances_by_name(app, group_id) == {'Alice': 1250, 'Bob': -1250}
    assert settlements_for(app, group_id) == [('Bob', 'Alice', 1250)]

    page = client.get(f'/groups/{group_id}').get_data(as_text=True)
    assert '25.00 €' in page
    assert '1000.00 ฿' in page
    assert '1 THB = 0.025 EUR' in page
    assert '14.03.2025' in page


def test_foreign_expense_custom_split_sums_exactly(client, app, wg):
    alice, bob, group_id = wg
    set_rate_provider(app, FakeProvider({('THB', 'EUR'): '0.025606'}))
    login(client, 'Alice')
    response = _post_expense(client, group_id, amount='1000', currency='THB', paid_by=str(alice),
                             split_type='custom', participants=[str(alice), str(bob)],
                             **{f'share_{alice}': '333.33', f'share_{bob}': '666.67'})
    assert response.status_code == 302
    with app.app_context():
        expense = Expense.query.one()
        shares = {p.user_id: p.share_cents for p in expense.participants}
    assert expense.amount_cents == 2561
    assert shares == {alice: 854, bob: 1707}
    assert sum(shares.values()) == 2561
    assert balances_by_name(app, group_id) == {'Alice': 1707, 'Bob': -1707}


def test_foreign_custom_split_validates_in_original_currency(client, app, fx, wg):
    alice, bob, group_id = wg
    login(client, 'Alice')
    response = _post_expense(client, group_id, amount='1000', currency='THB', paid_by=str(alice),
                             split_type='custom', participants=[str(alice), str(bob)],
                             **{f'share_{alice}': '300', f'share_{bob}': '600'})
    assert response.status_code == 200
    assert '100.00 ฿' in response.get_data(as_text=True)
    with app.app_context():
        assert Expense.query.count() == 0
    assert fx.calls == []  # bei ungültigem Formular wird kein Kurs abgerufen


def test_rate_unavailable_then_manual_rate(client, app, wg):
    alice, bob, group_id = wg
    set_rate_provider(app, FakeProvider(fail=True))
    login(client, 'Alice')

    response = _post_expense(client, group_id, amount='50', currency='USD', paid_by=str(alice),
                             participants=[str(alice), str(bob)])
    assert response.status_code == 200
    assert 'manuell' in response.get_data(as_text=True)
    with app.app_context():
        assert Expense.query.count() == 0

    response = _post_expense(client, group_id, amount='50', currency='USD', paid_by=str(alice),
                             participants=[str(alice), str(bob)], manual_rate='0,92')
    assert response.status_code == 302
    with app.app_context():
        expense = Expense.query.one()
        assert expense.amount_cents == 4600
        assert expense.rate_source == 'manual'
        assert Decimal(expense.exchange_rate) == Decimal('0.92')


def test_invalid_manual_rate_and_currency(client, app, fx, wg):
    alice, bob, group_id = wg
    login(client, 'Alice')
    for data in [dict(currency='USD', manual_rate='abc'), dict(currency='USD', manual_rate='-1'),
                 dict(currency='XXX')]:
        response = _post_expense(client, group_id, amount='10', paid_by=str(alice),
                                 participants=[str(alice)], **data)
        assert response.status_code == 200, data
    with app.app_context():
        assert Expense.query.count() == 0


def test_currency_without_published_rate_requires_manual_rate(client, app, fx, wg):
    alice, bob, group_id = wg
    login(client, 'Alice')
    response = _post_expense(client, group_id, amount='1.5', currency='KWD', paid_by=str(alice),
                             participants=[str(alice), str(bob)])
    assert response.status_code == 200
    response = _post_expense(client, group_id, amount='1.5', currency='KWD', paid_by=str(alice),
                             participants=[str(alice), str(bob)], manual_rate='2.97')
    assert response.status_code == 302
    with app.app_context():
        expense = Expense.query.one()
        assert expense.original_amount_minor == 1500  # 1.500 KWD in Fils
        assert expense.amount_cents == 446            # 4.455 EUR -> 4.46


def test_group_currency_expense_stores_identity(client, app, fx, wg):
    alice, bob, group_id = wg
    login(client, 'Alice')
    _post_expense(client, group_id, amount='30', paid_by=str(alice), participants=[str(alice), str(bob)])
    with app.app_context():
        expense = Expense.query.one()
        assert (expense.amount_cents, expense.original_currency, expense.rate_source) == (3000, 'EUR', 'identity')
        assert not expense.is_converted
    assert fx.calls == []


def test_jpy_group_uses_whole_units(client, app, fx, make_user, make_group):
    a = make_user('Aiko')
    b = make_user('Ben')
    c = make_user('Chen')
    group_id = make_group('Tokio', a, [b, c])
    with app.app_context():
        db.session.get(Group, group_id).currency = 'JPY'
        db.session.commit()
    login(client, 'Aiko')

    _post_expense(client, group_id, amount='1000', paid_by=str(a), participants=[str(a), str(b), str(c)])
    _post_expense(client, group_id, amount='12.34', currency='EUR', paid_by=str(b), participants=[str(a), str(b)])
    with app.app_context():
        amounts = [e.amount_cents for e in Expense.query.order_by(Expense.id)]
    assert amounts == [1000, 1999]  # 12.34 EUR * 162.03 = 1999.45 JPY -> 1999

    response = client.post(f'/groups/{group_id}/settlements/add', data={
        'paid_by': str(c), 'recipient': str(a), 'amount': '334', 'date': '2025-03-15'})
    assert response.status_code == 302
    balances = balances_by_name(app, group_id)
    assert sum(balances.values()) == 0
    # Aiko: +1000 −334 −1000 (Rest-Yen bei 1999/2) −334 ; Ben: +1999 −333 −999 ; Chen: −333 +334
    assert balances == {'Aiko': -668, 'Ben': 667, 'Chen': 1}
    page = client.get(f'/groups/{group_id}/settlements').get_data(as_text=True)
    assert '¥' in page and '.00 ¥' not in page


def test_historical_rate_is_frozen(client, app, wg):
    alice, bob, group_id = wg
    provider = FakeProvider({('USD', 'EUR'): '0.9'}, rate_date=date(2024, 3, 15))
    set_rate_provider(app, provider)
    login(client, 'Alice')
    _post_expense(client, group_id, amount='100', currency='USD', date='2024-03-16', paid_by=str(alice),
                  participants=[str(alice), str(bob)])

    provider.rates[('USD', 'EUR')] = '0.5'  # Kurs ändert sich später
    with app.app_context():
        db.session.query(ExchangeRate).delete()
        db.session.commit()
    assert client.get(f'/groups/{group_id}').status_code == 200

    with app.app_context():
        expense = Expense.query.one()
        assert expense.amount_cents == 9000
        assert expense.rate_date == date(2024, 3, 15)  # Samstag -> Kurs vom Freitag
        assert Decimal(expense.exchange_rate) == Decimal('0.9')
    assert balances_by_name(app, group_id) == {'Alice': 4500, 'Bob': -4500}


def test_settlement_in_group_currency(client, app, fx, wg):
    alice, bob, group_id = wg
    login(client, 'Alice')
    _post_expense(client, group_id, amount='1000', currency='THB', paid_by=str(alice),
                  participants=[str(alice), str(bob)])
    client.post(f'/groups/{group_id}/settlements/add', data={
        'paid_by': str(bob), 'recipient': str(alice), 'amount': '12.50', 'date': '2025-03-15',
        'currency': 'THB'})  # wird ignoriert: Begleichungen nur in Gruppenwährung
    assert balances_by_name(app, group_id) == {'Alice': 0, 'Bob': 0}
    assert settlements_for(app, group_id) == []


# ---------------------------------------------------------------- Abrechnungswährung ändern

def test_change_group_currency_rules(client, app, fx, wg, make_expense):
    alice, bob, group_id = wg

    login(client, 'Bob')  # nicht Ersteller
    client.post(f'/groups/{group_id}/currency', data={'currency': 'USD'})
    with app.app_context():
        assert db.session.get(Group, group_id).currency == 'EUR'

    logout(client)
    login(client, 'Alice')
    client.post(f'/groups/{group_id}/currency', data={'currency': 'XXX'})
    client.post(f'/groups/{group_id}/currency', data={'currency': 'usd'})
    with app.app_context():
        assert db.session.get(Group, group_id).currency == 'USD'

    make_expense(group_id, alice, 1000, {bob: 1000}, title='Begleichung', split_type='settlement')
    client.post(f'/groups/{group_id}/currency', data={'currency': 'EUR'})
    with app.app_context():
        assert db.session.get(Group, group_id).currency == 'USD'


def test_change_currency_requires_membership(client, app, wg, make_user):
    _, _, group_id = wg
    make_user('Eve')
    login(client, 'Eve')
    response = client.post(f'/groups/{group_id}/currency', data={'currency': 'USD'})
    assert response.headers['Location'].endswith('/dashboard')
    with app.app_context():
        assert db.session.get(Group, group_id).currency == 'EUR'


# ---------------------------------------------------------------- Kursvorschau (JSON)

def test_exchange_rate_endpoint(client, fx, wg, make_user):
    _, _, group_id = wg
    login(client, 'Alice')
    data = client.get(f'/groups/{group_id}/exchange-rate?currency=THB&date=2025-03-14&amount_minor=100000').get_json()
    assert data['rate'] == '0.025'
    assert data['rate_date'] == '2025-03-14'
    assert data['converted_display'] == '25.00 €'

    assert client.get(f'/groups/{group_id}/exchange-rate?currency=XXX').status_code == 400
    fx.fail = True
    assert client.get(f'/groups/{group_id}/exchange-rate?currency=USD&date=2025-03-14').status_code == 503

    make_user('Eve')
    logout(client)
    login(client, 'Eve')
    response = client.get(f'/groups/{group_id}/exchange-rate?currency=THB')
    assert response.status_code == 302 and response.headers['Location'].endswith('/dashboard')


def test_add_form_lists_currencies(client, wg):
    _, _, group_id = wg
    login(client, 'Alice')
    page = client.get(f'/groups/{group_id}/expenses/add').get_data(as_text=True)
    for code in ['EUR', 'USD', 'GBP', 'TRY', 'THB', 'JPY']:
        assert f'value="{code}"' in page


# ---------------------------------------------------------------- Rückwärtskompatibilität

def test_legacy_database_migrates_to_eur(tmp_path):
    db_path = create_legacy_db(tmp_path / 'moneymates.db')
    app = create_app({'TESTING': True, 'SECRET_KEY': 'test', 'SQLALCHEMY_DATABASE_URI': f'sqlite:///{db_path}'})
    with app.app_context():
        result = run_upgrades()
        assert result['backup'] is not None
        assert 'Spalte group.currency hinzufügen' in result['added_columns']
        assert 'exchange_rate' in result['created_tables']

        group = db.session.get(Group, 1)
        assert group.currency == 'EUR'
        assert [(e.amount_cents, e.original_currency, e.is_converted) for e in group.expenses] == \
            [(1000, None, False), (3000, None, False)]
    assert balances_by_name(app, 1) == {'Alice': 500, 'Bob': -500}

    client = app.test_client()
    with client.session_transaction() as session:
        session['_user_id'] = '1'
        session['_fresh'] = True
    page = client.get('/groups/1').get_data(as_text=True)
    assert '30.00 €' in page and '+5.00 €' in page
    assert client.get('/groups/1/settlements').status_code == 200
    with app.app_context():
        db.engine.dispose()
