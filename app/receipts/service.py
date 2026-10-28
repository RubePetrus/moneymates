"""
Ablauf der Belegerkennung: Upload -> Erkennung -> Prüfung/Korrektur -> Übernahme als Ausgabe.

Aus einem bestätigten Beleg entsteht eine reguläre Ausgabe (split_type='custom') mit
ExpenseParticipant-Anteilen. Sie wird dadurch von der bestehenden Salden- und
Ausgleichsberechnung sowie der Ausgabenanalyse ohne Sonderbehandlung berücksichtigt.

Beträge eines Belegs (ReceiptItem.total_cents usw.) liegen in der kleinsten Einheit
der Belegwährung vor. Weicht diese von der Gruppenwährung ab, wird bei der Übernahme
mit dem Kurs zum Belegdatum umgerechnet (Mehrwährung) und der Kurs eingefroren.
"""
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

from app import db
from app.analytics.categories import DEFAULT_CATEGORY, is_valid_category
from app.currency.codes import exponent_of, get_currency
from app.currency.money import allocate, format_money, parse_rate
from app.currency.service import RateUnavailable, apply_conversion, convert_for_group
from app.models import Expense, ExpenseParticipant, Receipt, ReceiptItem, ReceiptItemAssignment
from app.receipts.allocation import AllocationError, Line, compute_shares
from app.receipts.extraction import ITEM_KINDS, ExtractionError, RecognitionUnavailable
from app.receipts.images import delete_image_file, image_path, normalize_image, read_upload, store_image
from app.receipts.parsing import (parse_cents, parse_currency, parse_extracted_items, parse_iso_date,
                                  sum_known)
from app.receipts.providers import get_extractor

MAX_ROWS = 200
_ROW_KEY = re.compile(r'^item-(\d{1,4})-description$')


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def group_currency(group):
    return group.currency or 'EUR'


def receipt_currency(receipt):
    """Belegwährung (falls erkannt und unterstützt), sonst Gruppenwährung."""
    if receipt.currency and get_currency(receipt.currency):
        return receipt.currency
    return group_currency(receipt.group)


# ---------------------------------------------------------------- Upload und Erkennung

def create_receipt(group, user, file_storage):
    """Prüft und speichert das Bild, legt den Beleg an und startet die Erkennung."""
    return _create_from_bytes(group, user, read_upload(file_storage))


def create_demo_receipt(group, user, demo):
    """Verarbeitet einen mitgelieferten Demo-Beleg wie einen Upload."""
    from app.receipts.demo import demo_image_path
    return _create_from_bytes(group, user, demo_image_path(demo).read_bytes())


def _create_from_bytes(group, user, data):
    jpeg = normalize_image(data)
    receipt = Receipt(group_id=group.id, group=group, uploaded_by=user.id, created_at=_now(),
                      status=Receipt.STATUS_PENDING, image_filename=store_image(jpeg), payer_id=user.id)
    db.session.add(receipt)
    run_extraction(receipt, jpeg)
    db.session.commit()
    return receipt


def run_extraction(receipt, jpeg_bytes=None):
    """Führt die Erkennung (erneut) aus und ersetzt die bisherigen Positionen."""
    extractor = get_extractor()
    if extractor is None:
        receipt.provider = None
        receipt.extraction_status = 'skipped'
        receipt.extraction_message = ('Die automatische Erkennung ist deaktiviert. '
                                      'Bitte erfasse die Positionen manuell.')
        return receipt

    if jpeg_bytes is None:
        jpeg_bytes = image_path(receipt.image_filename).read_bytes()

    receipt.provider = extractor.name
    try:
        extracted = extractor.extract(jpeg_bytes, 'image/jpeg')
    except RecognitionUnavailable as exc:
        receipt.extraction_status = 'skipped'
        receipt.extraction_message = str(exc)
        return receipt
    except ExtractionError as exc:
        receipt.extraction_status = 'failed'
        receipt.extraction_message = f'{exc} Du kannst die Positionen manuell erfassen oder es erneut versuchen.'
        return receipt

    receipt.raw_result = extracted.raw or None
    receipt.items.clear()
    if not extracted.readable:
        receipt.extraction_status = 'unreadable'
        receipt.extraction_message = ('Der Beleg konnte nicht gelesen werden'
                                      + (f': {extracted.notes}' if extracted.notes else '.')
                                      + ' Bitte erfasse die Positionen manuell oder lade ein schärferes Foto hoch.')
        return receipt

    message = extracted.notes[:500] or None
    detected = parse_currency(extracted.currency)
    if detected and get_currency(detected) is None:
        message = ((message + ' ') if message else '') + (
            f'Die erkannte Währung {detected} wird nicht unterstützt – bitte prüfe die Währung.')
        detected = None
    receipt.currency = detected
    exponent = exponent_of(receipt_currency(receipt))

    items = parse_extracted_items(extracted.items, exponent=exponent)
    receipt.extraction_status = 'ok'
    receipt.extraction_message = message
    receipt.merchant = extracted.merchant[:200] or None
    receipt.title = receipt.title or receipt.merchant
    receipt.receipt_date = parse_iso_date(extracted.date)
    receipt.detected_total_cents = parse_cents(extracted.total, allow_negative=False, exponent=exponent)
    receipt.stated_total_cents = receipt.detected_total_cents
    receipt.tax_included = extracted.tax_included_in_prices
    if extracted.category_hint and is_valid_category(extracted.category_hint) and not receipt.category:
        receipt.category = extracted.category_hint
    for position, item in enumerate(items[:MAX_ROWS]):
        receipt.items.append(ReceiptItem(
            position=position, description=item.description, quantity=item.quantity or None,
            unit_price_cents=item.unit_price_cents, total_cents=item.total_cents,
            kind=item.kind, uncertain=item.uncertain,
        ))
    return receipt


def review_warnings(receipt):
    """Hinweise für die Prüfseite (Summenabweichung, unsichere Werte, Währung)."""
    warnings = []
    currency = receipt_currency(receipt)
    if any(i.uncertain for i in receipt.items):
        warnings.append('Einige Positionen wurden nicht sicher erkannt (markiert). Bitte prüfe sie.')
    if any(i.total_cents is None for i in receipt.items):
        warnings.append('Bei mindestens einer Position fehlt der Betrag.')
    if receipt.stated_total_cents is not None and receipt.items:
        difference = sum_known(receipt.items) - receipt.stated_total_cents
        if difference:
            warnings.append(f'Die Summe der Positionen weicht um {format_money(difference, currency, signed=True)} '
                            f'vom Gesamtbetrag laut Beleg ab.')
    if receipt.stated_total_cents is None and receipt.extraction_status == 'ok':
        warnings.append('Der Gesamtbetrag wurde nicht erkannt.')
    return warnings


# ---------------------------------------------------------------- Prüfung und Übernahme

@dataclass
class ReviewForm:
    title: str
    expense_date: date | None
    payer_id: int | None
    currency: str
    stated_total_cents: int | None
    accept_difference: bool
    delete_image: bool
    category: str = DEFAULT_CATEGORY
    manual_rate: object = None  # Decimal oder None
    rows: list = field(default_factory=list)  # (description, quantity, total|None, kind, user_ids, uncertain)
    errors: list = field(default_factory=list)


def parse_review_form(form, member_ids, default_currency):
    """Liest das Prüfformular. Ungültige Werte werden gemerkt, nicht verworfen."""
    errors = []

    payer_id = None
    try:
        payer_id = int(form.get('paid_by', ''))
    except ValueError:
        pass
    if payer_id not in member_ids:
        errors.append('Bitte wähle aus, wer bezahlt hat.')
        payer_id = None

    currency = (form.get('currency') or default_currency).strip().upper()
    if get_currency(currency) is None:
        errors.append('Bitte wähle eine unterstützte Währung aus.')
        currency = default_currency
    exponent = exponent_of(currency)

    stated_raw = form.get('receipt_total', '').strip()
    stated_total = parse_cents(stated_raw, allow_negative=False, exponent=exponent) if stated_raw else None
    if stated_raw and stated_total is None:
        errors.append('Der Gesamtbetrag laut Beleg ist ungültig.')

    category = form.get('category', '').strip() or DEFAULT_CATEGORY
    if not is_valid_category(category):
        errors.append('Bitte wähle eine gültige Kategorie aus.')
        category = DEFAULT_CATEGORY

    manual_rate = None
    manual_raw = form.get('manual_rate', '').strip()
    if manual_raw and currency != default_currency:
        manual_rate = parse_rate(manual_raw)
        if manual_rate is None:
            errors.append('Bitte gib einen gültigen positiven Wechselkurs ein.')

    indices = sorted({int(m.group(1)) for key in form.keys() if (m := _ROW_KEY.match(key))})[:MAX_ROWS]
    rows = []
    for index in indices:
        prefix = f'item-{index}-'
        description = form.get(prefix + 'description', '').strip()[:200]
        total_raw = form.get(prefix + 'total', '').strip()
        if not description and not total_raw:
            continue  # leere Zeile
        kind = form.get(prefix + 'kind', 'item')
        if kind not in ITEM_KINDS:
            kind = 'item'
        total = parse_cents(total_raw, exponent=exponent)
        if kind == 'discount' and total is not None and total > 0:
            total = -total
        user_ids = []
        for raw in form.getlist(prefix + 'users'):
            try:
                uid = int(raw)
            except ValueError:
                continue
            if uid in member_ids and uid not in user_ids:
                user_ids.append(uid)
        uncertain = form.get(prefix + 'uncertain') == '1' and form.get(prefix + 'checked') != '1'
        rows.append((description or 'Position', form.get(prefix + 'quantity', '').strip()[:20],
                     total, kind, tuple(user_ids), uncertain))

    return ReviewForm(
        title=form.get('title', '').strip()[:200],
        expense_date=parse_iso_date(form.get('date')),
        payer_id=payer_id,
        currency=currency,
        stated_total_cents=stated_total,
        accept_difference=form.get('accept_difference') == '1',
        delete_image=form.get('delete_image') == '1',
        category=category,
        manual_rate=manual_rate,
        rows=rows,
        errors=errors,
    )


def save_draft(receipt, review):
    """Übernimmt die Formularwerte in den Beleg (inkl. Zuordnungen), ohne Ausgabe zu erzeugen."""
    receipt.title = review.title or receipt.title
    receipt.receipt_date = review.expense_date or receipt.receipt_date
    receipt.payer_id = review.payer_id or receipt.payer_id
    receipt.currency = review.currency
    receipt.category = review.category
    receipt.stated_total_cents = review.stated_total_cents
    receipt.items.clear()
    db.session.flush()
    for position, (description, quantity, total, kind, user_ids, uncertain) in enumerate(review.rows):
        item = ReceiptItem(position=position, description=description, quantity=quantity or None,
                           total_cents=total, kind=kind, uncertain=uncertain or total is None)
        item.assignments = [ReceiptItemAssignment(user_id=uid) for uid in user_ids]
        receipt.items.append(item)


def confirm(receipt, review, user):
    """
    Prüft den Beleg streng und legt die Ausgabe an.
    Gibt (expense, errors) zurück; bei Fehlern ist expense None.
    """
    errors = list(review.errors)
    group = receipt.group
    currency = review.currency
    target = group_currency(group)
    if receipt.status != Receipt.STATUS_PENDING:
        return None, ['Dieser Beleg wurde bereits übernommen.']
    if not review.title:
        errors.append('Bitte gib einen Titel für die Ausgabe an.')
    if review.expense_date is None:
        errors.append('Bitte gib ein gültiges Datum an.')
    if not review.rows:
        errors.append('Der Beleg enthält keine Positionen.')
    for description, _, total, _, _, _ in review.rows:
        if total is None:
            errors.append(f'Die Position „{description}“ hat keinen gültigen Betrag.')
        elif total == 0:
            errors.append(f'Die Position „{description}“ hat den Betrag 0.')

    total = shares = None
    if not errors:
        try:
            total, shares = compute_shares([Line(d, t, k, u) for d, _, t, k, u, _ in review.rows])
        except AllocationError as exc:
            errors.append(str(exc))

    if total is not None and review.stated_total_cents is not None and total != review.stated_total_cents:
        if not review.accept_difference:
            errors.append(f'Die Summe der Positionen ({format_money(total, currency)}) weicht vom Gesamtbetrag '
                          f'laut Beleg ({format_money(review.stated_total_cents, currency)}) ab. Korrigiere die '
                          f'Positionen oder bestätige die Abweichung ausdrücklich.')
    if errors:
        return None, errors

    # Umrechnung in die Gruppenwährung (Kurs zum Belegdatum bzw. manueller Kurs, eingefroren)
    try:
        conversion = convert_for_group(group, currency, total, review.expense_date, review.manual_rate)
    except RateUnavailable as exc:
        return None, [f'Der Wechselkurs {currency}/{target} konnte nicht ermittelt werden ({exc}) '
                      f'Bitte gib den Kurs manuell ein.']
    amount = conversion.amount_minor
    if amount <= 0:
        return None, [f'Der umgerechnete Betrag ist kleiner als die kleinste Einheit von {target}.']
    group_shares = allocate(amount, shares)  # ohne Umrechnung identisch zu shares
    if any(value <= 0 for value in group_shares.values()):
        return None, [f'Mindestens ein Anteil ist nach der Umrechnung kleiner als die kleinste Einheit von {target}.']

    expense = Expense(title=review.title, amount_cents=amount, date=review.expense_date, group_id=group.id,
                      paid_by=review.payer_id, split_type='custom', category=review.category)
    apply_conversion(expense, conversion)
    db.session.add(expense)
    db.session.flush()
    for uid, share in group_shares.items():
        db.session.add(ExpenseParticipant(expense_id=expense.id, user_id=uid, share_cents=share))

    receipt.status = Receipt.STATUS_CONFIRMED
    receipt.expense_id = expense.id
    receipt.confirmed_at = _now()
    if review.delete_image:
        delete_image(receipt, user)
    return expense, []


def delete_image(receipt, user):
    """Löscht das Originalbild dauerhaft und protokolliert, wer es wann gelöscht hat."""
    if receipt.image_filename:
        delete_image_file(receipt.image_filename)
        receipt.image_filename = None
        receipt.image_deleted_at = _now()
        receipt.image_deleted_by = user.id


def discard(receipt):
    """Verwirft einen noch nicht übernommenen Beleg vollständig (inkl. Bild)."""
    if receipt.image_filename:
        delete_image_file(receipt.image_filename)
    db.session.delete(receipt)


def can_manage(receipt, user):
    """Bild löschen und Beleg verwerfen dürfen die hochladende Person und wer die Gruppe erstellt hat."""
    return user.id in (receipt.uploaded_by, receipt.group.created_by)
