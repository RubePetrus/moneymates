"""
Exakte Geldarithmetik.

Beträge werden als ganze Zahl in der kleinsten Einheit der jeweiligen Währung
gespeichert (EUR: Cent, JPY: Yen, KWD: Fils = 1/1000). Umrechnungen laufen über
``Decimal``; gerundet wird kaufmännisch (ROUND_HALF_UP) auf die Zielwährung.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

from app.currency.codes import exponent_of, get_currency

RATE_SIGNIFICANT_DIGITS = 16


def _unit(code):
    return Decimal(1).scaleb(-exponent_of(code))


def parse_minor(value, code):
    """
    Wandelt eine Benutzereingabe ("12,5", "1000") in die kleinste Einheit um.
    Gibt None bei ungültiger Eingabe zurück. Überzählige Nachkommastellen werden
    – wie bisher bei parse_cents – kaufmännisch gerundet.
    """
    try:
        amount = Decimal(str(value).replace(',', '.').strip())
    except (InvalidOperation, ValueError):
        return None
    if not amount.is_finite():
        return None
    return to_minor(amount, code)


def to_minor(amount, code):
    """Decimal-Betrag -> int in der kleinsten Einheit."""
    quantized = Decimal(amount).quantize(_unit(code), rounding=ROUND_HALF_UP)
    return int(quantized.scaleb(exponent_of(code)))


def from_minor(minor, code):
    """int in der kleinsten Einheit -> Decimal-Betrag mit korrekter Nachkommastellenzahl."""
    return Decimal(int(minor)).scaleb(-exponent_of(code)).quantize(_unit(code))


def parse_rate(value):
    """Wandelt eine Kurs-Eingabe in einen positiven Decimal um, sonst None."""
    try:
        rate = Decimal(str(value).replace(',', '.').strip())
    except (InvalidOperation, ValueError):
        return None
    if not rate.is_finite() or rate <= 0:
        return None
    return normalize_rate(rate)


def normalize_rate(rate):
    """Begrenzt einen Kurs auf eine feste Anzahl signifikanter Stellen (für die Speicherung als Text)."""
    with localcontext() as ctx:
        ctx.prec = RATE_SIGNIFICANT_DIGITS
        return (+Decimal(rate)).normalize()


def convert_minor(amount_minor, from_code, to_code, rate):
    """
    Rechnet einen Betrag (kleinste Einheit von from_code) mit rate
    (1 from_code = rate to_code) in die kleinste Einheit von to_code um.
    """
    if from_code == to_code:
        return int(amount_minor)
    target = from_minor(amount_minor, from_code) * Decimal(rate)
    return to_minor(target, to_code)


def allocate(total_minor, weights):
    """
    Verteilt total_minor proportional zu weights ({key: int}) nach dem
    Largest-Remainder-Verfahren. Die Summe des Ergebnisses ist immer exakt total_minor.
    Bei gleichen Resten erhält der kleinste Schlüssel die zusätzliche Einheit.
    """
    weight_sum = sum(weights.values())
    if weight_sum <= 0:
        raise ValueError('Die Gewichte müssen in Summe positiv sein.')

    result = {}
    remainders = []
    for key, weight in weights.items():
        quotient, remainder = divmod(total_minor * weight, weight_sum)
        result[key] = quotient
        remainders.append((-remainder, key))

    missing = total_minor - sum(result.values())
    for _, key in sorted(remainders)[:missing]:
        result[key] += 1
    return result


def format_money(minor, code, signed=False):
    """Formatiert einen Betrag wie bisher in MoneyMates ("12.50 €"), aber mit währungsgerechten Nachkommastellen."""
    currency = get_currency(code)
    if currency is None:
        return f'{minor} {code}'
    amount = from_minor(minor, code)
    text = f'{amount:.{currency.exponent}f} {currency.symbol}'
    if signed and minor > 0:
        text = '+' + text
    return text


def format_rate(rate, digits=6):
    """Kurs mit begrenzter Anzahl signifikanter Stellen für die Anzeige."""
    with localcontext() as ctx:
        ctx.prec = digits
        value = (+Decimal(rate)).normalize()
    text = format(value, 'f')
    return text
