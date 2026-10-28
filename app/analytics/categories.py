"""Feste Ausgabenkategorien. Der Schlüssel wird in Expense.category gespeichert."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    icon: str        # Bootstrap-Icon
    color: str       # Diagrammfarbe (heller Hintergrund)
    color_dark: str  # Diagrammfarbe (dunkler Hintergrund)


# Reihenfolge = feste Farb- und Diagrammreihenfolge. Die Farben sind so gewählt, dass
# benachbarte Kategorien auch bei Farbsehschwäche unterscheidbar bleiben (geprüft mit
# einem CVD-Validator). Jede Kategorie behält ihre Farbe, unabhängig von Filtern.
CATEGORIES = [
    Category('accommodation', 'Unterkunft', 'bi-house-door', '#2a78d6', '#3987e5'),
    Category('restaurant', 'Restaurants', 'bi-cup-hot', '#eb6834', '#d95926'),
    Category('groceries', 'Lebensmittel', 'bi-basket', '#1baf7a', '#199e70'),
    Category('transport', 'Transport', 'bi-train-front', '#eda100', '#c98500'),
    Category('leisure', 'Freizeit', 'bi-ticket-perforated', '#e87ba4', '#d55181'),
    Category('other', 'Sonstiges', 'bi-three-dots', '#008300', '#008300'),
]

CATEGORY_MAP = {c.key: c for c in CATEGORIES}
DEFAULT_CATEGORY = 'other'


def get_category(key):
    """Kategorie zum Schlüssel; unbekannte oder leere Schlüssel ergeben „Sonstiges“."""
    return CATEGORY_MAP.get(key or DEFAULT_CATEGORY, CATEGORY_MAP[DEFAULT_CATEGORY])


def is_valid_category(key):
    return key in CATEGORY_MAP
