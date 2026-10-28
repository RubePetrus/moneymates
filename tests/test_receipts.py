"""Tests für die KI-gestützte Belegerkennung (feature/ai-receipt-scanning).

Alle Tests laufen ohne echten API-Aufruf: Die Claude-Anbindung wird mit einem
nachgebildeten SDK-Client geprüft, der Ablauf mit austauschbaren Test-Anbietern.
"""
import io
import json
from types import SimpleNamespace

import httpx2
import anthropic
import pytest
from PIL import Image

from app import create_app, db
from app.models import Expense, Group, Receipt, ReceiptItem
from app.receipts.allocation import AllocationError, Line, compute_shares
from app.receipts.extraction import RECEIPT_SCHEMA, ExtractedItem, ExtractedReceipt, ExtractionError
from app.receipts.parsing import parse_cents, parse_extracted_items
from app.receipts.providers import get_extractor, set_extractor
from app.receipts.providers.claude import ClaudeReceiptExtractor, FALLBACK_BETA
from app.receipts.demo import DemoReceiptExtractor
from app.upgrades import run_upgrades
from conftest import login, logout, balances_by_name
from legacy_db import create_legacy_db


# ---------------------------------------------------------------- Hilfsmittel

def make_image(fmt='JPEG', size=(400, 600), color=(240, 240, 235), exif_gps=False):
    image = Image.new('RGB', size, color)
    buffer = io.BytesIO()
    kwargs = {}
    if exif_gps:
        exif = Image.Exif()
        exif[0x010F] = 'TestCam'  # Make
        exif[0x8825] = {1: 'N', 2: (52.0, 31.0, 0.0)}  # GPSInfo
        kwargs['exif'] = exif
    image.save(buffer, format=fmt, **kwargs)
    return buffer.getvalue()


class FakeExtractor:
    name = 'fake'
    sends_data_externally = False
    display_name = 'Test'

    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.calls = 0

    def extract(self, image_bytes, media_type='image/jpeg'):
        self.calls += 1
        assert media_type == 'image/jpeg' and image_bytes[:2] == b'\xff\xd8'
        if self.error:
            raise self.error
        return self.result


def restaurant_receipt(currency='EUR', total='35.00'):
    return ExtractedReceipt(
        readable=True, merchant='Trattoria Roma', date='2026-05-08', currency=currency, total=total,
        items=[
            ExtractedItem('Pizza', '1', '12.00', '12.00', 'item'),
            ExtractedItem('Pasta', '1', '15.00', '15.00', 'item'),
            ExtractedItem('Getränke', '2', '4.00', '8.00', 'item', uncertain=True),
        ],
        notes='', raw='{"demo": true}',
    )


@pytest.fixture
def upload_dir(app, tmp_path):
    directory = tmp_path / 'uploads'
    app.config['RECEIPT_UPLOAD_DIR'] = str(directory)
    return directory


@pytest.fixture
def setup(app, upload_dir, make_user, make_group):
    alice = make_user('Alice')
    bob = make_user('Bob')
    carol = make_user('Carol')
    group_id = make_group('Essen', alice, [bob, carol])
    extractor = FakeExtractor(restaurant_receipt())
    set_extractor(app, extractor)
    return SimpleNamespace(alice=alice, bob=bob, carol=carol, group_id=group_id, extractor=extractor)


def upload(client, group_id, data=None, filename='beleg.jpg'):
    data = make_image() if data is None else data
    return client.post(f'/groups/{group_id}/receipts', data={'receipt': (io.BytesIO(data), filename)},
                       content_type='multipart/form-data')


def only_receipt(app):
    with app.app_context():
        receipt = Receipt.query.one()
        db.session.expunge_all()
        return receipt


def review_payload(s, rows, **extra):
    """rows: [(description, total, kind, [user_ids])]"""
    data = {'title': 'Trattoria Roma', 'date': '2026-05-08', 'paid_by': str(s.alice), 'currency': 'EUR',
            'receipt_total': '35.00', 'action': 'confirm'}
    for index, (description, total, kind, users) in enumerate(rows):
        data[f'item-{index}-description'] = description
        data[f'item-{index}-total'] = total
        data[f'item-{index}-kind'] = kind
        data[f'item-{index}-users'] = [str(u) for u in users]
    data.update(extra)
    return data


# ---------------------------------------------------------------- Kostenaufteilung

def test_allocation_restaurant_example():
    a, b = 1, 2
    total, shares = compute_shares([
        Line('Pizza', 1200, 'item', (a,)),
        Line('Pasta', 1500, 'item', (b,)),
        Line('Getränke', 800, 'item', (a, b)),
    ])
    assert total == 3500
    assert shares == {a: 1600, b: 1900}


def test_allocation_tip_and_discount():
    a, b = 1, 2
    total, shares = compute_shares([
        Line('Pizza', 1200, 'item', (a,)),
        Line('Pasta', 1500, 'item', (b,)),
        Line('Getränke', 800, 'item', (a, b)),
        Line('Trinkgeld', 350, 'tip', ()),        # anteilig 16:19
        Line('Servicegebühr', 101, 'fee', (a, b)),  # gleichmäßig, Rest-Cent an kleinste ID
        Line('Gutschein', -500, 'discount', ()),
    ])
    assert total == 3500 + 350 + 101 - 500
    assert sum(shares.values()) == total
    # Trinkgeld 160/190, Gebühr 51/50, Rabatt -229/-271 (anteilig 16:19)
    assert shares == {a: 1600 + 160 + 51 - 229, b: 1900 + 190 + 50 - 271}


def test_allocation_rounding_three_ways():
    total, shares = compute_shares([Line('Wein', 1000, 'item', (3, 1, 2))])
    assert shares == {1: 334, 2: 333, 3: 333} and total == 1000


@pytest.mark.parametrize('lines, message', [
    ([], 'mindestens einen Artikel'),
    ([Line('Tip', 100, 'tip', ())], 'mindestens einen Artikel'),
    ([Line('Pizza', 1200, 'item', ())], 'niemandem zugeordnet'),
    ([Line('Pizza', 1000, 'item', (1,)), Line('Rabatt', -1500, 'discount', (1,))], 'größer als 0'),
    ([Line('A', 1000, 'item', (1,)), Line('B', 100, 'item', (2,)), Line('R', -500, 'discount', (2,))], 'negativer Anteil'),
])
def test_allocation_errors(lines, message):
    with pytest.raises(AllocationError, match=message):
        compute_shares(lines)


# ---------------------------------------------------------------- Parsing

def test_parse_cents_variants():
    assert parse_cents('12.50') == 1250
    assert parse_cents('12,5') == 1250
    assert parse_cents('−2.00') == -200
    assert parse_cents('1.234,50') is None
    assert parse_cents('abc') is None
    assert parse_cents('') is None
    assert parse_cents('-1', allow_negative=False) is None


def test_parse_items_never_invents_values():
    items = parse_extracted_items([
        ExtractedItem('', '', '', '', 'item'),                     # nichts lesbar
        ExtractedItem('Cola', '3', '2.50', '', 'item'),             # Summe aus Menge × Preis
        ExtractedItem('Rabatt', '', '', '2.00', 'discount'),        # positiv erkannt
        ExtractedItem('Brot', '1', '', '3.20', 'item'),
    ])
    assert (items[0].description, items[0].total_cents, items[0].uncertain) == ('Unbekannte Position', None, True)
    assert (items[1].total_cents, items[1].uncertain) == (750, True)
    assert items[2].total_cents == -200
    assert (items[3].total_cents, items[3].uncertain) == (320, False)


# ---------------------------------------------------------------- Anbieter

def test_provider_selection(app, monkeypatch):
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    monkeypatch.delenv('RECEIPT_PROVIDER', raising=False)
    with app.app_context():
        assert isinstance(get_extractor(), DemoReceiptExtractor)  # auto ohne Key: Demo-Modus
        app.config['RECEIPT_PROVIDER'] = 'mock'                    # Alias
        assert isinstance(get_extractor(), DemoReceiptExtractor)
        app.config['RECEIPT_PROVIDER'] = 'claude'                  # Claude ohne Key -> Demo-Modus
        assert isinstance(get_extractor(), DemoReceiptExtractor)
        app.config['RECEIPT_PROVIDER'] = 'auto'
        app.config['ANTHROPIC_API_KEY'] = 'sk-ant-test'
        extractor = get_extractor()
        assert isinstance(extractor, ClaudeReceiptExtractor) and extractor.model == 'claude-opus-5-5'
        app.config['RECEIPT_AI_MODEL'] = 'claude-sonnet-5-5'
        app.config['RECEIPT_AI_FALLBACKS'] = 'off'
        extractor = get_extractor()
        assert extractor.model == 'claude-sonnet-5-5' and extractor.use_fallbacks is False
        app.config['RECEIPT_PROVIDER'] = 'none'
        assert get_extractor() is None
        app.config['RECEIPT_PROVIDER'] = 'unbekannt'
        with pytest.raises(RuntimeError):
            get_extractor()


class FakeMessages:
    def __init__(self, response=None, error=None):
        self.response, self.error, self.kwargs = response, error, None

    def create(self, **kwargs):
        self.kwargs = kwargs
        if self.error:
            raise self.error
        return self.response


def fake_client(response=None, error=None):
    messages = FakeMessages(response, error)
    return SimpleNamespace(messages=messages, beta=SimpleNamespace(messages=messages)), messages


def fake_response(payload, stop_reason='end_turn'):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return SimpleNamespace(stop_reason=stop_reason,
                           content=[SimpleNamespace(type='thinking', thinking=''), SimpleNamespace(type='text', text=text)])


CLAUDE_RESULT = {
    'readable': True, 'merchant': 'Bäckerei Schmidt', 'date': '2026-05-08', 'currency': 'eur', 'total': '7.40',
    'tax_included_in_prices': True, 'notes': '',
    'items': [
        {'description': 'Brötchen', 'quantity': '4', 'unit_price': '0.60', 'line_total': '2.40', 'kind': 'item', 'uncertain': False},
        {'description': 'Kuchen', 'quantity': '1', 'unit_price': '5.00', 'line_total': '5.00', 'kind': 'item', 'uncertain': False},
    ],
}


def test_claude_request_structure_and_parsing():
    client, messages = fake_client(fake_response(CLAUDE_RESULT))
    extractor = ClaudeReceiptExtractor(api_key='unused', client=client)
    result = extractor.extract(b'\xff\xd8jpegdata', 'image/jpeg')

    kwargs = messages.kwargs
    assert kwargs['model'] == 'claude-opus-5-5'
    assert kwargs['output_config']['format'] == {'type': 'json_schema', 'schema': RECEIPT_SCHEMA}
    assert kwargs['betas'] == [FALLBACK_BETA] and kwargs['fallbacks'] == 'default'
    assert 'thinking' not in kwargs and 'temperature' not in kwargs
    image_block = kwargs['messages'][0]['content'][0]
    assert image_block['type'] == 'image' and image_block['source']['media_type'] == 'image/jpeg'
    assert 'Erfinde niemals' in kwargs['system']

    assert result.merchant == 'Bäckerei Schmidt' and result.currency == 'EUR'
    assert [i.line_total for i in result.items] == ['2.40', '5.00']
    assert json.loads(result.raw) == CLAUDE_RESULT


def test_claude_without_fallbacks_uses_standard_endpoint():
    client, messages = fake_client(fake_response(CLAUDE_RESULT))
    client.beta = None  # darf nicht verwendet werden
    ClaudeReceiptExtractor(api_key='unused', client=client, use_fallbacks=False).extract(b'\xff\xd8x')
    assert 'betas' not in messages.kwargs and 'fallbacks' not in messages.kwargs


@pytest.mark.parametrize('response, message', [
    (fake_response(CLAUDE_RESULT, stop_reason='refusal'), 'abgelehnt'),
    (fake_response(CLAUDE_RESULT, stop_reason='max_tokens'), 'unvollständig'),
    (fake_response('kein json'), 'kein gültiges JSON'),
    (fake_response('[1, 2]'), 'unerwartetes Format'),
])
def test_claude_bad_responses(response, message):
    client, _ = fake_client(response)
    with pytest.raises(ExtractionError, match=message):
        ClaudeReceiptExtractor(api_key='unused', client=client).extract(b'\xff\xd8x')


def _status_error(cls, status):
    request = httpx2.Request('POST', 'https://api.anthropic.com/v1/messages')
    return cls('Fehler', response=httpx2.Response(status, request=request), body=None)


@pytest.mark.parametrize('error, message', [
    (lambda: anthropic.APIConnectionError(request=httpx2.Request('POST', 'https://api.anthropic.com')), 'nicht erreichbar'),
    (lambda: _status_error(anthropic.AuthenticationError, 401), 'API-Key'),
    (lambda: _status_error(anthropic.RateLimitError, 429), 'ausgelastet'),
    (lambda: _status_error(anthropic.BadRequestError, 400), 'nicht angenommen'),
    (lambda: _status_error(anthropic.InternalServerError, 500), 'HTTP 500'),
])
def test_claude_api_errors(error, message):
    client, _ = fake_client(error=error())
    with pytest.raises(ExtractionError, match=message):
        ClaudeReceiptExtractor(api_key='unused', client=client).extract(b'\xff\xd8x')


def test_demo_provider_only_recognizes_bundled_demo_receipts(app):
    """Der Demo-Modus erfindet keine Ergebnisse für beliebige Bilder."""
    from app.receipts.demo import DEMO_RECEIPTS, demo_image_path
    from app.receipts.extraction import RecognitionUnavailable
    from app.receipts.images import normalize_image
    with app.app_context():
        extractor = DemoReceiptExtractor()
        with pytest.raises(RecognitionUnavailable, match='nicht analysiert'):
            extractor.extract(normalize_image(make_image()))
        for demo in DEMO_RECEIPTS:
            result = extractor.extract(normalize_image(demo_image_path(demo).read_bytes()))
            assert result.readable and result.merchant == demo.result['merchant']
            assert 'Simulierte Erkennung' in result.notes and result.category_hint == demo.category


# ---------------------------------------------------------------- Upload und Bildverarbeitung

def test_upload_strips_metadata_and_stores_privately(client, app, setup, upload_dir):
    login(client, 'Alice')
    response = upload(client, setup.group_id, make_image(exif_gps=True))
    assert response.status_code == 302
    receipt = only_receipt(app)
    assert response.headers['Location'].endswith(f'/groups/{setup.group_id}/receipts/{receipt.id}')

    stored = upload_dir / receipt.image_filename
    assert stored.exists() and stored.parent == upload_dir
    with Image.open(stored) as image:
        assert image.format == 'JPEG'
        assert len(image.getexif()) == 0  # EXIF inkl. GPS entfernt
    assert 'static' not in str(stored)
    assert setup.extractor.calls == 1


@pytest.mark.parametrize('fmt, filename', [('PNG', 'b.png'), ('WEBP', 'b.webp'), ('HEIF', 'b.heic')])
def test_upload_accepts_png_webp_heic(client, app, setup, fmt, filename):
    login(client, 'Alice')
    assert upload(client, setup.group_id, make_image(fmt), filename).status_code == 302
    with app.app_context():
        assert Receipt.query.count() == 1


@pytest.mark.parametrize('data, filename', [
    (b'Das ist kein Bild', 'beleg.jpg'),
    (make_image('GIF'), 'beleg.gif'),
    (b'%PDF-1.7 ...', 'beleg.pdf'),
    (b'', 'leer.jpg'),
])
def test_upload_rejects_invalid_files(client, app, setup, upload_dir, data, filename):
    login(client, 'Alice')
    response = upload(client, setup.group_id, data, filename)
    assert response.status_code == 302 and response.headers['Location'].endswith('/receipts')
    with app.app_context():
        assert Receipt.query.count() == 0
    assert not upload_dir.exists() or not any(upload_dir.iterdir())
    assert setup.extractor.calls == 0


def test_upload_rejects_too_large_file(client, app, setup):
    app.config['RECEIPT_MAX_UPLOAD_MB'] = 0.001  # ~1 KB
    login(client, 'Alice')
    noisy = Image.effect_noise((300, 300), 80).convert('RGB')
    buffer = io.BytesIO()
    noisy.save(buffer, format='PNG')
    upload(client, setup.group_id, buffer.getvalue())
    with app.app_context():
        assert Receipt.query.count() == 0


def test_upload_without_file(client, app, setup):
    login(client, 'Alice')
    client.post(f'/groups/{setup.group_id}/receipts', data={}, content_type='multipart/form-data')
    with app.app_context():
        assert Receipt.query.count() == 0


# ---------------------------------------------------------------- Prüfung und Übernahme

def test_full_flow_creates_regular_expense(client, app, setup, upload_dir):
    login(client, 'Alice')
    upload(client, setup.group_id)
    receipt = only_receipt(app)

    page = client.get(f'/groups/{setup.group_id}/receipts/{receipt.id}').get_data(as_text=True)
    assert 'Trattoria Roma' in page and 'Pizza' in page and 'unsicher erkannt' in page
    with app.app_context():
        items = ReceiptItem.query.order_by(ReceiptItem.position).all()
        assert [(i.description, i.total_cents, i.uncertain) for i in items] == \
            [('Pizza', 1200, False), ('Pasta', 1500, False), ('Getränke', 800, True)]

    s = setup
    response = client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/submit', data=review_payload(s, [
        ('Pizza', '12.00', 'item', [s.alice]),
        ('Pasta', '15.00', 'item', [s.bob]),
        ('Getränke', '8.00', 'item', [s.alice, s.bob]),
    ], delete_image='1'))
    assert response.status_code == 302 and response.headers['Location'].endswith(f'/groups/{s.group_id}')

    with app.app_context():
        expense = Expense.query.one()
        assert (expense.title, expense.amount_cents, expense.split_type, expense.paid_by) == \
            ('Trattoria Roma', 3500, 'custom', s.alice)
        assert {p.user_id: p.share_cents for p in expense.participants} == {s.alice: 1600, s.bob: 1900}
        receipt_db = db.session.get(Receipt, receipt.id)
        assert receipt_db.status == 'confirmed' and receipt_db.expense_id == expense.id
        assert receipt_db.image_filename is None and receipt_db.image_deleted_by == s.alice
        assert receipt_db.image_deleted_at is not None
        assert {tuple(sorted(a.user_id for a in i.assignments)) for i in receipt_db.items} == \
            {(s.alice,), (s.bob,), tuple(sorted((s.alice, s.bob)))}
    assert not any(upload_dir.iterdir())  # Bild gelöscht

    # Reguläre Ausgabe -> bestehende Saldenberechnung greift ohne Sonderbehandlung
    assert balances_by_name(app, s.group_id) == {'Alice': 1900, 'Bob': -1900, 'Carol': 0}
    assert client.get(f'/groups/{s.group_id}').status_code == 200
    page = client.get(f'/groups/{s.group_id}/receipts/{receipt.id}').get_data(as_text=True)
    assert 'übernommen' in page and 'Originalbild gelöscht' in page

    # erneute Übernahme ist nicht möglich
    client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/submit', data=review_payload(s, [
        ('Pizza', '12.00', 'item', [s.alice])]))
    with app.app_context():
        assert Expense.query.count() == 1


def test_corrections_added_and_removed_rows(client, app, setup):
    s = setup
    login(client, 'Alice')
    upload(client, s.group_id)
    receipt = only_receipt(app)
    # Pasta korrigiert (14.50), Getränke entfernt, Dessert ergänzt, Trinkgeld anteilig
    client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/submit', data=review_payload(s, [
        ('Pizza', '12.00', 'item', [s.alice]),
        ('Pasta', '14,50', 'item', [s.bob]),
        ('Tiramisu', '6.50', 'item', [s.alice, s.bob, s.carol]),
        ('Trinkgeld', '3.30', 'tip', []),
    ], receipt_total='36.30'))
    with app.app_context():
        expense = Expense.query.one()
        shares = {p.user_id: p.share_cents for p in expense.participants}
    assert expense.amount_cents == 3630
    assert sum(shares.values()) == 3630
    # Artikel: Tiramisu 650/3 -> 218/216/216 (Rest an kleinste ID, wie bei der gleichmäßigen Aufteilung)
    # Alice 1418, Bob 1666, Carol 216 ; Trinkgeld 330 anteilig -> 142/167/21
    assert shares == {s.alice: 1418 + 142, s.bob: 1666 + 167, s.carol: 216 + 21}


def test_sum_mismatch_requires_confirmation(client, app, setup):
    s = setup
    login(client, 'Alice')
    upload(client, s.group_id)
    receipt = only_receipt(app)
    rows = [('Pizza', '12.00', 'item', [s.alice]), ('Pasta', '15.00', 'item', [s.bob])]

    response = client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/submit',
                           data=review_payload(s, rows), follow_redirects=True)
    assert 'weicht vom Gesamtbetrag' in response.get_data(as_text=True)
    with app.app_context():
        assert Expense.query.count() == 0
        assert ReceiptItem.query.count() == 2  # Entwurf gespeichert

    client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/submit',
                data=review_payload(s, rows, accept_difference='1'))
    with app.app_context():
        assert Expense.query.one().amount_cents == 2700


@pytest.mark.parametrize('rows, extra, message', [
    ([('Pizza', '35.00', 'item', [])], {}, 'niemandem zugeordnet'),
    ([('Pizza', 'zwölf', 'item', [1])], {}, 'keinen gültigen Betrag'),
    ([('Pizza', '35.00', 'item', [1])], {'title': ''}, 'Titel'),
    ([('Pizza', '35.00', 'item', [1])], {'date': 'gestern'}, 'Datum'),
    ([('Pizza', '35.00', 'item', [1])], {'paid_by': '999'}, 'bezahlt'),
    ([], {}, 'keine Positionen'),
    ([('Pizza', '35.00', 'item', [1])], {'currency': 'XXX'}, 'unterstützte Währung'),
    ([('Pizza', '35.00', 'item', [1])], {'category': 'hack'}, 'gültige Kategorie'),
])
def test_confirm_validation(client, app, setup, rows, extra, message):
    s = setup
    rows = [(d, t, k, [s.alice if u == 1 else u for u in users]) for d, t, k, users in rows]
    login(client, 'Alice')
    upload(client, s.group_id)
    receipt = only_receipt(app)
    response = client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/submit',
                           data=review_payload(s, rows, **extra), follow_redirects=True)
    assert message in response.get_data(as_text=True)
    with app.app_context():
        assert Expense.query.count() == 0
        assert db.session.get(Receipt, receipt.id).status == 'pending'


def test_save_draft_keeps_assignments(client, app, setup):
    s = setup
    login(client, 'Alice')
    upload(client, s.group_id)
    receipt = only_receipt(app)
    client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/submit', data=review_payload(
        s, [('Pizza', '12.00', 'item', [s.carol])], action='save', title='Entwurf'))
    with app.app_context():
        receipt_db = db.session.get(Receipt, receipt.id)
        assert receipt_db.title == 'Entwurf' and receipt_db.status == 'pending'
        assert [[a.user_id for a in i.assignments] for i in receipt_db.items] == [[s.carol]]
        assert Expense.query.count() == 0


def test_foreign_currency_receipt_is_converted(client, app, setup):
    """Belege in Fremdwährung werden mit dem Kurs zum Belegdatum in die Gruppenwährung umgerechnet."""
    from decimal import Decimal
    from app.currency.rates import RateQuote, RateUnavailable
    from app.currency.service import set_rate_provider

    class Rates:
        name = 'frankfurter'
        fail = True

        def get_rate(self, base, quote, on_date):
            if self.fail:
                raise RateUnavailable('Kursanbieter ist nicht erreichbar.')
            return RateQuote(Decimal('0.9'), on_date, self.name)

    rates = Rates()
    set_rate_provider(app, rates)
    s = setup
    s.extractor.result = restaurant_receipt(currency='USD')
    login(client, 'Alice')
    upload(client, s.group_id)
    receipt = only_receipt(app)
    page = client.get(f'/groups/{s.group_id}/receipts/{receipt.id}').get_data(as_text=True)
    assert '<option value="USD" data-exponent="2" selected>' in page and 'id="fx-section"' in page
    rows = [('Pizza', '12.00', 'item', [s.alice]), ('Pasta', '15.00', 'item', [s.bob]),
            ('Getränke', '8.00', 'item', [s.alice, s.bob])]

    # Kursanbieter fällt aus -> verständliche Meldung, keine Ausgabe, Entwurf bleibt
    response = client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/submit',
                           data=review_payload(s, rows, currency='USD'), follow_redirects=True)
    assert 'Kurs manuell ein' in response.get_data(as_text=True)
    with app.app_context():
        assert Expense.query.count() == 0 and ReceiptItem.query.count() == 3

    rates.fail = False
    client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/submit', data=review_payload(s, rows, currency='USD'))
    with app.app_context():
        expense = Expense.query.one()
        shares = {p.user_id: p.share_cents for p in expense.participants}
        assert (expense.original_currency, expense.original_amount_minor) == ('USD', 3500)
        assert expense.amount_cents == 3150 and Decimal(expense.exchange_rate) == Decimal('0.9')
        assert shares == {s.alice: 1440, s.bob: 1710} and sum(shares.values()) == 3150


def test_foreign_currency_receipt_with_manual_rate(client, app, setup):
    s = setup
    s.extractor.result = restaurant_receipt(currency='USD')
    login(client, 'Alice')
    upload(client, s.group_id)
    receipt = only_receipt(app)
    client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/submit', data=review_payload(
        s, [('Alles', '35.00', 'item', [s.alice, s.bob, s.carol])], currency='USD', manual_rate='0,8'))
    with app.app_context():
        expense = Expense.query.one()
        assert (expense.amount_cents, expense.rate_source) == (2800, 'manual')
        assert sorted(p.share_cents for p in expense.participants) == [933, 933, 934]


def test_jpy_receipt_amounts_without_decimals(client, app, setup):
    s = setup
    with app.app_context():
        db.session.get(Group, s.group_id).currency = 'JPY'
        db.session.commit()
    s.extractor.result = ExtractedReceipt(readable=True, merchant='Konbini', date='2026-04-03', currency='JPY',
                                          total='1568', items=[ExtractedItem('Bento', '1', '598', '598'),
                                                               ExtractedItem('Tee', '1', '970', '970')])
    login(client, 'Alice')
    upload(client, s.group_id)
    receipt = only_receipt(app)
    with app.app_context():
        assert [i.total_cents for i in ReceiptItem.query.order_by(ReceiptItem.position)] == [598, 970]
    page = client.get(f'/groups/{s.group_id}/receipts/{receipt.id}').get_data(as_text=True)
    assert 'value="598"' in page and '1568 ¥' in page
    client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/submit', data=review_payload(
        s, [('Bento', '598', 'item', [s.alice]), ('Tee', '970', 'item', [s.bob, s.carol])],
        currency='JPY', receipt_total='1568'))
    with app.app_context():
        expense = Expense.query.one()
        assert expense.amount_cents == 1568
        assert {p.user_id: p.share_cents for p in expense.participants} == {s.alice: 598, s.bob: 485, s.carol: 485}


def test_receipt_category_is_stored(client, app, setup):
    s = setup
    login(client, 'Alice')
    upload(client, s.group_id)
    receipt = only_receipt(app)
    client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/submit', data=review_payload(
        s, [('Alles', '35.00', 'item', [s.alice])], category='restaurant'))
    with app.app_context():
        assert Expense.query.one().category == 'restaurant'


def test_unreadable_receipt_allows_manual_entry(client, app, setup):
    s = setup
    s.extractor.result = ExtractedReceipt(readable=False, notes='Das Bild ist stark verschwommen.')
    login(client, 'Alice')
    upload(client, s.group_id)
    receipt = only_receipt(app)
    assert receipt.extraction_status == 'unreadable'
    page = client.get(f'/groups/{s.group_id}/receipts/{receipt.id}').get_data(as_text=True)
    assert 'nicht lesbar' in page and 'verschwommen' in page
    with app.app_context():
        assert ReceiptItem.query.count() == 0

    client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/submit', data=review_payload(
        s, [('Einkauf', '20.00', 'item', [s.alice, s.bob])], receipt_total='20.00', title='Supermarkt'))
    with app.app_context():
        assert Expense.query.one().amount_cents == 2000


def test_extraction_api_error_is_reported(client, app, setup):
    s = setup
    s.extractor.error = ExtractionError('Die Belegerkennung ist nicht erreichbar.')
    login(client, 'Alice')
    upload(client, s.group_id)
    receipt = only_receipt(app)
    assert receipt.extraction_status == 'failed'
    page = client.get(f'/groups/{s.group_id}/receipts/{receipt.id}').get_data(as_text=True)
    assert 'nicht erreichbar' in page and 'Erneut erkennen' in page

    s.extractor.error = None
    client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/retry')
    with app.app_context():
        assert db.session.get(Receipt, receipt.id).extraction_status == 'ok'
        assert ReceiptItem.query.count() == 3
    assert s.extractor.calls == 2


def test_without_provider_manual_mode(client, app, setup):
    set_extractor(app, None)
    login(client, 'Alice')
    assert 'deaktiviert' in client.get(f'/groups/{setup.group_id}/receipts').get_data(as_text=True)
    upload(client, setup.group_id)
    receipt = only_receipt(app)
    assert receipt.extraction_status == 'skipped' and receipt.provider is None


def test_demo_mode_unknown_photo_goes_to_manual_entry(client, app, setup):
    set_extractor(app, DemoReceiptExtractor())
    login(client, 'Alice')
    assert 'Demo-Modus' in client.get(f'/groups/{setup.group_id}/receipts').get_data(as_text=True)
    upload(client, setup.group_id)
    receipt = only_receipt(app)
    assert receipt.extraction_status == 'skipped' and receipt.provider == 'demo'
    page = client.get(f'/groups/{setup.group_id}/receipts/{receipt.id}').get_data(as_text=True)
    assert 'nicht analysiert' in page and 'Simulierte Erkennung' not in page
    with app.app_context():
        assert ReceiptItem.query.count() == 0


def test_demo_receipt_button_and_upload_of_demo_image(client, app, setup):
    from app.receipts.demo import DEMO_BY_KEY, demo_image_path
    set_extractor(app, DemoReceiptExtractor())
    login(client, 'Alice')
    client.post(f'/groups/{setup.group_id}/receipts/demo/trattoria-eur')
    with app.app_context():
        demo_path = demo_image_path(DEMO_BY_KEY['trattoria-eur'])
    upload(client, setup.group_id, demo_path.read_bytes(), 'trattoria.png')   # heruntergeladenes Demo-Bild
    with app.app_context():
        receipts = Receipt.query.order_by(Receipt.id).all()
        assert [(r.extraction_status, r.merchant, r.category, r.stated_total_cents) for r in receipts] == \
            [('ok', 'Trattoria Roma', 'restaurant', 4150)] * 2
        receipt_id = receipts[0].id
    page = client.get(f'/groups/{setup.group_id}/receipts/{receipt_id}').get_data(as_text=True)
    assert 'Simulierte Erkennung (Demo-Modus)' in page
    assert client.post(f'/groups/{setup.group_id}/receipts/demo/gibt-es-nicht').status_code == 404


# ---------------------------------------------------------------- Zugriffsschutz und Löschung

def test_access_control(client, app, setup, make_user, make_group):
    s = setup
    login(client, 'Alice')
    upload(client, s.group_id)
    receipt = only_receipt(app)
    logout(client)

    mallory = make_user('Mallory')
    other_group = make_group('Andere', mallory)
    login(client, 'Mallory')
    base = f'/groups/{s.group_id}/receipts'
    for method, url in [('get', base), ('get', f'{base}/{receipt.id}'), ('get', f'{base}/{receipt.id}/image'),
                        ('post', f'{base}/{receipt.id}/submit'), ('post', f'{base}/{receipt.id}/retry'),
                        ('post', f'{base}/{receipt.id}/image/delete'), ('post', f'{base}/{receipt.id}/discard')]:
        response = getattr(client, method)(url)
        assert response.status_code == 302 and response.headers['Location'].endswith('/dashboard'), url
    upload(client, s.group_id)

    # Beleg einer fremden Gruppe über die eigene Gruppen-URL -> 404
    assert client.get(f'/groups/{other_group}/receipts/{receipt.id}').status_code == 404
    assert client.get(f'/groups/{other_group}/receipts/{receipt.id}/image').status_code == 404
    with app.app_context():
        assert Receipt.query.count() == 1
        assert db.session.get(Receipt, receipt.id).image_filename is not None

    logout(client)
    assert client.get(f'{base}/{receipt.id}/image').status_code == 302  # nicht angemeldet


def test_image_endpoint_is_private(client, app, setup):
    login(client, 'Alice')
    upload(client, setup.group_id)
    receipt = only_receipt(app)
    response = client.get(f'/groups/{setup.group_id}/receipts/{receipt.id}/image')
    assert response.status_code == 200 and response.mimetype == 'image/jpeg'
    assert 'no-store' in response.headers['Cache-Control']
    assert response.headers['X-Content-Type-Options'] == 'nosniff'
    logout(client)
    login(client, 'Bob')  # Gruppenmitglied darf das Bild sehen
    assert client.get(f'/groups/{setup.group_id}/receipts/{receipt.id}/image').status_code == 200


def test_image_deletion_permissions(client, app, setup, upload_dir):
    s = setup
    login(client, 'Bob')
    upload(client, s.group_id)
    receipt = only_receipt(app)
    logout(client)

    login(client, 'Carol')  # weder hochgeladen noch Ersteller
    client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/image/delete')
    client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/discard')
    with app.app_context():
        assert db.session.get(Receipt, receipt.id).image_filename is not None
    logout(client)

    login(client, 'Alice')  # Ersteller der Gruppe
    client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/image/delete')
    with app.app_context():
        receipt_db = db.session.get(Receipt, receipt.id)
        assert receipt_db.image_filename is None and receipt_db.image_deleted_by == s.alice
    assert not any(upload_dir.iterdir())
    assert client.get(f'/groups/{s.group_id}/receipts/{receipt.id}/image').status_code == 404


def test_discard_pending_receipt(client, app, setup, upload_dir):
    login(client, 'Alice')
    upload(client, setup.group_id)
    receipt = only_receipt(app)
    client.post(f'/groups/{setup.group_id}/receipts/{receipt.id}/discard')
    with app.app_context():
        assert Receipt.query.count() == 0 and ReceiptItem.query.count() == 0
    assert not any(upload_dir.iterdir())


def test_confirmed_receipt_cannot_be_discarded(client, app, setup):
    s = setup
    login(client, 'Alice')
    upload(client, s.group_id)
    receipt = only_receipt(app)
    client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/submit', data=review_payload(
        s, [('Alles', '35.00', 'item', [s.alice, s.bob])]))
    client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/discard')
    with app.app_context():
        assert Receipt.query.count() == 1 and Expense.query.count() == 1
    # Bild kann auch nach der Übernahme gelöscht werden
    client.post(f'/groups/{s.group_id}/receipts/{receipt.id}/image/delete')
    with app.app_context():
        assert db.session.get(Receipt, receipt.id).image_filename is None


def test_group_page_links_to_receipts(client, setup):
    login(client, 'Alice')
    assert f'/groups/{setup.group_id}/receipts' in client.get(f'/groups/{setup.group_id}').get_data(as_text=True)


# ---------------------------------------------------------------- Migration

def test_legacy_database_gets_receipt_tables(tmp_path):
    db_path = create_legacy_db(tmp_path / 'moneymates.db')
    app = create_app({'TESTING': True, 'SECRET_KEY': 'test', 'SQLALCHEMY_DATABASE_URI': f'sqlite:///{db_path}'})
    with app.app_context():
        result = run_upgrades()
        assert {'receipt', 'receipt_item', 'receipt_item_assignment'} <= set(result['created_tables'])
        assert result['backup'] is not None
        assert len(db.session.get(Group, 1).expenses) == 2
        db.engine.dispose()
