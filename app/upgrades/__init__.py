"""
Idempotente Schema-Upgrades für bestehende Datenbanken.

Jedes Feature legt in diesem Paket ein eigenes Modul ab, das eine Liste
``UPGRADES`` mit ``AddColumn``-Einträgen bereitstellt. Neue Tabellen werden
über ``db.create_all()`` angelegt, neue Spalten bestehender Tabellen per
``ALTER TABLE ... ADD COLUMN``. Vorhandene Daten werden nie gelöscht.

Vor jeder Schemaänderung an einer dateibasierten SQLite-Datenbank wird
automatisch eine Sicherungskopie erstellt.
"""
import importlib
import pkgutil
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import click
from sqlalchemy import inspect, text

from app import db


@dataclass(frozen=True)
class AddColumn:
    table: str
    column: str
    ddl: str  # z. B. "VARCHAR(3) NOT NULL DEFAULT 'EUR'"

    def describe(self):
        return f'Spalte {self.table}.{self.column} hinzufügen'


def collect_upgrades():
    """Sammelt die UPGRADES aller Module dieses Pakets (alphabetisch nach Modulname)."""
    steps = []
    for module_info in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
        module = importlib.import_module(f'{__name__}.{module_info.name}')
        steps.extend(getattr(module, 'UPGRADES', []))
    return steps


def pending_changes():
    """Gibt (fehlende Tabellen, fehlende Spalten) zurück, ohne etwas zu verändern."""
    inspector = inspect(db.engine)
    existing_tables = set(inspector.get_table_names())
    missing_tables = [t for t in db.metadata.sorted_tables if t.name not in existing_tables]

    missing_columns = []
    for step in collect_upgrades():
        if step.table not in existing_tables:
            continue  # Tabelle wird von create_all() vollständig neu angelegt
        columns = {c['name'] for c in inspector.get_columns(step.table)}
        if step.column not in columns:
            missing_columns.append(step)
    return missing_tables, missing_columns


def backup_database():
    """Erstellt eine konsistente Kopie einer SQLite-Datei. Gibt den Pfad oder None zurück."""
    url = db.engine.url
    if url.get_backend_name() != 'sqlite' or not url.database or url.database == ':memory:':
        return None
    source = Path(url.database)
    if not source.exists() or source.stat().st_size == 0:
        return None
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    target = source.with_name(f'{source.stem}.backup-{stamp}{source.suffix}')
    src_conn = sqlite3.connect(source)
    dst_conn = sqlite3.connect(target)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()
    return target


def run_upgrades():
    """
    Bringt das Schema auf den aktuellen Stand. Muss im App-Kontext laufen.
    Gibt ein dict mit den durchgeführten Änderungen und dem Backup-Pfad zurück.
    """
    had_tables = bool(inspect(db.engine).get_table_names())
    missing_tables, missing_columns = pending_changes()

    backup_path = None
    if had_tables and (missing_tables or missing_columns):
        backup_path = backup_database()

    db.create_all()
    with db.engine.begin() as conn:
        for step in missing_columns:
            conn.execute(text(f'ALTER TABLE "{step.table}" ADD COLUMN "{step.column}" {step.ddl}'))

    return {
        'created_tables': [t.name for t in missing_tables],
        'added_columns': [step.describe() for step in missing_columns],
        'backup': str(backup_path) if backup_path else None,
    }


def register_cli(app):
    @app.cli.command('upgrade-db')
    def upgrade_db_command():
        """Aktualisiert das Datenbankschema ohne Datenverlust (mit Backup)."""
        result = run_upgrades()
        if result['backup']:
            click.echo(f'Sicherung erstellt: {result["backup"]}')
        for name in result['created_tables']:
            click.echo(f'Tabelle angelegt: {name}')
        for description in result['added_columns']:
            click.echo(description)
        if not result['created_tables'] and not result['added_columns']:
            click.echo('Datenbankschema ist bereits aktuell.')
