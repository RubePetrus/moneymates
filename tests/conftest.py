"""
Gemeinsame Test-Fixtures für MoneyMates.

Jeder Test bekommt eine frische In-Memory-SQLite-Datenbank. Der App-Kontext
wird nur für die Vorbereitung geöffnet, damit Requests des Test-Clients
jeweils einen eigenen Kontext (und damit einen frischen current_user) erhalten.
"""
from datetime import date

import pytest
from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import User, Group, GroupMember, Expense, ExpenseParticipant

TEST_PASSWORD = 'geheim123'


@pytest.fixture
def app():
    app = create_app({
        'TESTING': True,
        'SECRET_KEY': 'test-secret-key',
        'SQLALCHEMY_DATABASE_URI': 'sqlite://',
        'WTF_CSRF_ENABLED': False,
    })
    with app.app_context():
        db.create_all()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def make_user(app):
    def _make_user(username):
        with app.app_context():
            user = User(
                username=username,
                email=f'{username.lower()}@example.org',
                password=generate_password_hash(TEST_PASSWORD),
            )
            db.session.add(user)
            db.session.commit()
            return user.id
    return _make_user


@pytest.fixture
def make_group(app):
    def _make_group(name, owner_id, member_ids=(), invite_code=None):
        with app.app_context():
            group = Group(name=name, invite_code=invite_code or f'code{owner_id}{name[:4]}', created_by=owner_id)
            db.session.add(group)
            db.session.flush()
            for uid in dict.fromkeys([owner_id, *member_ids]):
                db.session.add(GroupMember(user_id=uid, group_id=group.id))
            db.session.commit()
            return group.id
    return _make_group


@pytest.fixture
def make_expense(app):
    """Legt eine Ausgabe direkt in der DB an. shares: {user_id: cents}."""
    def _make_expense(group_id, paid_by, amount_cents, shares, title='Test', split_type='custom',
                      expense_date=None):
        with app.app_context():
            expense = Expense(
                title=title, amount_cents=amount_cents, date=expense_date or date(2026, 1, 15),
                group_id=group_id, paid_by=paid_by, split_type=split_type,
            )
            db.session.add(expense)
            db.session.flush()
            for uid, share in shares.items():
                db.session.add(ExpenseParticipant(expense_id=expense.id, user_id=uid, share_cents=share))
            db.session.commit()
            return expense.id
    return _make_expense


def login(client, username, password=TEST_PASSWORD):
    return client.post('/login', data={'username': username, 'password': password})


def logout(client):
    """Logout per POST; fällt auf GET zurück, solange die Route nur GET erlaubt."""
    response = client.post('/logout')
    if response.status_code == 405:
        response = client.get('/logout')
    return response


def balances_by_name(app, group_id):
    from app.routes.expenses import calculate_balances
    with app.app_context():
        return dict(calculate_balances(db.session.get(Group, group_id)))


def settlements_for(app, group_id):
    from app.routes.expenses import calculate_settlements
    with app.app_context():
        return calculate_settlements(db.session.get(Group, group_id))


@pytest.fixture
def today():
    return date.today()
