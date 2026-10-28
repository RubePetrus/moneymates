"""
Umrechnung von Ausgaben in die Abrechnungswährung einer Gruppe.

Öffentliche Schnittstelle (auch für andere Features, z. B. die Belegerkennung):

    conversion = convert_for_group(group, 'THB', 100000, date(2026, 3, 1))
    apply_conversion(expense, conversion)

Der ermittelte Kurs wird an der Ausgabe eingefroren gespeichert. Spätere
Kursänderungen wirken sich auf bestehende Ausgaben daher nicht aus.
"""
import os
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal

from flask import current_app
from sqlalchemy.exc import IntegrityError

from app import db
from app.currency.money import convert_minor
from app.currency.rates import DemoRateProvider, FrankfurterProvider, RateQuote, RateUnavailable
from app.models import ExchangeRate

SOURCE_IDENTITY = 'identity'
SOURCE_MANUAL = 'manual'

SOURCE_LABELS = {
    'frankfurter': 'EZB-Referenzkurs (Frankfurter)',
    'demo': 'Demo-Kurs (simuliert, kein Marktkurs)',
    SOURCE_MANUAL: 'manuell eingegeben',
    SOURCE_IDENTITY: 'keine Umrechnung',
}

_PROVIDER_KEY = 'moneymates_fx_provider'


@dataclass(frozen=True)
class Conversion:
    original_currency: str
    original_amount_minor: int
    amount_minor: int          # in der Gruppenwährung
    rate: Decimal              # 1 original_currency = rate Gruppenwährung
    rate_date: date
    source: str
    fetched_at: datetime | None


def _setting(name, default):
    return current_app.config.get(name) or os.environ.get(name) or default


def get_rate_provider():
    """Liefert den konfigurierten Kursanbieter (in Tests per app.extensions austauschbar)."""
    provider = current_app.extensions.get(_PROVIDER_KEY)
    if provider is None:
        name = _setting('FX_PROVIDER', 'frankfurter').lower()
        if name == 'demo':
            provider = DemoRateProvider()
            current_app.extensions[_PROVIDER_KEY] = provider
            return provider
        if name != 'frankfurter':
            raise RuntimeError(f'Unbekannter Kursanbieter FX_PROVIDER={name!r}.')
        provider = FrankfurterProvider(
            base_url=_setting('FX_FRANKFURTER_URL', 'https://api.frankfurter.dev/v1'),
            timeout=float(_setting('FX_TIMEOUT_SECONDS', 8)),
        )
        current_app.extensions[_PROVIDER_KEY] = provider
    return provider


def set_rate_provider(app, provider):
    app.extensions[_PROVIDER_KEY] = provider


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_exchange_rate(base, quote, on_date):
    """
    Kurs 1 base = x quote zum Datum on_date. Gibt (RateQuote, fetched_at) zurück.
    Kurse für vergangene Tage sind endgültig und werden zwischengespeichert;
    bei einem Ausfall des Anbieters wird der Zwischenspeicher genutzt.
    Wirft RateUnavailable, wenn kein Kurs ermittelt werden kann.
    """
    if base == quote:
        return RateQuote(Decimal(1), on_date, SOURCE_IDENTITY), None

    provider = get_rate_provider()
    cached = (ExchangeRate.query
              .filter_by(base=base, quote=quote, requested_date=on_date, source=provider.name)
              .order_by(ExchangeRate.fetched_at.desc())
              .first())
    if cached is not None:
        return RateQuote(Decimal(cached.rate), cached.rate_date, cached.source), cached.fetched_at

    rate_quote = provider.get_rate(base, quote, on_date)
    fetched_at = _now()

    if on_date < date.today():
        try:
            with db.session.begin_nested():
                db.session.add(ExchangeRate(
                    base=base, quote=quote, requested_date=on_date, rate_date=rate_quote.rate_date,
                    rate=str(rate_quote.rate), source=rate_quote.source, fetched_at=fetched_at,
                ))
        except IntegrityError:
            pass  # parallel bereits gespeichert
    return rate_quote, fetched_at


def convert_for_group(group, currency, amount_minor, on_date, manual_rate=None):
    """
    Rechnet amount_minor (kleinste Einheit von currency) in die Gruppenwährung um.
    manual_rate (Decimal, 1 currency = x Gruppenwährung) überschreibt den Kursabruf.
    """
    target = group.currency
    if currency == target:
        rate_quote, fetched_at = RateQuote(Decimal(1), on_date, SOURCE_IDENTITY), None
    elif manual_rate is not None:
        rate_quote, fetched_at = RateQuote(Decimal(manual_rate), on_date, SOURCE_MANUAL), _now()
    else:
        rate_quote, fetched_at = get_exchange_rate(currency, target, on_date)

    return Conversion(
        original_currency=currency,
        original_amount_minor=int(amount_minor),
        amount_minor=convert_minor(amount_minor, currency, target, rate_quote.rate),
        rate=rate_quote.rate,
        rate_date=rate_quote.rate_date,
        source=rate_quote.source,
        fetched_at=fetched_at,
    )


def apply_conversion(expense, conversion):
    """Überträgt Betrag und Kursinformationen auf eine (neue) Ausgabe."""
    expense.amount_cents = conversion.amount_minor
    expense.original_currency = conversion.original_currency
    expense.original_amount_minor = conversion.original_amount_minor
    expense.exchange_rate = str(conversion.rate)
    expense.rate_date = conversion.rate_date
    expense.rate_source = conversion.source
    expense.rate_fetched_at = conversion.fetched_at
    return expense


__all__ = [
    'Conversion', 'RateUnavailable', 'SOURCE_LABELS', 'apply_conversion',
    'convert_for_group', 'get_exchange_rate', 'get_rate_provider', 'set_rate_provider',
]
