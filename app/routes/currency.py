from datetime import date

from flask import Blueprint, jsonify, redirect, url_for, request, flash
from flask_login import login_required, current_user

from app import db
from app.currency.codes import CURRENCIES, currency_choices, get_currency
from app.currency.money import convert_minor, format_money, format_rate, from_minor
from app.currency.service import SOURCE_LABELS, RateUnavailable, get_exchange_rate
from app.helpers import get_member_group_or_403

currency_bp = Blueprint('currency', __name__)


@currency_bp.app_template_filter('money')
def money_filter(minor, code='EUR', signed=False):
    # Fehlende/ungültige Währung (z. B. Undefined im Template) wird als EUR behandelt
    if not isinstance(code, str) or get_currency(code) is None:
        code = 'EUR'
    return format_money(minor or 0, code, signed=signed)


@currency_bp.app_template_filter('amount_input')
def amount_input_filter(minor, code='EUR'):
    """Betrag als Eingabewert ohne Währungssymbol, mit den Nachkommastellen der Währung („12.50“, „1500“)."""
    if minor is None:
        return ''
    if not isinstance(code, str) or get_currency(code) is None:
        code = 'EUR'
    return str(from_minor(minor, code))


@currency_bp.app_template_filter('fx_rate')
def fx_rate_filter(rate):
    return format_rate(rate)


@currency_bp.app_context_processor
def currency_context():
    return {
        'currency_choices': currency_choices(),
        'currency_exponents': {code: c.exponent for code, c in CURRENCIES.items()},
        'rate_source_labels': SOURCE_LABELS,
    }


@currency_bp.route('/groups/<int:group_id>/exchange-rate')
@login_required
def exchange_rate(group_id):
    """Kursvorschau für das Ausgabenformular (JSON)."""
    group = get_member_group_or_403(group_id)
    code = request.args.get('currency', '').strip().upper()
    if get_currency(code) is None:
        return jsonify(error='Nicht unterstützte Währung.'), 400
    try:
        on_date = date.fromisoformat(request.args.get('date', ''))
    except ValueError:
        on_date = date.today()

    try:
        rate_quote, _ = get_exchange_rate(code, group.currency, on_date)
    except RateUnavailable as exc:
        db.session.rollback()
        return jsonify(error=str(exc)), 503
    db.session.commit()  # Zwischenspeicher sichern

    payload = {
        'base': code,
        'quote': group.currency,
        'rate': str(rate_quote.rate),
        'rate_display': format_rate(rate_quote.rate),
        'rate_date': rate_quote.rate_date.isoformat(),
        'source': rate_quote.source,
        'source_label': SOURCE_LABELS.get(rate_quote.source, rate_quote.source),
    }
    amount_minor = request.args.get('amount_minor', type=int)
    if amount_minor is not None and amount_minor >= 0:
        converted = convert_minor(amount_minor, code, group.currency, rate_quote.rate)
        payload['converted_display'] = format_money(converted, group.currency)
        payload['converted'] = str(from_minor(converted, group.currency))
    return jsonify(payload)


@currency_bp.route('/groups/<int:group_id>/currency', methods=['POST'])
@login_required
def change_group_currency(group_id):
    group = get_member_group_or_403(group_id)
    code = request.form.get('currency', '').strip().upper()

    if group.created_by != current_user.id:
        flash('Nur die Person, die die Gruppe erstellt hat, kann die Abrechnungswährung ändern.', 'danger')
    elif group.expenses:
        flash('Die Abrechnungswährung kann nur geändert werden, solange es keine Ausgaben '
              'oder Begleichungen gibt.', 'danger')
    elif get_currency(code) is None:
        flash('Bitte eine gültige Währung auswählen.', 'danger')
    else:
        group.currency = code
        db.session.commit()
        flash(f'Abrechnungswährung auf {code} geändert.', 'success')
    return redirect(url_for('groups.detail', group_id=group.id))


@currency_bp.errorhandler(403)
def forbidden(e):
    flash('Du hast keinen Zugriff auf diese Gruppe.', 'danger')
    return redirect(url_for('groups.dashboard'))
