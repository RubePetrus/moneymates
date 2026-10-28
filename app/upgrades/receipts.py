"""
Schema-Erweiterungen für die Belegerkennung.

Die Tabellen receipt, receipt_item und receipt_item_assignment legt der
Upgrade-Runner über db.create_all() an. Für Datenbanken, die bereits mit dem
Stand von feature/ai-receipt-scanning angelegt wurden, ergänzt dieses Modul die
im Prototyp hinzugekommene Kategorie-Spalte.
"""
from app.upgrades import AddColumn

UPGRADES = [
    AddColumn('receipt', 'category', 'VARCHAR(20)'),
]
