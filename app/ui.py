"""
Hilfsfunktionen für die Oberfläche (Designsystem, Navigation, Sicherheit).

- ``has_endpoint(name)``: Templates blenden Navigationspunkte optionaler Features
  (z. B. Analyse, Belege) nur ein, wenn deren Route registriert ist. So entsteht
  keine Abhängigkeit zu noch nicht zusammengeführten Branches.
- ``money``-Filter: Fallback-Formatierung für Beträge in der kleinsten Einheit.
  Ist die Mehrwährungsunterstützung vorhanden, überschreibt deren gleichnamiger
  Filter diesen Fallback (währungsgerechte Nachkommastellen).
- ``initials``/``avatar_tone``: Avatare aus Benutzernamen.
- Behandlung abgelaufener/fehlender CSRF-Tokens mit verständlicher Meldung.
"""
import zlib
from decimal import Decimal

from flask import Blueprint, current_app, flash, redirect, request, url_for
from flask_wtf.csrf import CSRFError

ui_bp = Blueprint('ui', __name__)

AVATAR_TONES = 8


def format_money_fallback(minor, code='EUR', signed=False):
    """Format wie bisher („12.50 €“). Unbekannte/fehlende Währung gilt als EUR."""
    code = code if isinstance(code, str) and code else 'EUR'
    amount = (Decimal(int(minor or 0)) / 100).quantize(Decimal('0.01'))
    text = f'{amount:.2f} ' + ('€' if code == 'EUR' else code)
    if signed and (minor or 0) > 0:
        text = '+' + text
    return text


@ui_bp.record_once
def _register(state):
    app = state.app
    # Nur setzen, wenn kein (währungsgerechter) money-Filter existiert
    app.jinja_env.filters.setdefault('money', format_money_fallback)


@ui_bp.app_template_global()
def has_endpoint(name):
    return name in current_app.view_functions


@ui_bp.app_template_filter('initials')
def initials(name):
    parts = [p for p in str(name or '').replace('_', ' ').replace('.', ' ').split() if p]
    if not parts:
        return '?'
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


@ui_bp.app_template_filter('avatar_tone')
def avatar_tone(name):
    """Stabile Farbvariante (0–7) pro Name, unabhängig von Sortierung oder Filtern."""
    return zlib.crc32(str(name or '').encode('utf-8')) % AVATAR_TONES


@ui_bp.app_errorhandler(CSRFError)
def csrf_error(error):
    flash('Deine Sitzung ist abgelaufen oder das Formular ist ungültig. Bitte versuche es erneut.', 'warning')
    target = request.referrer if request.referrer and request.referrer.startswith(request.host_url) else None
    return redirect(target or url_for('auth.index'))
