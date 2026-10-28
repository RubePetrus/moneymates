"""
Regressionstests für die bestehende MoneyMates-Funktionalität.

Diese Datei ist in allen Feature-Branches identisch und sichert ab, dass
Registrierung, Gruppen, Ausgaben, Salden und Begleichungen unverändert funktionieren.
Formatierte Beträge werden bewusst nicht geprüft (Design/Währung dürfen sich ändern),
sondern ausschließlich Statuscodes und gespeicherte Daten.
"""
from app import db
from app.models import User, Group, GroupMember, Expense
from conftest import login, logout, balances_by_name, settlements_for


# ---------------------------------------------------------------- Authentifizierung

def test_register_login_logout(client, app):
    response = client.post('/register', data={
        'username': 'alice', 'email': 'Alice@Example.org',
        'password': 'geheim123', 'password2': 'geheim123',
    })
    assert response.status_code == 302
    with app.app_context():
        user = User.query.filter_by(username='alice').one()
        assert user.email == 'alice@example.org'
        assert user.password != 'geheim123'

    assert login(client, 'alice').status_code == 302
    assert client.get('/dashboard').status_code == 200

    logout(client)
    response = client.get('/dashboard')
    assert response.status_code == 302
    assert '/login' in response.headers['Location']


def test_register_rejects_invalid_input(client, app, make_user):
    make_user('alice')
    cases = [
        {'username': 'bob', 'email': 'b@x.org', 'password': 'geheim123', 'password2': 'anders123'},
        {'username': 'bob', 'email': 'b@x.org', 'password': 'kurz', 'password2': 'kurz'},
        {'username': 'alice', 'email': 'neu@x.org', 'password': 'geheim123', 'password2': 'geheim123'},
        {'username': 'bob', 'email': 'alice@example.org', 'password': 'geheim123', 'password2': 'geheim123'},
        {'username': '', 'email': 'b@x.org', 'password': 'geheim123', 'password2': 'geheim123'},
    ]
    for data in cases:
        assert client.post('/register', data=data).status_code == 200
    with app.app_context():
        assert User.query.count() == 1


def test_login_wrong_password(client, make_user):
    make_user('alice')
    assert login(client, 'alice', 'falsch').status_code == 200
    assert client.get('/dashboard').status_code == 302


def test_login_ignores_external_next(client, make_user):
    make_user('alice')
    response = client.post('/login?next=//evil.example', data={'username': 'alice', 'password': 'geheim123'})
    assert response.headers['Location'].endswith('/dashboard')


def test_protected_pages_require_login(client):
    for url in ['/dashboard', '/groups/create', '/groups/join', '/groups/1',
                '/groups/1/expenses/add', '/groups/1/settlements', '/groups/1/settlements/add']:
        response = client.get(url)
        assert response.status_code == 302, url
        assert '/login' in response.headers['Location']


# ---------------------------------------------------------------- Gruppen

def test_create_and_join_group(client, app, make_user):
    make_user('alice')
    make_user('bob')

    login(client, 'alice')
    response = client.post('/groups/create', data={'name': 'Urlaub'})
    assert response.status_code == 302
    with app.app_context():
        group = Group.query.filter_by(name='Urlaub').one()
        code, group_id = group.invite_code, group.id
        assert len(group.members) == 1
    logout(client)

    login(client, 'bob')
    assert client.post('/groups/join', data={'invite_code': 'falsch'}).status_code == 200
    response = client.post('/groups/join', data={'invite_code': code})
    assert response.status_code == 302
    assert response.headers['Location'].endswith(f'/groups/{group_id}')
    # erneuter Beitritt erzeugt keine doppelte Mitgliedschaft
    client.post('/groups/join', data={'invite_code': code})
    with app.app_context():
        assert GroupMember.query.filter_by(group_id=group_id).count() == 2
    assert client.get(f'/groups/{group_id}').status_code == 200


def test_create_group_requires_name(client, app, make_user):
    make_user('alice')
    login(client, 'alice')
    assert client.post('/groups/create', data={'name': '  '}).status_code == 200
    with app.app_context():
        assert Group.query.count() == 0


def test_non_member_has_no_access(client, app, make_user, make_group, make_expense):
    alice = make_user('alice')
    make_user('mallory')
    group_id = make_group('Privat', alice)
    make_expense(group_id, alice, 1000, {alice: 1000})

    login(client, 'mallory')
    for url in [f'/groups/{group_id}', f'/groups/{group_id}/expenses/add',
                f'/groups/{group_id}/settlements', f'/groups/{group_id}/settlements/add']:
        response = client.get(url)
        assert response.status_code == 302, url
        assert response.headers['Location'].endswith('/dashboard')

    client.post(f'/groups/{group_id}/expenses/add', data={
        'title': 'Hack', 'amount': '5', 'date': '2026-01-01', 'paid_by': str(alice),
        'split_type': 'equal', 'participants': [str(alice)],
    })
    with app.app_context():
        assert Expense.query.count() == 1


# ---------------------------------------------------------------- Ausgaben und Salden

def _add_expense(client, group_id, **data):
    payload = {'date': '2026-01-15', 'split_type': 'equal'}
    payload.update(data)
    return client.post(f'/groups/{group_id}/expenses/add', data=payload)


def test_equal_split_alice_bob_and_settlement(client, app, make_user, make_group):
    alice = make_user('Alice')
    bob = make_user('Bob')
    group_id = make_group('WG', alice, [bob])
    login(client, 'Alice')

    response = _add_expense(client, group_id, title='Einkauf', amount='30.00', paid_by=str(alice),
                            participants=[str(alice), str(bob)])
    assert response.status_code == 302
    assert balances_by_name(app, group_id) == {'Alice': 1500, 'Bob': -1500}
    assert settlements_for(app, group_id) == [('Bob', 'Alice', 1500)]

    response = client.post(f'/groups/{group_id}/settlements/add', data={
        'paid_by': str(bob), 'recipient': str(alice), 'amount': '10.00', 'date': '2026-01-16', 'note': '',
    })
    assert response.status_code == 302
    assert balances_by_name(app, group_id) == {'Alice': 500, 'Bob': -500}
    assert settlements_for(app, group_id) == [('Bob', 'Alice', 500)]

    with app.app_context():
        settlement = Expense.query.filter_by(split_type='settlement').one()
        assert settlement.title == 'Begleichung'
        assert settlement.amount_cents == 1000
        assert [(p.user_id, p.share_cents) for p in settlement.participants] == [(alice, 1000)]

    assert client.get(f'/groups/{group_id}').status_code == 200
    assert client.get(f'/groups/{group_id}/settlements').status_code == 200


def test_equal_split_remainder_goes_to_lowest_user_id(client, app, make_user, make_group):
    a = make_user('A')
    b = make_user('B')
    c = make_user('C')
    group_id = make_group('Drei', a, [b, c])
    login(client, 'B')

    _add_expense(client, group_id, title='Pizza', amount='10', paid_by=str(b),
                 participants=[str(c), str(b), str(a)])
    with app.app_context():
        expense = Expense.query.one()
        shares = {p.user_id: p.share_cents for p in expense.participants}
    assert shares == {a: 334, b: 333, c: 333}
    assert sum(shares.values()) == 1000
    assert balances_by_name(app, group_id) == {'B': 667, 'A': -334, 'C': -333}


def test_custom_split(client, app, make_user, make_group):
    alice = make_user('Alice')
    bob = make_user('Bob')
    group_id = make_group('WG', alice, [bob])
    login(client, 'Alice')

    response = _add_expense(client, group_id, title='Essen', amount='27,00', paid_by=str(bob),
                            split_type='custom', participants=[str(alice), str(bob)],
                            **{f'share_{alice}': '12', f'share_{bob}': '15'})
    assert response.status_code == 302
    assert balances_by_name(app, group_id) == {'Bob': 1200, 'Alice': -1200}


def test_custom_split_must_match_total(client, app, make_user, make_group):
    alice = make_user('Alice')
    bob = make_user('Bob')
    group_id = make_group('WG', alice, [bob])
    login(client, 'Alice')

    response = _add_expense(client, group_id, title='Essen', amount='27.00', paid_by=str(bob),
                            split_type='custom', participants=[str(alice), str(bob)],
                            **{f'share_{alice}': '12', f'share_{bob}': '14'})
    assert response.status_code == 200
    with app.app_context():
        assert Expense.query.count() == 0


def test_expense_validation(client, app, make_user, make_group):
    alice = make_user('Alice')
    outsider = make_user('Eve')
    group_id = make_group('WG', alice)
    login(client, 'Alice')

    invalid = [
        dict(title='', amount='5', paid_by=str(alice), participants=[str(alice)]),
        dict(title='X', amount='-5', paid_by=str(alice), participants=[str(alice)]),
        dict(title='X', amount='abc', paid_by=str(alice), participants=[str(alice)]),
        dict(title='X', amount='5', paid_by=str(outsider), participants=[str(alice)]),
        dict(title='X', amount='5', paid_by=str(alice), participants=[str(outsider)]),
        dict(title='X', amount='5', paid_by=str(alice), participants=[]),
        dict(title='X', amount='5', paid_by=str(alice), participants=[str(alice)], date='kein-datum'),
        dict(title='X', amount='5', paid_by=str(alice), participants=[str(alice)], split_type='magic'),
    ]
    for data in invalid:
        assert _add_expense(client, group_id, **data).status_code == 200, data
    with app.app_context():
        assert Expense.query.count() == 0


def test_settlement_validation(client, app, make_user, make_group):
    alice = make_user('Alice')
    bob = make_user('Bob')
    group_id = make_group('WG', alice, [bob])
    login(client, 'Alice')

    invalid = [
        {'paid_by': str(alice), 'recipient': str(alice), 'amount': '5', 'date': '2026-01-01'},
        {'paid_by': str(alice), 'recipient': str(bob), 'amount': '0', 'date': '2026-01-01'},
        {'paid_by': str(alice), 'recipient': '999', 'amount': '5', 'date': '2026-01-01'},
        {'paid_by': str(alice), 'recipient': str(bob), 'amount': '5', 'date': ''},
    ]
    for data in invalid:
        assert client.post(f'/groups/{group_id}/settlements/add', data=data).status_code == 200, data
    with app.app_context():
        assert Expense.query.count() == 0


def test_greedy_settlements_three_people(app, make_user, make_group, make_expense):
    a = make_user('Anna')
    b = make_user('Ben')
    c = make_user('Cem')
    group_id = make_group('Reise', a, [b, c])
    make_expense(group_id, a, 9000, {a: 3000, b: 3000, c: 3000})
    make_expense(group_id, b, 3000, {a: 1000, b: 1000, c: 1000})

    balances = balances_by_name(app, group_id)
    assert balances == {'Anna': 5000, 'Ben': -1000, 'Cem': -4000}
    assert sum(balances.values()) == 0
    assert settlements_for(app, group_id) == [('Cem', 'Anna', 4000), ('Ben', 'Anna', 1000)]


def test_pages_render_with_data(client, app, make_user, make_group, make_expense):
    alice = make_user('Alice')
    bob = make_user('Bob')
    group_id = make_group('WG', alice, [bob])
    make_expense(group_id, alice, 3000, {alice: 1500, bob: 1500}, split_type='equal')
    make_expense(group_id, bob, 1000, {alice: 1000}, title='Begleichung', split_type='settlement')

    login(client, 'Alice')
    for url in ['/dashboard', f'/groups/{group_id}', f'/groups/{group_id}/expenses/add',
                f'/groups/{group_id}/settlements', f'/groups/{group_id}/settlements/add',
                '/groups/create', '/groups/join']:
        assert client.get(url).status_code == 200, url


def test_public_pages_render(client):
    for url in ['/', '/login', '/register']:
        assert client.get(url).status_code == 200, url
