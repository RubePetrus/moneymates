"""
Belegerkennung mit Claude (Anthropic Messages API, Bildeingabe + strukturierte Ausgabe).

Der API-Key wird ausschließlich aus der Umgebung gelesen (ANTHROPIC_API_KEY, z. B.
über die .env-Datei). Die Antwort ist per JSON-Schema (output_config.format)
garantiert strukturiert. Bei einer Ablehnung durch Sicherheitsfilter springt die
API serverseitig auf ein Ausweichmodell um (fallbacks="default").
"""
import base64
import json

from app.receipts.extraction import (RECEIPT_SCHEMA, ExtractedReceipt, ExtractionError, ReceiptExtractor,
                                     receipt_from_dict)

DEFAULT_MODEL = 'claude-opus-5-5'
FALLBACK_BETA = 'server-side-fallback-2026-07-01'

SYSTEM_PROMPT = """Du extrahierst Daten aus Fotos von Kassenbons und Rechnungen für eine App zur Aufteilung gemeinsamer Ausgaben.

Regeln:
- Übernimm nur, was tatsächlich auf dem Beleg steht. Erfinde niemals Positionen, Mengen oder Preise und ergänze keine fehlenden Werte durch Schätzungen.
- Ist ein Wert nicht lesbar oder nicht vorhanden, gib einen leeren String zurück und setze bei der betroffenen Position "uncertain" auf true.
- Setze "uncertain" auch dann auf true, wenn du eine Position nur teilweise oder nicht sicher lesen kannst.
- Beträge als Dezimalzahl mit Punkt und ohne Währungszeichen oder Tausendertrennzeichen angeben, z. B. "1234.50". Rabatte und Gutschriften als negative Beträge, z. B. "-2.00".
- "line_total" ist der Gesamtpreis der Zeile (Menge × Einzelpreis), "unit_price" der Einzelpreis, sofern angegeben.
- "kind": "item" für Artikel/Speisen/Leistungen, "tip" für Trinkgeld, "fee" für Service- oder sonstige Gebühren, "discount" für Rabatte, "tax" nur für Steuern, die ZUSÄTZLICH zu den Artikelpreisen berechnet werden (z. B. US-Sales-Tax).
- In Deutschland/der EU ist die Mehrwertsteuer meist bereits in den Preisen enthalten: Dann KEINE Steuerposition anlegen und "tax_included_in_prices" auf true setzen.
- Zwischensummen, Zahlungsarten, Rückgeld und Pfand-Hinweise ohne Betrag sind keine Positionen. Pfandbeträge sind Positionen ("item").
- "date" im Format JJJJ-MM-TT, "currency" als ISO-4217-Code (z. B. EUR, USD, THB), sonst leer lassen.
- "total" ist der zu zahlende Gesamtbetrag laut Beleg.
- Ist das Bild kein Beleg oder unleserlich, setze "readable" auf false, lasse "items" leer und erkläre den Grund kurz in "notes".
- "notes" kurz und sachlich auf Deutsch (z. B. Hinweise auf unleserliche Stellen); sonst leer."""


class ClaudeReceiptExtractor(ReceiptExtractor):
    name = 'claude'
    sends_data_externally = True
    display_name = 'Claude (Anthropic API)'

    def __init__(self, api_key, model=DEFAULT_MODEL, timeout=90.0, use_fallbacks=True, client=None):
        if client is None:
            import anthropic  # erst bei Bedarf importieren
            client = anthropic.Anthropic(api_key=api_key, timeout=timeout, max_retries=2)
        self.client = client
        self.model = model
        self.use_fallbacks = use_fallbacks

    def _request_kwargs(self, image_bytes, media_type):
        kwargs = {
            'model': self.model,
            'max_tokens': 16000,
            'system': SYSTEM_PROMPT,
            'output_config': {
                'effort': 'medium',
                'format': {'type': 'json_schema', 'schema': RECEIPT_SCHEMA},
            },
            'messages': [{
                'role': 'user',
                'content': [
                    {'type': 'image', 'source': {
                        'type': 'base64', 'media_type': media_type,
                        'data': base64.standard_b64encode(image_bytes).decode('ascii'),
                    }},
                    {'type': 'text', 'text': 'Extrahiere die Daten dieses Belegs gemäß dem Schema.'},
                ],
            }],
        }
        if self.use_fallbacks:
            kwargs['betas'] = [FALLBACK_BETA]
            kwargs['fallbacks'] = 'default'
        return kwargs

    def extract(self, image_bytes, media_type='image/jpeg'):
        import anthropic

        kwargs = self._request_kwargs(image_bytes, media_type)
        api = self.client.beta.messages if self.use_fallbacks else self.client.messages
        try:
            response = api.create(**kwargs)
        except anthropic.AuthenticationError as exc:
            raise ExtractionError('Der API-Key für die Belegerkennung ist ungültig.') from exc
        except anthropic.PermissionDeniedError as exc:
            raise ExtractionError('Der API-Key hat keine Berechtigung für die Belegerkennung.') from exc
        except anthropic.RateLimitError as exc:
            raise ExtractionError('Die Belegerkennung ist gerade ausgelastet. Bitte später erneut versuchen.') from exc
        except anthropic.BadRequestError as exc:
            raise ExtractionError('Die Belegerkennung hat das Bild nicht angenommen.') from exc
        except anthropic.APIStatusError as exc:
            raise ExtractionError(f'Die Belegerkennung ist fehlgeschlagen (HTTP {exc.status_code}).') from exc
        except anthropic.APIConnectionError as exc:
            raise ExtractionError('Die Belegerkennung ist nicht erreichbar.') from exc

        text = next((block.text for block in response.content if block.type == 'text'), '')
        return self.parse_response(response.stop_reason, text)

    @staticmethod
    def parse_response(stop_reason, text):
        if stop_reason == 'refusal':
            raise ExtractionError('Die Belegerkennung hat die Verarbeitung dieses Bildes abgelehnt.')
        if stop_reason == 'max_tokens':
            raise ExtractionError('Die Antwort der Belegerkennung war unvollständig.')

        try:
            data = json.loads(text)
        except ValueError as exc:
            raise ExtractionError('Die Antwort der Belegerkennung war kein gültiges JSON.') from exc
        return receipt_from_dict(data, raw=text)


__all__ = ['ClaudeReceiptExtractor', 'DEFAULT_MODEL', 'ExtractedReceipt']
