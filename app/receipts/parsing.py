"""
Umwandlung der Erkennungsergebnisse in geprüfte Werte (Cent, Datum, Währung).

Nicht eindeutig lesbare Werte werden nie geschätzt: Sie bleiben leer und die
Position wird als unsicher markiert, damit sie bei der Prüfung auffällt.
"""
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

_CURRENCY_RE = re.compile(r'^[A-Z]{3}$')


@dataclass
class ParsedItem:
    description: str
    quantity: str
    unit_price_cents: int | None
    total_cents: int | None
    kind: str
    uncertain: bool


def parse_cents(value, allow_negative=True, exponent=2):
    """
    '12.50' / '12,50' / '-2' -> int in der kleinsten Währungseinheit, sonst None.
    exponent = Nachkommastellen der Belegwährung (EUR 2, JPY 0, KWD 3).
    """
    if value is None:
        return None
    text = str(value).strip().replace('−', '-')
    if not text:
        return None
    if ',' in text and '.' not in text:
        text = text.replace(',', '.')
    try:
        amount = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    if not amount.is_finite():
        return None
    unit = Decimal(1).scaleb(-exponent)
    cents = int(amount.quantize(unit, rounding=ROUND_HALF_UP).scaleb(exponent))
    if cents < 0 and not allow_negative:
        return None
    return cents


def parse_quantity(value):
    text = str(value or '').strip().replace(',', '.')
    try:
        quantity = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    return quantity if quantity.is_finite() and quantity > 0 else None


def parse_iso_date(value):
    try:
        return date.fromisoformat(str(value or '').strip())
    except ValueError:
        return None


def parse_currency(value):
    code = str(value or '').strip().upper()
    return code if _CURRENCY_RE.match(code) else None


def parse_extracted_items(extracted_items, exponent=2):
    """ExtractedItem-Liste -> ParsedItem-Liste (Beträge in der kleinsten Einheit der Belegwährung)."""
    parsed = []
    for item in extracted_items:
        uncertain = item.uncertain
        description = item.description.strip()[:200]
        if not description:
            description = 'Unbekannte Position'
            uncertain = True

        total = parse_cents(item.line_total, exponent=exponent)
        unit = parse_cents(item.unit_price, exponent=exponent)
        if total is None:
            uncertain = True
            quantity = parse_quantity(item.quantity)
            if unit is not None and quantity is not None:
                # Aus Menge × Einzelpreis abgeleitet, zur Kontrolle als unsicher markiert
                total = int((Decimal(unit) * quantity).quantize(Decimal('1'), rounding=ROUND_HALF_UP))

        if item.kind == 'discount' and total is not None and total > 0:
            total = -total
        if item.kind != 'discount' and total is not None and total < 0 and item.kind != 'item':
            uncertain = True

        parsed.append(ParsedItem(description, item.quantity.strip()[:20], unit, total, item.kind, uncertain))
    return parsed


def sum_known(items):
    return sum(i.total_cents for i in items if i.total_cents is not None)
