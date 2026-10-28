"""Tests für die Ausgabenanalyse und Kategorien (feature/expense-analytics)."""
from datetime import date

import pytest

from app import create_app, db
from app.analytics.service import Filters, build_group_analytics, parse_filters
from app.models import Expense, Group
from app.routes.expenses import calculate_balances, calculate_settlements
from app.upgrades import run_upgrades
from conftest import login, logout
from legacy_db import create_legacy_db


def _set_category(app, expense_id, category):
    with app.app_context():
        db.session.get(Expense, expense_id).category = category
        db.session.commit()


@pytest.fixture
def trip(app, make_user, make_group, make_expense):
    """
    Alice, Bob, Cem:
      10.01. Restaurant  Alice zahlt 30,00  (A 15, B 15)
      05.02. Lebensmittel Bob zahlt 60,00   (A 20, B 20, C 20)
      20.03. Unterkunft  Cem zahlt 90,00    (B 45, C 45)
      25.03. Begleichung Bob -> Alice 10,00
    """
    a = make_user('Alice')
    b = make_user('Bob')
    c = make_user('Cem')
    group_id = make_group('Reise', a, [b, c])
    e1 = make_expense(group_id, a, 3000, {a: 1500, b: 1500}, expense_date=date(2026, 1, 10))
    e2 = make_expense(group_id, b, 6000, {a: 2000, b: 2000, c: 2000}, expense_date=date(2026, 2, 5))
    e3 = make_expense(group_id, c, 9000, {b: 4500, c: 4500}, expense_date=date(2026, 3, 20))
    make_expense(group_id, b, 1000, {a: 1000}, title='Begleichung', split_type='settlement',
                 expense_date=date(2026, 3, 25))
    _set_category(app, e1, 'restaurant')
    _set_category(app, e2, 'groceries')
    _set_category(app, e3, 'accommodation')
    return {'a': a, 'b': b, 'c': c, 'group_id': group_id}


def _analytics(app, group_id, viewer_id, filters=Filters()):
    with app.app_context():
        group = db.session.get(Group, group_id)
        return build_group_analytics(group, filters, viewer_id,
                                     calculate_balances(group), calculate_settlements(group))


# ---------------------------------------------------------------- Kennzahlen

def test_totals_exclude_settlements(app, trip):
    data = _analytics(app, trip['group_id'], trip['a'])
    k = data['kpis']
    assert k['total'] == 18000  # Begleichung (10,00) wird NICHT mitgezählt
    assert k['count'] == 3
    assert k['average'] == 6000
    assert k['viewer_paid'] == 3000
    assert k['viewer_share'] == 3500
    assert k['viewer_balance'] == -1500  # inkl. Rückzahlung, identisch zu calculate_balances
    assert k['open_total'] == 2500
    assert (k['settlement_count'], k['settlement_total']) == (1, 1000)
    assert data['kpis_display']['total'] == '180.00 €'
    assert data['kpis_display']['viewer_balance'] == '-15.00 €'


def test_member_rows_and_balances_are_consistent(app, trip):
    data = _analytics(app, trip['group_id'], trip['a'])
    rows = {r['name']: (r['paid'], r['share']) for r in data['member_rows']}
    assert rows == {'Alice': (3000, 3500), 'Bob': (6000, 8000), 'Cem': (9000, 6500)}
    assert sum(p for p, _ in rows.values()) == sum(s for _, s in rows.values()) == 18000
    balances = {r['name']: r['amount'] for r in data['balances']}
    assert balances == {'Cem': 2500, 'Bob': -1000, 'Alice': -1500}
    assert sum(balances.values()) == 0
    assert data['suggested_payments'][0]['from'] in ('Alice', 'Bob')


def test_category_distribution(app, trip):
    data = _analytics(app, trip['group_id'], trip['a'])
    rows = [(r['key'], r['amount'], r['percent']) for r in data['categories']]
    # feste Reihenfolge der Kategorien, nicht nach Betrag sortiert
    assert rows == [('accommodation', 9000, 50.0), ('restaurant', 3000, 16.7), ('groceries', 6000, 33.3)]
    assert data['charts']['categories']['values'] == [90.0, 30.0, 60.0]
    assert data['charts']['categories']['colors'][0] == '#2a78d6'


def test_category_filter(app, trip):
    data = _analytics(app, trip['group_id'], trip['a'], Filters(category='groceries'))
    assert (data['kpis']['total'], data['kpis']['count']) == (6000, 1)
    assert [r['key'] for r in data['categories']] == ['groceries']
    assert data['kpis']['viewer_balance'] == -1500  # Salden bleiben ungefiltert


def test_date_filter(app, trip):
    data = _analytics(app, trip['group_id'], trip['a'], Filters(start=date(2026, 2, 1), end=date(2026, 2, 28)))
    assert (data['kpis']['total'], data['kpis']['count']) == (6000, 1)
    assert data['kpis']['settlement_count'] == 0
    timeline = data['charts']['timeline']
    assert timeline['granularity'] == 'day'
    assert len(timeline['labels']) == 28
    assert timeline['values'][4] == 60.0 and sum(timeline['values']) == 60.0

    data = _analytics(app, trip['group_id'], trip['a'], Filters(start=date(2026, 3, 1)))
    assert data['kpis']['total'] == 9000
    assert (data['kpis']['settlement_count'], data['kpis']['settlement_total']) == (1, 1000)


def test_member_filter_uses_member_share(app, trip):
    data = _analytics(app, trip['group_id'], trip['a'], Filters(member_id=trip['c']))
    assert data['kpis']['count'] == 2
    assert data['kpis']['total'] == 6500  # Cems Anteile: 20 + 45
    assert [(r['key'], r['amount']) for r in data['categories']] == [('accommodation', 4500), ('groceries', 2000)]


def test_weekly_timeline(app, trip):
    # 10.01.–20.03. (69 Tage) -> Wochen, beginnend am Montag
    timeline = _analytics(app, trip['group_id'], trip['a'])['charts']['timeline']
    assert timeline['granularity'] == 'week'
    assert len(timeline['labels']) == 11
    assert (timeline['labels'][0], timeline['labels'][-1]) == ('KW 02/26', 'KW 12/26')
    assert (timeline['values'][0], timeline['values'][4], timeline['values'][-1]) == (30.0, 60.0, 90.0)
    assert sum(timeline['values']) == 180.0
    assert timeline['cumulative'][-1] == 180.0


def test_monthly_timeline_fills_empty_months_across_years(app, make_user, make_group, make_expense):
    a = make_user('Alice')
    group_id = make_group('Lang', a)
    make_expense(group_id, a, 1000, {a: 1000}, expense_date=date(2025, 6, 15))
    make_expense(group_id, a, 500, {a: 500}, expense_date=date(2026, 2, 1))
    timeline = _analytics(app, group_id, a)['charts']['timeline']
    assert timeline['granularity'] == 'month'
    assert timeline['labels'] == ['Jun 2025', 'Jul 2025', 'Aug 2025', 'Sep 2025', 'Okt 2025',
                                  'Nov 2025', 'Dez 2025', 'Jan 2026', 'Feb 2026']
    assert timeline['values'] == [10.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 5.0]
    assert timeline['cumulative'] == [10.0] * 8 + [15.0]


def test_empty_group(app, make_user, make_group, make_expense):
    a = make_user('Alice')
    b = make_user('Bob')
    group_id = make_group('Leer', a, [b])
    data = _analytics(app, group_id, a)
    assert data['has_expenses'] is False and data['has_results'] is False
    assert data['kpis']['total'] == 0 and data['kpis']['average'] == 0
    assert data['categories'] == []
    assert data['charts']['timeline'] == {'granularity': None, 'labels': [], 'values': [], 'cumulative': []}

    # nur eine Begleichung: weiterhin keine Ausgaben
    make_expense(group_id, a, 500, {b: 500}, title='Begleichung', split_type='settlement')
    data = _analytics(app, group_id, a)
    assert data['has_expenses'] is False
    assert data['kpis']['settlement_total'] == 500


def test_parse_filters():
    filters, warnings = parse_filters({'from': '2026-03-01', 'to': '2026-01-01', 'category': 'transport',
                                       'member': '2'}, {1, 2})
    assert filters == Filters(date(2026, 1, 1), date(2026, 3, 1), 'transport', 2)
    assert len(warnings) == 1

    filters, warnings = parse_filters({'from': 'kaputt', 'category': 'xyz', 'member': '99'}, {1, 2})
    assert filters == Filters()
    assert len(warnings) == 3

    filters, warnings = parse_filters({'member': 'abc'}, {1})
    assert filters.member_id is None and warnings
    assert parse_filters({}, {1}) == (Filters(), [])


# ---------------------------------------------------------------- Seiten und Zugriffsschutz

def test_analytics_page_renders(client, trip):
    login(client, 'Alice')
    gid = trip['group_id']
    page = client.get(f'/groups/{gid}/analytics').get_data(as_text=True)
    assert '180.00 €' in page and 'chart-categories' in page and 'Unterkunft' in page
    for query in ['?category=groceries', '?from=2026-02-01&to=2026-02-28', f'?member={trip["c"]}',
                  '?from=kaputt', '?category=xyz', '?member=999', '?from=2030-01-01']:
        assert client.get(f'/groups/{gid}/analytics{query}').status_code == 200, query
    page = client.get(f'/groups/{gid}/analytics?from=2030-01-01').get_data(as_text=True)
    assert 'keine Ausgaben' in page


def test_analytics_empty_page(client, make_user, make_group):
    a = make_user('Alice')
    group_id = make_group('Leer', a)
    login(client, 'Alice')
    page = client.get(f'/groups/{group_id}/analytics').get_data(as_text=True)
    assert 'Noch keine Ausgaben' in page
    assert 'chart.umd' not in page


def test_analytics_access_control(client, app, trip, make_user, make_group, make_expense):
    m = make_user('Mallory')
    other = make_group('Geheim', m)
    make_expense(other, m, 99999, {m: 99999})

    login(client, 'Mallory')
    response = client.get(f'/groups/{trip["group_id"]}/analytics')
    assert response.status_code == 302 and response.headers['Location'].endswith('/dashboard')
    logout(client)

    login(client, 'Alice')
    page = client.get('/analytics').get_data(as_text=True)
    assert 'Reise' in page and 'Geheim' not in page and '999.99' not in page
    # Mitglied einer fremden Gruppe als Filter wird ignoriert
    page = client.get(f'/groups/{trip["group_id"]}/analytics?member={m}').get_data(as_text=True)
    assert 'Unbekanntes Mitglied' in page and 'Mallory' not in page

    logout(client)
    assert client.get('/analytics').status_code == 302


def test_overview_per_group_currency(client, trip):
    login(client, 'Alice')
    page = client.get('/analytics').get_data(as_text=True)
    assert '180.00 €' in page and '-15.00 €' in page
    assert client.get('/dashboard').get_data(as_text=True).count('/analytics') >= 1


# ---------------------------------------------------------------- Kategorien bei der Erfassung

def test_add_expense_with_category(client, app, make_user, make_group):
    a = make_user('Alice')
    group_id = make_group('WG', a)
    login(client, 'Alice')
    base = {'title': 'Bahn', 'amount': '20', 'date': '2026-01-01', 'paid_by': str(a),
            'split_type': 'equal', 'participants': [str(a)]}

    assert client.post(f'/groups/{group_id}/expenses/add', data={**base, 'category': 'transport'}).status_code == 302
    assert client.post(f'/groups/{group_id}/expenses/add', data=base).status_code == 302
    assert client.post(f'/groups/{group_id}/expenses/add', data={**base, 'category': 'hack'}).status_code == 200
    with app.app_context():
        assert [e.category for e in Expense.query.order_by(Expense.id)] == ['transport', 'other']

    page = client.get(f'/groups/{group_id}').get_data(as_text=True)
    assert 'bi-train-front' in page and '/analytics' in page
    form = client.get(f'/groups/{group_id}/expenses/add').get_data(as_text=True)
    assert 'name="category"' in form and 'Unterkunft' in form


def test_legacy_database_gets_default_category(tmp_path):
    db_path = create_legacy_db(tmp_path / 'moneymates.db')
    app = create_app({'TESTING': True, 'SECRET_KEY': 'test', 'SQLALCHEMY_DATABASE_URI': f'sqlite:///{db_path}'})
    with app.app_context():
        result = run_upgrades()
        assert 'Spalte expense.category hinzufügen' in result['added_columns']
        assert result['backup'] is not None
        assert {e.category for e in Expense.query.all()} == {'other'}
    data = _analytics(app, 1, 1)
    assert data['kpis']['total'] == 3000
    assert data['kpis']['settlement_total'] == 1000
    assert data['kpis']['viewer_balance'] == 500

    client = app.test_client()
    with client.session_transaction() as session:
        session['_user_id'] = '1'
        session['_fresh'] = True
    assert client.get('/groups/1/analytics').status_code == 200
    with app.app_context():
        db.engine.dispose()
