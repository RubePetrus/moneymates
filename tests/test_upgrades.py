"""Tests für den Upgrade-Mechanismus (flask upgrade-db) mit einer befüllten Bestandsdatenbank."""
import pytest

from app import create_app, db
from app.models import Group
from app.upgrades import run_upgrades, pending_changes
from legacy_db import create_legacy_db


@pytest.fixture
def legacy_app(tmp_path):
    db_path = create_legacy_db(tmp_path / 'moneymates.db')
    app = create_app({
        'TESTING': True,
        'SECRET_KEY': 'test',
        'SQLALCHEMY_DATABASE_URI': f'sqlite:///{db_path}',
    })
    yield app, db_path
    with app.app_context():
        db.engine.dispose()


def test_upgrade_keeps_existing_data_and_balances(legacy_app):
    from app.routes.expenses import calculate_balances
    app, _ = legacy_app
    with app.app_context():
        run_upgrades()
        assert pending_changes() == ([], [])
        group = db.session.get(Group, 1)
        assert len(group.expenses) == 2
        assert dict(calculate_balances(group)) == {'Alice': 500, 'Bob': -500}


def test_upgrade_creates_backup_only_when_needed(legacy_app):
    app, db_path = legacy_app
    with app.app_context():
        missing_tables, missing_columns = pending_changes()
        result = run_upgrades()
        if missing_tables or missing_columns:
            assert result['backup'] is not None
        else:
            assert result['backup'] is None
        # zweiter Lauf ist idempotent und erzeugt keine weitere Sicherung
        second = run_upgrades()
        assert second == {'created_tables': [], 'added_columns': [], 'backup': None}


def test_upgrade_on_fresh_database_creates_schema(tmp_path):
    app = create_app({'TESTING': True, 'SECRET_KEY': 'test',
                      'SQLALCHEMY_DATABASE_URI': f'sqlite:///{tmp_path / "neu.db"}'})
    with app.app_context():
        result = run_upgrades()
        assert result['backup'] is None
        assert 'expense' in result['created_tables']
        assert pending_changes() == ([], [])
        db.engine.dispose()


def test_upgrade_cli_command(legacy_app):
    app, _ = legacy_app
    result = app.test_cli_runner().invoke(args=['upgrade-db'])
    assert result.exit_code == 0, result.output
    result = app.test_cli_runner().invoke(args=['upgrade-db'])
    assert 'bereits aktuell' in result.output


@pytest.fixture
def no_dotenv(monkeypatch):
    """Verhindert, dass eine lokale .env des Entwicklers die Konfigurationstests beeinflusst."""
    monkeypatch.setattr('app.load_dotenv', lambda: None)


def test_secret_key_required_in_production(monkeypatch, no_dotenv):
    monkeypatch.delenv('SECRET_KEY', raising=False)
    monkeypatch.setenv('MONEYMATES_ENV', 'production')
    with pytest.raises(RuntimeError):
        create_app({'SQLALCHEMY_DATABASE_URI': 'sqlite://'})


def test_secret_key_random_in_development(monkeypatch, no_dotenv):
    monkeypatch.delenv('SECRET_KEY', raising=False)
    monkeypatch.setenv('MONEYMATES_ENV', 'development')
    first = create_app({'SQLALCHEMY_DATABASE_URI': 'sqlite://'}).config['SECRET_KEY']
    second = create_app({'SQLALCHEMY_DATABASE_URI': 'sqlite://'}).config['SECRET_KEY']
    assert first and second and first != second
    assert first != 'moneymates-dev-secret-key'


def test_secret_key_from_environment(monkeypatch, no_dotenv):
    monkeypatch.setenv('SECRET_KEY', 'aus-der-umgebung')
    assert create_app({'SQLALCHEMY_DATABASE_URI': 'sqlite://'}).config['SECRET_KEY'] == 'aus-der-umgebung'
