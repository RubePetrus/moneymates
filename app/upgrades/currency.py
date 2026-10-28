"""Schema-Erweiterungen für die Mehrwährungsunterstützung (feature/multi-currency)."""
from app.upgrades import AddColumn

# Bestehende Gruppen erhalten EUR, da bisher alle Beträge in EUR erfasst wurden.
# Bestehende Ausgaben behalten leere Kursfelder (= in der Gruppenwährung erfasst).
UPGRADES = [
    AddColumn('group', 'currency', "VARCHAR(3) NOT NULL DEFAULT 'EUR'"),
    AddColumn('expense', 'original_currency', 'VARCHAR(3)'),
    AddColumn('expense', 'original_amount_minor', 'INTEGER'),
    AddColumn('expense', 'exchange_rate', 'VARCHAR(40)'),
    AddColumn('expense', 'rate_date', 'DATE'),
    AddColumn('expense', 'rate_source', 'VARCHAR(20)'),
    AddColumn('expense', 'rate_fetched_at', 'DATETIME'),
]
