"""Tests für das UI-Redesign inkl. CSRF-Schutz und POST-Logout (feature/ui-redesign)."""
import re

import pytest
from flask import render_template_string

from app import create_app, db
from app.ui import avatar_tone, format_money_fallback, initials
from conftest import login, TEST_PASSWORD


# ---------------------------------------------------------------- Hilfsfunktionen

def test_money_fallback_format():
    assert format_money_fallback(1250) == '12.50 €'
    assert format_money_fallback(-1500) == '-15.00 €'
    assert format_money_fallback(1500, signed=True) == '+15.00 €'
    assert format_money_fallback(0, signed=True) == '0.00 €'
    assert format_money_fallback(1250, None) == '12.50 €'      # fehlende Währung = EUR
    assert format_money_fallback(99, 'USD') == '0.99 USD'


def test_money_filter_handles_undefined_currency(app):
    with app.test_request_context():
        # group.currency existiert ohne Mehrwährung nicht -> Undefined -> EUR
        assert render_template_string('{{ 1999|money(group.currency) }}', group=object()) == '19.99 €'


def test_existing_money_filter_is_not_overridden():
    """Ein währungsgerechter money-Filter (Mehrwährung) hat Vorrang vor dem Fallback."""
    from flask import Blueprint
    custom = Blueprint('custom_money', __name__)

    @custom.app_template_filter('money')
    def special(minor, code='EUR', signed=False):
        return 'währungsgerecht'

    app = create_app({'TESTING': True, 'SECRET_KEY': 'x', 'SQLALCHEMY_DATABASE_URI': 'sqlite://'})
    app.register_blueprint(custom)
    assert app.jinja_env.filters['money'] is special


def test_initials_and_avatar_tone():
    assert initials('alice') == 'AL'
    assert initials('Anna Berger') == 'AB'
    assert initials('max_mustermann') == 'MM'
    assert initials('') == '?'
    assert avatar_tone('Alice') == avatar_tone('Alice')
    assert 0 <= avatar_tone('Bob') < 8


def test_has_endpoint(app):
    with app.test_request_context():
        assert render_template_string("{{ has_endpoint('groups.detail') }}") == 'True'
        assert render_template_string("{{ has_endpoint('analytics.group') }}") == 'True'
        assert render_template_string("{{ has_endpoint('receipts.index') }}") == 'True'
        assert render_template_string("{{ has_endpoint('gibt.es_nicht') }}") == 'False'


def test_currency_money_filter_is_active(app):
    """Im Prototyp ersetzt der währungsgerechte Filter den EUR-Fallback."""
    with app.test_request_context():
        assert render_template_string("{{ 1500|money('JPY') }}") == '1500 ¥'
        assert render_template_string("{{ 1235|money('KWD') }}") == '1.235 KWD'
        assert render_template_string("{{ 1500|amount_input('JPY') }}") == '1500'
        assert render_template_string("{{ 1250|amount_input('EUR') }}") == '12.50'


# ---------------------------------------------------------------- Logout nur per POST

def test_logout_requires_post(client, make_user):
    make_user('Alice')
    login(client, 'Alice')
    assert client.get('/logout').status_code == 405
    assert client.get('/dashboard').status_code == 200  # weiterhin angemeldet
    response = client.post('/logout')
    assert response.status_code == 302
    assert client.get('/dashboard').status_code == 302


# ---------------------------------------------------------------- CSRF-Schutz

@pytest.fixture
def csrf_app():
    app = create_app({'TESTING': True, 'SECRET_KEY': 'csrf-test', 'SQLALCHEMY_DATABASE_URI': 'sqlite://',
                      'WTF_CSRF_ENABLED': True})
    with app.app_context():
        db.create_all()
    yield app
    with app.app_context():
        db.drop_all()


def _token(page):
    match = re.search(r'name="csrf_token" value="([^"]+)"', page)
    assert match, 'Kein CSRF-Token im Formular'
    return match.group(1)


def test_csrf_blocks_forms_without_token(csrf_app):
    client = csrf_app.test_client()
    response = client.post('/register', data={'username': 'eve', 'email': 'e@x.org',
                                              'password': 'geheim123', 'password2': 'geheim123'})
    assert response.status_code == 302  # abgewiesen und umgeleitet
    from app.models import User
    with csrf_app.app_context():
        assert User.query.count() == 0


def test_csrf_full_flow_with_tokens(csrf_app):
    from app.models import Group, User
    client = csrf_app.test_client()
    token = _token(client.get('/register').get_data(as_text=True))
    client.post('/register', data={'username': 'alice', 'email': 'a@x.org', 'password': TEST_PASSWORD,
                                   'password2': TEST_PASSWORD, 'csrf_token': token})
    with csrf_app.app_context():
        assert User.query.count() == 1

    token = _token(client.get('/login').get_data(as_text=True))
    client.post('/login', data={'username': 'alice', 'password': TEST_PASSWORD, 'csrf_token': token})
    assert client.get('/dashboard').status_code == 200

    # Gruppe ohne Token -> nicht angelegt; mit Token -> angelegt
    client.post('/groups/create', data={'name': 'Ohne Token'})
    token = _token(client.get('/groups/create').get_data(as_text=True))
    client.post('/groups/create', data={'name': 'Mit Token', 'csrf_token': token})
    with csrf_app.app_context():
        assert [g.name for g in Group.query.all()] == ['Mit Token']
        group_id = Group.query.one().id

    # Logout ohne Token wird abgewiesen
    client.post('/logout')
    assert client.get('/dashboard').status_code == 200
    token = _token(client.get('/dashboard').get_data(as_text=True))
    client.post('/logout', data={'csrf_token': token})
    assert client.get('/dashboard').status_code == 302


def test_every_post_form_contains_csrf_token(csrf_app):
    """Alle POST-Formulare aller Seiten enthalten ein CSRF-Token."""
    from werkzeug.security import generate_password_hash
    from app.models import Expense, ExpenseParticipant, Group, GroupMember, User
    from datetime import date
    with csrf_app.app_context():
        u = User(username='alice', email='a@x.org', password=generate_password_hash(TEST_PASSWORD))
        b = User(username='bob', email='b@x.org', password=generate_password_hash(TEST_PASSWORD))
        db.session.add_all([u, b])
        db.session.flush()
        g = Group(name='WG', invite_code='abc123', created_by=u.id)
        db.session.add(g)
        db.session.flush()
        db.session.add_all([GroupMember(user_id=u.id, group_id=g.id), GroupMember(user_id=b.id, group_id=g.id)])
        e = Expense(title='Einkauf', amount_cents=3000, date=date(2026, 1, 1), group_id=g.id, paid_by=u.id, split_type='equal')
        db.session.add(e)
        db.session.flush()
        db.session.add_all([ExpenseParticipant(expense_id=e.id, user_id=u.id, share_cents=1500),
                            ExpenseParticipant(expense_id=e.id, user_id=b.id, share_cents=1500)])
        db.session.commit()
        gid = g.id

    client = csrf_app.test_client()
    pages = ['/', '/login', '/register']
    for url in pages:
        _assert_forms_have_tokens(client.get(url).get_data(as_text=True), url)
    token = _token(client.get('/login').get_data(as_text=True))
    client.post('/login', data={'username': 'alice', 'password': TEST_PASSWORD, 'csrf_token': token})
    for url in ['/dashboard', '/groups/create', '/groups/join', f'/groups/{gid}', f'/groups/{gid}/expenses/add',
                f'/groups/{gid}/settlements', f'/groups/{gid}/settlements/add']:
        _assert_forms_have_tokens(client.get(url).get_data(as_text=True), url)


def _assert_forms_have_tokens(page, url):
    forms = re.findall(r'<form[^>]*method="post"[^>]*>(.*?)</form>', page, flags=re.S | re.I)
    for form in forms:
        assert 'name="csrf_token"' in form, f'Formular ohne CSRF-Token auf {url}'


# ---------------------------------------------------------------- Seiten

def test_base_layout_accessibility(client):
    page = client.get('/').get_data(as_text=True)
    assert '<html lang="de"' in page
    assert 'href="#main"' in page and 'id="main"' in page        # Skip-Link
    assert 'data-theme-toggle' in page and 'aria-pressed' in page  # Dark-Mode-Schalter
    assert "localStorage.getItem('mm-theme')" in page             # gespeicherte Auswahl
    assert 'fonts/inter-latin-wght-normal.woff2' in page          # lokale Schrift


def test_static_assets_available(client):
    for path in ['/static/style.css', '/static/js/ui.js', '/static/fonts/inter-latin-wght-normal.woff2',
                 '/static/fonts/inter-latin-ext-wght-normal.woff2', '/static/fonts/Inter-OFL.txt']:
        response = client.get(path)
        assert response.status_code == 200, path
        response.close()


def test_logout_is_a_post_form_in_navigation(client, make_user):
    make_user('Alice')
    login(client, 'Alice')
    page = client.get('/dashboard').get_data(as_text=True)
    assert re.search(r'<form method="post" action="/logout">', page)
    assert 'href="/logout"' not in page


def test_dashboard_shows_balance_per_group(client, app, make_user, make_group, make_expense):
    a = make_user('Alice')
    b = make_user('Bob')
    g1 = make_group('Reise', a, [b])
    g2 = make_group('WG', a, [b], invite_code='wg-code')
    make_expense(g1, a, 3000, {a: 1500, b: 1500})
    make_expense(g2, b, 1000, {a: 1000})
    login(client, 'Alice')
    page = client.get('/dashboard').get_data(as_text=True)
    assert 'Hallo, Alice' in page
    assert '+15.00 €' in page and '-10.00 €' in page
    assert '30.00 €' in page and '10.00 €' in page


def test_dashboard_empty_state(client, make_user):
    make_user('Alice')
    login(client, 'Alice')
    page = client.get('/dashboard').get_data(as_text=True)
    assert 'Du bist noch in keiner Gruppe' in page


def test_group_pages_render_with_and_without_data(client, make_user, make_group, make_expense):
    a = make_user('Alice')
    b = make_user('Bob')
    empty = make_group('Leer', a, [b])
    full = make_group('Voll', a, [b], invite_code='voll123')
    make_expense(full, a, 3000, {a: 1200, b: 1800}, split_type='custom')
    make_expense(full, b, 500, {a: 500}, title='Rückzahlung Kino', split_type='settlement')
    login(client, 'Alice')

    page = client.get(f'/groups/{empty}').get_data(as_text=True)
    assert 'Noch keine Ausgaben' in page and 'Noch keine Salden' in page
    page = client.get(f'/groups/{empty}/settlements').get_data(as_text=True)
    assert 'Alles ausgeglichen' in page

    page = client.get(f'/groups/{full}').get_data(as_text=True)
    assert 'Individuell' in page and 'Alice: <span class="mm-amount">12.00 €</span>' in page
    assert 'Rückzahlung Kino' in page and 'voll123' in page and 'data-copy="voll123"' in page
    assert 'aria-current="page"' in page
    # Im Prototyp sind Analyse und Belege über die Gruppen-Navigation erreichbar
    assert f'/groups/{full}/analytics' in page and f'/groups/{full}/receipts' in page

    page = client.get(f'/groups/{full}/settlements').get_data(as_text=True)
    assert 'Als bezahlt eintragen' in page
    assert f'/groups/{full}/settlements/add?' in page


def test_settlement_form_prefilled_from_suggestion(client, make_user, make_group):
    a = make_user('Alice')
    b = make_user('Bob')
    group_id = make_group('WG', a, [b])
    login(client, 'Alice')
    page = client.get(f'/groups/{group_id}/settlements/add?paid_by={b}&recipient={a}&amount=12.50').get_data(as_text=True)
    paid_by = re.search(r'<select[^>]*id="paid_by".*?</select>', page, flags=re.S).group(0)
    recipient = re.search(r'<select[^>]*id="recipient".*?</select>', page, flags=re.S).group(0)
    assert re.search(rf'<option value="{b}"\s+selected>', paid_by)
    assert re.search(rf'<option value="{a}"\s+selected>', recipient)
    assert 'value="12.50"' in page


def test_add_form_keeps_field_names(client, make_user, make_group):
    a = make_user('Alice')
    b = make_user('Bob')
    group_id = make_group('WG', a, [b])
    login(client, 'Alice')
    page = client.get(f'/groups/{group_id}/expenses/add').get_data(as_text=True)
    for name in ['name="title"', 'name="amount"', 'name="date"', 'name="paid_by"', 'name="split_type"',
                 'id="split_equal"', 'id="split_custom"', 'name="participants"', f'name="share_{a}"',
                 f'id="share_field_{b}"', 'id="split-hint"']:
        assert name in page, name
    # Im Prototyp: Währungs- und Kategorieauswahl sind Teil des Formulars
    assert 'name="currency"' in page and 'name="category"' in page and 'id="fx-section"' in page


def test_flash_messages_rendered_once(client, make_user, make_group):
    a = make_user('Alice')
    b = make_user('Bob')
    group_id = make_group('WG', a, [b])
    login(client, 'Alice')
    page = client.post(f'/groups/{group_id}/settlements/add', data={
        'paid_by': str(a), 'recipient': str(a), 'amount': '5', 'date': '2026-01-01'}).get_data(as_text=True)
    assert page.count('dürfen nicht dieselbe Person sein') == 1
