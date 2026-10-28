"""
Auswahl des Erkennungsanbieters.

RECEIPT_PROVIDER:
  auto   (Standard) – Claude, sobald ANTHROPIC_API_KEY gesetzt ist, sonst Demo-Modus
  claude – Claude (ANTHROPIC_API_KEY erforderlich, sonst Demo-Modus)
  demo   – simulierte Erkennung nur für die mitgelieferten Demo-Belege, ohne externe Verbindung
           („mock“ wird als Alias akzeptiert)
  none   – keine automatische Erkennung (Positionen werden manuell erfasst)

Neue Anbieter implementieren ``ReceiptExtractor`` und werden hier registriert.
"""
import os

from flask import current_app

_EXTENSION_KEY = 'moneymates_receipt_extractor'


def _setting(name, default=''):
    value = current_app.config.get(name)
    if value is None:
        value = os.environ.get(name, default)
    return str(value).strip()


def _demo():
    from app.receipts.demo import DemoReceiptExtractor
    return DemoReceiptExtractor()


def get_extractor():
    """Gibt den konfigurierten Anbieter zurück oder None, wenn keine Erkennung aktiv ist."""
    if _EXTENSION_KEY in current_app.extensions:
        return current_app.extensions[_EXTENSION_KEY]

    choice = _setting('RECEIPT_PROVIDER', 'auto').lower() or 'auto'
    api_key = _setting('ANTHROPIC_API_KEY')

    if choice in ('demo', 'mock'):
        return _demo()
    if choice == 'none':
        return None
    if choice not in ('auto', 'claude'):
        raise RuntimeError(f'Unbekannter Belegerkennungs-Anbieter RECEIPT_PROVIDER={choice!r}.')
    if not api_key:
        if choice == 'claude':
            current_app.logger.warning('RECEIPT_PROVIDER=claude, aber ANTHROPIC_API_KEY ist nicht gesetzt – '
                                       'es wird der Demo-Modus verwendet.')
        return _demo()

    from app.receipts.providers.claude import DEFAULT_MODEL, ClaudeReceiptExtractor
    return ClaudeReceiptExtractor(
        api_key=api_key,
        model=_setting('RECEIPT_AI_MODEL', DEFAULT_MODEL) or DEFAULT_MODEL,
        timeout=float(_setting('RECEIPT_AI_TIMEOUT_SECONDS', '90') or 90),
        use_fallbacks=_setting('RECEIPT_AI_FALLBACKS', 'on').lower() not in ('off', '0', 'false', 'no'),
    )


def set_extractor(app, extractor):
    """Ersetzt den Anbieter (z. B. in Tests). None deaktiviert die Erkennung."""
    app.extensions[_EXTENSION_KEY] = extractor
