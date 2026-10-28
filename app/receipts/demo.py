"""
Demo-Modus der Belegerkennung (ohne API-Key).

Für die mitgelieferten Demo-Belege (app/static/demo/receipts) sind die
Erkennungsergebnisse hinterlegt. Ein hochgeladenes Bild wird nur dann
„erkannt“, wenn es exakt einem Demo-Beleg entspricht (Prüfsumme nach der
Bildbereinigung). Alle anderen Bilder werden NICHT analysiert – dann ist die
manuelle Erfassung vorgesehen. Simulierte Ergebnisse sind immer als solche
gekennzeichnet.
"""
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from flask import current_app

from app.receipts.extraction import (ExtractedItem, ExtractedReceipt, ReceiptExtractor,
                                     RecognitionUnavailable)

DEMO_DIR = Path('app') / 'static' / 'demo' / 'receipts'


@dataclass(frozen=True)
class DemoReceipt:
    key: str
    filename: str
    title: str
    description: str
    category: str
    result: dict
    header_lines: tuple = ()
    footer_lines: tuple = ()


def _item(description, quantity, unit_price, line_total, kind='item'):
    return {'description': description, 'quantity': quantity, 'unit_price': unit_price,
            'line_total': line_total, 'kind': kind, 'uncertain': False}


DEMO_RECEIPTS = [
    DemoReceipt(
        key='trattoria-eur',
        filename='demo-trattoria-eur.png',
        title='Restaurant in Berlin (EUR)',
        description='Abendessen mit 4 Positionen – Artikel einzeln oder gemeinsam zuordnen.',
        category='restaurant',
        header_lines=('Oranienstr. 12, 10999 Berlin',),
        footer_lines=('MwSt. 19% in den Preisen enthalten',),
        result={
            'readable': True, 'merchant': 'Trattoria Roma', 'date': '2026-05-08', 'currency': 'EUR',
            'total': '41.50', 'tax_included_in_prices': True,
            'items': [
                _item('Pizza Margherita', '1', '12.00', '12.00'),
                _item('Pasta Carbonara', '1', '15.00', '15.00'),
                _item('Getränke', '2', '4.00', '8.00'),
                _item('Tiramisu', '1', '6.50', '6.50'),
            ],
        },
    ),
    DemoReceipt(
        key='baan-thai-thb',
        filename='demo-baan-thai-thb.png',
        title='Restaurant in Bangkok (THB)',
        description='Fremdwährung mit Servicegebühr – wird in die Gruppenwährung umgerechnet.',
        category='restaurant',
        header_lines=('Sukhumvit Soi 11, Bangkok',),
        footer_lines=('VAT 7% included',),
        result={
            'readable': True, 'merchant': 'Baan Thai Restaurant', 'date': '2026-03-12', 'currency': 'THB',
            'total': '770.00', 'tax_included_in_prices': True,
            'items': [
                _item('Pad Thai', '1', '180.00', '180.00'),
                _item('Green Curry', '1', '220.00', '220.00'),
                _item('Mango Sticky Rice', '1', '120.00', '120.00'),
                _item('Singha Beer', '2', '90.00', '180.00'),
                _item('Service Charge 10%', '', '', '70.00', kind='fee'),
            ],
        },
    ),
    DemoReceipt(
        key='familymart-jpy',
        filename='demo-familymart-jpy.png',
        title='Supermarkt in Tokio (JPY)',
        description='Yen ohne Nachkommastellen – ideal für eine Gruppe mit JPY-Abrechnung.',
        category='groceries',
        header_lines=('Shibuya 2-21-1, Tokyo',),
        footer_lines=('Consumption tax included',),
        result={
            'readable': True, 'merchant': 'FamilyMart Shibuya', 'date': '2026-04-03', 'currency': 'JPY',
            'total': '1568', 'tax_included_in_prices': True,
            'items': [
                _item('Onigiri', '3', '150', '450'),
                _item('Green Tea', '1', '160', '160'),
                _item('Bento Box', '1', '598', '598'),
                _item('Ice Cream', '2', '180', '360'),
            ],
        },
    ),
]

DEMO_BY_KEY = {r.key: r for r in DEMO_RECEIPTS}
DEMO_NOTE = 'Simulierte Erkennung: hinterlegte Demo-Daten für den mitgelieferten Demo-Beleg (keine KI-Analyse).'


def demo_image_path(receipt):
    return Path(current_app.root_path) / 'static' / 'demo' / 'receipts' / receipt.filename


def _fingerprints():
    """Prüfsummen der bereinigten Demo-Bilder (einmal pro App berechnet)."""
    cache = current_app.extensions.setdefault('moneymates_demo_fingerprints', {})
    if not cache:
        from app.receipts.images import normalize_image
        for receipt in DEMO_RECEIPTS:
            path = demo_image_path(receipt)
            if path.exists():
                cache[hashlib.sha256(normalize_image(path.read_bytes())).hexdigest()] = receipt.key
    return cache


def find_demo_receipt(jpeg_bytes):
    key = _fingerprints().get(hashlib.sha256(jpeg_bytes).hexdigest())
    return DEMO_BY_KEY.get(key)


def to_extracted(receipt):
    data = receipt.result
    return ExtractedReceipt(
        readable=True, merchant=data['merchant'], date=data['date'], currency=data['currency'],
        total=data['total'], tax_included_in_prices=data['tax_included_in_prices'],
        items=[ExtractedItem(**item) for item in data['items']],
        notes=DEMO_NOTE, raw=json.dumps({'demo_receipt': receipt.key, **data}, ensure_ascii=False),
        category_hint=receipt.category,
    )


class DemoReceiptExtractor(ReceiptExtractor):
    """Liefert hinterlegte Ergebnisse ausschließlich für die mitgelieferten Demo-Belege."""
    name = 'demo'
    sends_data_externally = False
    display_name = 'Demo-Modus (simulierte Erkennung)'

    def extract(self, image_bytes, media_type='image/jpeg'):
        receipt = find_demo_receipt(image_bytes)
        if receipt is None:
            raise RecognitionUnavailable(
                'Demo-Modus: Automatisch erkannt werden nur die mitgelieferten Demo-Belege. '
                'Dieses Bild wurde nicht analysiert – bitte erfasse die Positionen manuell.'
            )
        return to_extracted(receipt)
