"""
Gemeinsame Datenstrukturen und Schnittstelle aller Erkennungsanbieter.

Ein Anbieter erhält ein (bereits bereinigtes) JPEG und liefert ein
``ExtractedReceipt``. Beträge werden als Dezimal-Strings übergeben, so wie sie
auf dem Beleg stehen ("12.50"); nicht erkannte Werte sind leere Strings.
Die Umwandlung in Cent und die Plausibilitätsprüfung erfolgen anbieterunabhängig
in ``app.receipts.parsing``.
"""
from dataclasses import dataclass, field

ITEM_KINDS = ('item', 'tip', 'fee', 'tax', 'discount')


class ExtractionError(Exception):
    """Die Erkennung ist fehlgeschlagen (Netzwerk, API, ungültige Antwort, Ablehnung)."""


class RecognitionUnavailable(ExtractionError):
    """Für dieses Bild steht keine automatische Erkennung zur Verfügung (z. B. Demo-Modus)."""


@dataclass
class ExtractedItem:
    description: str
    quantity: str = ''
    unit_price: str = ''
    line_total: str = ''
    kind: str = 'item'
    uncertain: bool = False


@dataclass
class ExtractedReceipt:
    readable: bool
    merchant: str = ''
    date: str = ''          # ISO-Datum JJJJ-MM-TT oder leer
    currency: str = ''      # ISO-4217-Code oder leer
    total: str = ''
    tax_included_in_prices: bool = True
    items: list[ExtractedItem] = field(default_factory=list)
    notes: str = ''
    raw: str = ''           # Rohantwort für die Nachvollziehbarkeit
    category_hint: str = ''  # Vorschlag für die Ausgabenkategorie (z. B. bei Demo-Belegen)


class ReceiptExtractor:
    """Schnittstelle für Erkennungsanbieter."""
    name = 'base'
    #: Wird das Bild an einen externen Dienst übertragen? (für den Datenschutzhinweis)
    sends_data_externally = False
    display_name = ''

    def extract(self, image_bytes: bytes, media_type: str = 'image/jpeg') -> ExtractedReceipt:  # pragma: no cover
        raise NotImplementedError


# JSON-Schema der strukturierten Ausgabe (von allen LLM-basierten Anbietern genutzt)
RECEIPT_SCHEMA = {
    'type': 'object',
    'properties': {
        'readable': {'type': 'boolean'},
        'merchant': {'type': 'string'},
        'date': {'type': 'string'},
        'currency': {'type': 'string'},
        'total': {'type': 'string'},
        'tax_included_in_prices': {'type': 'boolean'},
        'items': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'description': {'type': 'string'},
                    'quantity': {'type': 'string'},
                    'unit_price': {'type': 'string'},
                    'line_total': {'type': 'string'},
                    'kind': {'type': 'string', 'enum': list(ITEM_KINDS)},
                    'uncertain': {'type': 'boolean'},
                },
                'required': ['description', 'quantity', 'unit_price', 'line_total', 'kind', 'uncertain'],
                'additionalProperties': False,
            },
        },
        'notes': {'type': 'string'},
    },
    'required': ['readable', 'merchant', 'date', 'currency', 'total', 'tax_included_in_prices', 'items', 'notes'],
    'additionalProperties': False,
}


def receipt_from_dict(data, raw=''):
    """Baut ein ExtractedReceipt aus einem (schema-konformen) dict; tolerant gegenüber Typfehlern."""
    if not isinstance(data, dict):
        raise ExtractionError('Die Antwort der Belegerkennung hat ein unerwartetes Format.')

    def text(value):
        return value.strip() if isinstance(value, str) else ''

    items = []
    for entry in data.get('items') or []:
        if not isinstance(entry, dict):
            continue
        kind = entry.get('kind') if entry.get('kind') in ITEM_KINDS else 'item'
        items.append(ExtractedItem(
            description=text(entry.get('description')),
            quantity=text(entry.get('quantity')),
            unit_price=text(entry.get('unit_price')),
            line_total=text(entry.get('line_total')),
            kind=kind,
            uncertain=bool(entry.get('uncertain')),
        ))
    return ExtractedReceipt(
        readable=bool(data.get('readable')),
        merchant=text(data.get('merchant')),
        date=text(data.get('date')),
        currency=text(data.get('currency')).upper(),
        total=text(data.get('total')),
        tax_included_in_prices=data.get('tax_included_in_prices') is not False,
        items=items,
        notes=text(data.get('notes')),
        raw=raw,
    )
