"""
Kursanbieter für Wechselkurse.

Jeder Anbieter implementiert ``get_rate(base, quote, on_date)`` und liefert einen
``RateQuote`` (1 base = rate quote) oder wirft ``RateUnavailable``. Der Standard-
anbieter ist Frankfurter (https://frankfurter.dev), der die Referenzkurse der
Europäischen Zentralbank ohne API-Key bereitstellt.
"""
import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.currency.money import normalize_rate


class RateUnavailable(Exception):
    """Für das Währungspaar/Datum konnte kein Kurs ermittelt werden."""


@dataclass(frozen=True)
class RateQuote:
    rate: Decimal      # 1 base = rate quote
    rate_date: date    # Datum, für das der Kurs veröffentlicht wurde
    source: str


class RateProvider:
    name = 'base'

    def get_rate(self, base, quote, on_date):  # pragma: no cover - Interface
        raise NotImplementedError


class DemoRateProvider(RateProvider):
    """
    Feste, nachvollziehbare Demo-Kurse für Präsentationen ohne Internetverbindung
    (FX_PROVIDER=demo). Die Werte sind gerundete Beispielkurse und KEINE Marktkurse;
    sie werden mit der Quelle „demo“ gespeichert und so in der Oberfläche gekennzeichnet.
    """
    name = 'demo'

    # 1 EUR = x Währung
    EUR_RATES = {
        'EUR': '1', 'USD': '1.10', 'GBP': '0.85', 'CHF': '0.95', 'TRY': '38.00', 'THB': '38.50',
        'JPY': '160', 'AUD': '1.65', 'CAD': '1.50', 'DKK': '7.46', 'SEK': '11.20', 'NOK': '11.50',
        'PLN': '4.30', 'CZK': '25.00', 'HUF': '400', 'CNY': '7.80', 'HKD': '8.50', 'SGD': '1.45',
        'KRW': '1500', 'INR': '92.00', 'IDR': '17500', 'MYR': '5.00', 'PHP': '62.00', 'MXN': '20.00',
        'BRL': '6.00', 'ZAR': '20.00', 'NZD': '1.80', 'ILS': '4.00', 'ISK': '150', 'RON': '5.00',
        'BGN': '1.96',
    }

    def get_rate(self, base, quote, on_date):
        rates = {code: Decimal(value) for code, value in self.EUR_RATES.items()}
        if base not in rates or quote not in rates:
            raise RateUnavailable(f'Für {base}/{quote} gibt es keinen Demo-Kurs.')
        return RateQuote(normalize_rate(rates[quote] / rates[base]), on_date, self.name)


class FrankfurterProvider(RateProvider):
    """
    EZB-Referenzkurse über die Frankfurter-API.

    Die Kurse werden immer mit Basis EUR abgefragt und als Kreuzkurs mit voller
    Decimal-Genauigkeit berechnet, damit keine von der API gerundeten Kreuzkurse
    verwendet werden. An Wochenenden/Feiertagen liefert die API den letzten
    veröffentlichten Kurs; dessen Datum wird als rate_date gespeichert.
    """
    name = 'frankfurter'

    def __init__(self, base_url='https://api.frankfurter.dev/v1', timeout=8):
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout

    def _fetch(self, url):
        request = urllib.request.Request(url, headers={'Accept': 'application/json',
                                                       'User-Agent': 'MoneyMates'})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode('utf-8'), parse_float=Decimal)
        except urllib.error.HTTPError as exc:
            raise RateUnavailable(f'Kursanbieter antwortete mit HTTP {exc.code}.') from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RateUnavailable('Kursanbieter ist nicht erreichbar.') from exc
        except (ValueError, UnicodeDecodeError) as exc:
            raise RateUnavailable('Ungültige Antwort des Kursanbieters.') from exc

    def get_rate(self, base, quote, on_date):
        symbols = sorted({code for code in (base, quote) if code != 'EUR'})
        if not symbols:
            return RateQuote(Decimal(1), on_date, self.name)

        endpoint = 'latest' if on_date >= date.today() else on_date.isoformat()
        data = self._fetch(f'{self.base_url}/{endpoint}?base=EUR&symbols={",".join(symbols)}')

        try:
            rates = {'EUR': Decimal(1)}
            rates.update({code: Decimal(value) for code, value in data['rates'].items()})
            rate_date = date.fromisoformat(data['date'])
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise RateUnavailable('Ungültige Antwort des Kursanbieters.') from exc

        if base not in rates or quote not in rates or rates[base] <= 0:
            raise RateUnavailable(f'Für {base}/{quote} veröffentlicht der Anbieter keinen Kurs.')

        return RateQuote(normalize_rate(rates[quote] / rates[base]), rate_date, self.name)
