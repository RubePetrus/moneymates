from datetime import date
from io import BytesIO

from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required
from werkzeug.exceptions import RequestEntityTooLarge

from app import db
from app.helpers import get_member_group_or_403
from app.models import Receipt
from app.currency.money import format_money
from app.receipts import service
from app.receipts.demo import DEMO_BY_KEY, DEMO_RECEIPTS
from app.receipts.extraction import ITEM_KINDS
from app.receipts.images import (ACCEPT_ATTRIBUTE, InvalidImage, allowed_formats_label, read_image,
                                 max_upload_bytes)
from app.receipts.parsing import sum_known
from app.receipts.providers import get_extractor

receipts_bp = Blueprint('receipts', __name__)

KIND_LABELS = {
    'item': 'Artikel',
    'tip': 'Trinkgeld',
    'fee': 'Gebühr',
    'tax': 'Steuer (zusätzlich)',
    'discount': 'Rabatt',
}
assert set(KIND_LABELS) == set(ITEM_KINDS)

# Obergrenze für Request-Größen (Uploads); die Bildprüfung begrenzt zusätzlich pro Datei
MAX_REQUEST_BYTES = 20 * 1024 * 1024


@receipts_bp.record_once
def _configure(state):
    if state.app.config.get('MAX_CONTENT_LENGTH') is None:
        state.app.config['MAX_CONTENT_LENGTH'] = MAX_REQUEST_BYTES


def _get_receipt(group, receipt_id):
    receipt = Receipt.query.filter_by(id=receipt_id, group_id=group.id).first()
    if receipt is None:
        abort(404)
    return receipt


def _extractor_info():
    try:
        extractor = get_extractor()
    except RuntimeError:
        extractor = None
    return extractor


@receipts_bp.route('/groups/<int:group_id>/receipts', methods=['GET', 'POST'])
@login_required
def index(group_id):
    group = get_member_group_or_403(group_id)

    if request.method == 'POST':
        try:
            upload = request.files.get('receipt')
        except RequestEntityTooLarge:
            upload = None
            flash(f'Die Datei ist zu groß (maximal {max_upload_bytes() // (1024 * 1024)} MB).', 'danger')
            return redirect(url_for('receipts.index', group_id=group.id))
        if upload is None or not upload.filename:
            flash('Bitte wähle ein Foto des Belegs aus.', 'danger')
            return redirect(url_for('receipts.index', group_id=group.id))
        try:
            receipt = service.create_receipt(group, current_user, upload)
        except InvalidImage as exc:
            db.session.rollback()
            flash(str(exc), 'danger')
            return redirect(url_for('receipts.index', group_id=group.id))
        return redirect(url_for('receipts.review', group_id=group.id, receipt_id=receipt.id))

    receipts = Receipt.query.filter_by(group_id=group.id).order_by(Receipt.created_at.desc()).all()
    return render_template('receipts/index.html', group=group, receipts=receipts, extractor=_extractor_info(),
                           accept=ACCEPT_ATTRIBUTE, formats=allowed_formats_label(),
                           max_mb=max_upload_bytes() // (1024 * 1024), demo_receipts=DEMO_RECEIPTS)


@receipts_bp.route('/groups/<int:group_id>/receipts/demo/<key>', methods=['POST'])
@login_required
def process_demo(group_id, key):
    """Verarbeitet einen mitgelieferten Demo-Beleg (ohne Datei-Upload)."""
    group = get_member_group_or_403(group_id)
    demo = DEMO_BY_KEY.get(key)
    if demo is None:
        abort(404)
    receipt = service.create_demo_receipt(group, current_user, demo)
    return redirect(url_for('receipts.review', group_id=group.id, receipt_id=receipt.id))


@receipts_bp.route('/groups/<int:group_id>/receipts/<int:receipt_id>')
@login_required
def review(group_id, receipt_id):
    group = get_member_group_or_403(group_id)
    receipt = _get_receipt(group, receipt_id)
    members = sorted((m.user for m in group.members), key=lambda u: u.username.lower())
    return render_template(
        'receipts/review.html', group=group, receipt=receipt, members=members,
        kind_labels=KIND_LABELS, warnings=service.review_warnings(receipt),
        items_sum=sum_known(receipt.items), group_currency=service.group_currency(group),
        receipt_currency=service.receipt_currency(receipt),
        can_manage=service.can_manage(receipt, current_user), today=date.today(),
    )


@receipts_bp.route('/groups/<int:group_id>/receipts/<int:receipt_id>/submit', methods=['POST'])
@login_required
def submit(group_id, receipt_id):
    group = get_member_group_or_403(group_id)
    receipt = _get_receipt(group, receipt_id)
    if receipt.status != Receipt.STATUS_PENDING:
        flash('Dieser Beleg wurde bereits übernommen.', 'info')
        return redirect(url_for('receipts.review', group_id=group.id, receipt_id=receipt.id))

    member_ids = {m.user_id for m in group.members}
    review_form = service.parse_review_form(request.form, member_ids, service.group_currency(group))
    service.save_draft(receipt, review_form)

    if request.form.get('action') != 'confirm':
        db.session.commit()
        flash('Entwurf gespeichert.', 'success')
        return redirect(url_for('receipts.review', group_id=group.id, receipt_id=receipt.id))

    expense, errors = service.confirm(receipt, review_form, current_user)
    db.session.commit()  # Entwurf bleibt auch bei Fehlern erhalten
    if errors:
        for message in errors:
            flash(message, 'danger')
        return redirect(url_for('receipts.review', group_id=group.id, receipt_id=receipt.id))

    message = f'Ausgabe „{expense.title}“ ({format_money(expense.amount_cents, group.currency)}) wurde aus dem Beleg erstellt.'
    if expense.is_converted:
        message += (f' Umgerechnet aus {format_money(expense.original_amount_minor, expense.original_currency)}'
                    f' zum Kurs vom {expense.rate_date.strftime("%d.%m.%Y")}.')
    flash(message, 'success')
    return redirect(url_for('groups.detail', group_id=group.id))


@receipts_bp.route('/groups/<int:group_id>/receipts/<int:receipt_id>/retry', methods=['POST'])
@login_required
def retry(group_id, receipt_id):
    group = get_member_group_or_403(group_id)
    receipt = _get_receipt(group, receipt_id)
    if receipt.status != Receipt.STATUS_PENDING or not receipt.image_filename:
        flash('Die Erkennung kann für diesen Beleg nicht erneut ausgeführt werden.', 'warning')
    else:
        service.run_extraction(receipt)
        db.session.commit()
        flash('Die Erkennung wurde erneut ausgeführt.', 'info')
    return redirect(url_for('receipts.review', group_id=group.id, receipt_id=receipt.id))


@receipts_bp.route('/groups/<int:group_id>/receipts/<int:receipt_id>/image')
@login_required
def image(group_id, receipt_id):
    group = get_member_group_or_403(group_id)
    receipt = _get_receipt(group, receipt_id)
    if not receipt.image_filename:
        abort(404)
    try:
        data = read_image(receipt.image_filename)
    except FileNotFoundError:
        abort(404)
    response = send_file(BytesIO(data), mimetype='image/jpeg', max_age=0, conditional=False)
    response.headers['Cache-Control'] = 'private, no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Content-Disposition'] = 'inline'
    return response


@receipts_bp.route('/groups/<int:group_id>/receipts/<int:receipt_id>/image/delete', methods=['POST'])
@login_required
def delete_image(group_id, receipt_id):
    group = get_member_group_or_403(group_id)
    receipt = _get_receipt(group, receipt_id)
    if not service.can_manage(receipt, current_user):
        flash('Nur die Person, die den Beleg hochgeladen hat, oder wer die Gruppe erstellt hat, '
              'kann das Bild löschen.', 'danger')
    elif receipt.image_filename:
        service.delete_image(receipt, current_user)
        db.session.commit()
        flash('Das Originalbild wurde dauerhaft gelöscht.', 'success')
    if request.form.get('next') == 'list':
        return redirect(url_for('receipts.index', group_id=group.id))
    return redirect(url_for('receipts.review', group_id=group.id, receipt_id=receipt.id))


@receipts_bp.route('/groups/<int:group_id>/receipts/<int:receipt_id>/discard', methods=['POST'])
@login_required
def discard(group_id, receipt_id):
    group = get_member_group_or_403(group_id)
    receipt = _get_receipt(group, receipt_id)
    if receipt.status != Receipt.STATUS_PENDING:
        flash('Ein bereits übernommener Beleg kann nicht verworfen werden. Du kannst aber das Bild löschen.', 'warning')
        return redirect(url_for('receipts.review', group_id=group.id, receipt_id=receipt.id))
    if not service.can_manage(receipt, current_user):
        flash('Nur die Person, die den Beleg hochgeladen hat, oder wer die Gruppe erstellt hat, '
              'kann ihn verwerfen.', 'danger')
        return redirect(url_for('receipts.review', group_id=group.id, receipt_id=receipt.id))
    service.discard(receipt)
    db.session.commit()
    flash('Der Beleg wurde verworfen und das Bild gelöscht.', 'success')
    return redirect(url_for('receipts.index', group_id=group.id))


@receipts_bp.app_errorhandler(RequestEntityTooLarge)
def too_large(e):
    flash('Die hochgeladene Datei ist zu groß.', 'danger')
    return redirect(request.referrer if request.referrer and request.referrer.startswith(request.host_url)
                    else url_for('groups.dashboard'))


@receipts_bp.errorhandler(403)
def forbidden(e):
    flash('Du hast keinen Zugriff auf diese Gruppe.', 'danger')
    return redirect(url_for('groups.dashboard'))
