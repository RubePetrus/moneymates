"""
ISO-4217-Währungen mit ihrer Anzahl an Nachkommastellen (Exponent der kleinsten Einheit).

Weitere Währungen lassen sich durch einen zusätzlichen Eintrag ergänzen. Ob für
eine Währung automatisch ein Kurs abgerufen werden kann, hängt vom Kursanbieter ab;
andernfalls kann beim Erfassen ein manueller Kurs angegeben werden.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Currency:
    code: str
    name: str
    exponent: int
    symbol: str


_CURRENCIES = [
    # Häufig genutzte Reisewährungen (alle über die EZB/Frankfurter verfügbar)
    Currency('EUR', 'Euro', 2, '€'),
    Currency('USD', 'US-Dollar', 2, '$'),
    Currency('GBP', 'Britisches Pfund', 2, '£'),
    Currency('CHF', 'Schweizer Franken', 2, 'CHF'),
    Currency('TRY', 'Türkische Lira', 2, '₺'),
    Currency('THB', 'Thailändischer Baht', 2, '฿'),
    Currency('JPY', 'Japanischer Yen', 0, '¥'),
    Currency('AUD', 'Australischer Dollar', 2, 'A$'),
    Currency('BGN', 'Bulgarischer Lew', 2, 'BGN'),
    Currency('BRL', 'Brasilianischer Real', 2, 'R$'),
    Currency('CAD', 'Kanadischer Dollar', 2, 'C$'),
    Currency('CNY', 'Chinesischer Renminbi', 2, 'CN¥'),
    Currency('CZK', 'Tschechische Krone', 2, 'Kč'),
    Currency('DKK', 'Dänische Krone', 2, 'DKK'),
    Currency('HKD', 'Hongkong-Dollar', 2, 'HK$'),
    Currency('HUF', 'Ungarischer Forint', 2, 'Ft'),
    Currency('IDR', 'Indonesische Rupiah', 2, 'Rp'),
    Currency('ILS', 'Israelischer Schekel', 2, '₪'),
    Currency('INR', 'Indische Rupie', 2, '₹'),
    Currency('ISK', 'Isländische Krone', 0, 'ISK'),
    Currency('KRW', 'Südkoreanischer Won', 0, '₩'),
    Currency('MXN', 'Mexikanischer Peso', 2, 'MX$'),
    Currency('MYR', 'Malaysischer Ringgit', 2, 'RM'),
    Currency('NOK', 'Norwegische Krone', 2, 'NOK'),
    Currency('NZD', 'Neuseeland-Dollar', 2, 'NZ$'),
    Currency('PHP', 'Philippinischer Peso', 2, '₱'),
    Currency('PLN', 'Polnischer Złoty', 2, 'zł'),
    Currency('RON', 'Rumänischer Leu', 2, 'RON'),
    Currency('SEK', 'Schwedische Krone', 2, 'SEK'),
    Currency('SGD', 'Singapur-Dollar', 2, 'S$'),
    Currency('ZAR', 'Südafrikanischer Rand', 2, 'R'),
    # Nicht von der EZB veröffentlicht – nur mit manuellem Kurs nutzbar
    Currency('AED', 'VAE-Dirham', 2, 'AED'),
    Currency('EGP', 'Ägyptisches Pfund', 2, 'EGP'),
    Currency('VND', 'Vietnamesischer Dong', 0, '₫'),
    Currency('CLP', 'Chilenischer Peso', 0, 'CLP'),
    Currency('BHD', 'Bahrain-Dinar', 3, 'BHD'),
    Currency('JOD', 'Jordanischer Dinar', 3, 'JOD'),
    Currency('KWD', 'Kuwait-Dinar', 3, 'KWD'),
    Currency('OMR', 'Omanischer Rial', 3, 'OMR'),
    Currency('TND', 'Tunesischer Dinar', 3, 'TND'),
]

CURRENCIES = {c.code: c for c in _CURRENCIES}
DEFAULT_CURRENCY = 'EUR'


def get_currency(code):
    """Gibt die Währung zum ISO-Code zurück oder None, wenn sie nicht unterstützt wird."""
    if not code:
        return None
    return CURRENCIES.get(str(code).strip().upper())


def is_supported(code):
    return get_currency(code) is not None


def exponent_of(code):
    currency = get_currency(code)
    if currency is None:
        raise ValueError(f'Nicht unterstützte Währung: {code!r}')
    return currency.exponent


def currency_choices():
    """(code, Anzeigename) für Auswahlfelder, sortiert nach Code."""
    return [(c.code, f'{c.code} – {c.name}') for c in sorted(_CURRENCIES, key=lambda c: c.code)]
