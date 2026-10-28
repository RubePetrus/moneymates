"""
Betragsformatierung für die Auswertungen.

Alle Beträge einer Gruppe liegen in der kleinsten Einheit der Abrechnungswährung
vor (bisher immer EUR-Cent). Ist die Mehrwährungsunterstützung (app.currency)
vorhanden, wird deren währungsgerechte Formatierung verwendet; andernfalls gilt
EUR mit zwei Nachkommastellen. Es werden niemals Beträge verschiedener Gruppen
(und damit möglicherweise verschiedener Währungen) addiert.
"""
from decimal import Decimal

try:  # Mehrwährung (feature/multi-currency) ist optional
    from app.currency.money import format_money as _format_money, from_minor as _from_minor
except ImportError:  # pragma: no cover - abhängig vom Merge-Stand
    _format_money = None
    _from_minor = None

DEFAULT_CURRENCY = 'EUR'


def group_currency(group):
    return getattr(group, 'currency', None) or DEFAULT_CURRENCY


def to_major(minor, currency):
    """Betrag in der Haupteinheit als Decimal (für Diagramme)."""
    if _from_minor is not None:
        return _from_minor(minor, currency)
    return (Decimal(int(minor)) / 100).quantize(Decimal('0.01'))


def number_format(currency):
    """Nachkommastellen und Symbol für die Formatierung im Browser (Diagramm-Tooltips)."""
    number, _, symbol = format_amount(0, currency).partition(' ')
    return {'decimals': len(number.partition('.')[2]), 'symbol': symbol}


def format_amount(minor, currency, signed=False):
    if _format_money is not None:
        return _format_money(minor, currency, signed=signed)
    symbol = '€' if currency == 'EUR' else currency
    text = f'{to_major(minor, currency):.2f} {symbol}'
    if signed and minor > 0:
        text = '+' + text
    return text
