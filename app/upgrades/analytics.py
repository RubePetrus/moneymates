"""Schema-Erweiterungen für die Ausgabenanalyse (feature/expense-analytics)."""
from app.upgrades import AddColumn

# Bestehende Ausgaben erhalten die Kategorie „Sonstiges“.
UPGRADES = [
    AddColumn('expense', 'category', "VARCHAR(20) NOT NULL DEFAULT 'other'"),
]
