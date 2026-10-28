"""
Optionaler Live-Test gegen die echte Frankfurter-API.
Ausführen mit:  MONEYMATES_LIVE_TESTS=1 pytest tests/test_currency_live.py
"""
import os
from datetime import date
from decimal import Decimal

import pytest

from app.currency.money import convert_minor
from app.currency.rates import FrankfurterProvider

pytestmark = pytest.mark.skipif(os.environ.get('MONEYMATES_LIVE_TESTS') != '1',
                                reason='Live-Tests nur mit MONEYMATES_LIVE_TESTS=1')


def test_frankfurter_historical_rate_live():
    quote = FrankfurterProvider().get_rate('THB', 'EUR', date(2024, 3, 16))  # Samstag
    assert quote.rate_date == date(2024, 3, 15)
    # EZB 15.03.2024: 1 EUR = 39.053 THB
    assert abs(quote.rate - Decimal(1) / Decimal('39.053')) < Decimal('1e-15')
    assert convert_minor(100000, 'THB', 'EUR', quote.rate) == 2561


def test_frankfurter_latest_rate_live():
    quote = FrankfurterProvider().get_rate('USD', 'EUR', date.today())
    assert Decimal('0.5') < quote.rate < Decimal('1.5')
    assert (date.today() - quote.rate_date).days <= 7
