"""Flask in einem einzelnen SQLite-basierten Durable Object für den Prototyp."""
import asyncio
import hashlib
import hmac
import json
import secrets
import traceback
from decimal import Decimal

import js
from pyodide.ffi import JsException, create_proxy, run_sync
from workers import DurableObject, Response, WorkerEntrypoint, wsgi

from app import create_app, db
from app.currency.rates import FrankfurterProvider, RateUnavailable
from app.currency.service import set_rate_provider
from app.receipts.extraction import ExtractionError
from app.receipts.providers import set_extractor
from app.receipts.providers.claude import ClaudeReceiptExtractor, DEFAULT_MODEL
from app.upgrades import run_upgrades


def log_failure(request, stage, error):
    # Keine Fehlermeldung mit SQL-Parametern, Cookies oder Formulardaten ausgeben.
    frames = traceback.extract_tb(error.__traceback__)
    print(json.dumps({
        'stage': stage,
        'ray': request.headers.get('cf-ray'),
        'error': type(error).__name__,
        'frames': [f'{f.name}:{f.lineno}' for f in frames[-8:]],
    }))


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        try:
            return await self.env.MONEY.getByName("main").fetch(request)
        except Exception as exc:
            log_failure(request, 'worker', exc)
            return Response(
                'MoneyMates ist gerade nicht erreichbar. Bitte lade die Seite erneut.',
                status=503, headers={'Cache-Control': 'no-store'},
            )


# Die Web-Crypto-Obergrenze für PBKDF2 unterscheidet sich zwischen
# Wrangler und Cloudflare. Dasselbe Verfahren und Speicherformat beibehalten.
def derive(password, salt):
    from Crypto.Hash import SHA256
    from Crypto.Protocol.KDF import PBKDF2
    return PBKDF2(password.encode(), salt.encode(), dkLen=32, count=600000,
                  hmac_hash_module=SHA256).hex()


def hash_password(password):
    salt = secrets.token_hex(16)
    return f'pbkdf2:sha256:600000${salt}${derive(password, salt)}'


def verify_password(stored, password):
    method, _, payload = stored.partition('$')
    salt, _, digest = payload.partition('$')
    if method != 'pbkdf2:sha256:600000' or not salt or len(digest) != 64 or not digest.isascii():
        return False
    return hmac.compare_digest(digest, derive(password, salt))


class WorkerRates(FrankfurterProvider):
    def _fetch(self, url):
        try:
            response = run_sync(js.fetch(url, signal=js.AbortSignal.timeout(int(self.timeout * 1000))))
            if not response.ok:
                raise RateUnavailable(f'Kursanbieter antwortete mit HTTP {response.status}.')
            return json.loads(run_sync(response.text()), parse_float=Decimal)
        except (OSError, ValueError, JsException) as exc:
            raise RateUnavailable('Kursanbieter ist nicht erreichbar.') from exc


class WorkerClaude(ClaudeReceiptExtractor):
    """Die Messages API über Fetch aufrufen, ohne native SDK-Abhängigkeiten."""

    def __init__(self, key, model):
        self.key = key
        self.model = model
        self.use_fallbacks = False

    def extract(self, image_bytes, media_type='image/jpeg'):
        headers = js.Headers.new()
        headers.set('content-type', 'application/json')
        headers.set('x-api-key', self.key)
        headers.set('anthropic-version', '2023-06-01')
        try:
            response = run_sync(js.fetch(
                'https://api.anthropic.com/v1/messages', method='POST', headers=headers,
                body=json.dumps(self._request_kwargs(image_bytes, media_type)),
                signal=js.AbortSignal.timeout(90000),
            ))
            if not response.ok:
                raise ExtractionError(f'Belegerkennung fehlgeschlagen (HTTP {response.status}).')
            message = json.loads(run_sync(response.text()))
            text = next((b['text'] for b in message['content'] if b['type'] == 'text'), '')
            return self.parse_response(message.get('stop_reason'), text)
        except (OSError, ValueError, JsException, KeyError, TypeError) as exc:
            raise ExtractionError('Keine gültige Antwort der Belegerkennung.') from exc


class Storage:
    """Datenbank und Belegänderungen gemeinsam vor der HTTP-Antwort sichern."""

    def __init__(self, storage):
        self.storage = storage
        self.kv = storage.kv
        self.pending = {}
        self.hashes = []
        self.secret = self.kv.get('session')
        if not self.secret:
            self.secret = secrets.token_hex(32)
            self.kv.put('session', self.secret)

    def put(self, filename, data):
        self.pending[filename] = data

    def delete(self, filename):
        self.pending[filename] = None

    def read(self, filename):
        data = self.kv.get(filename)
        if data is None:
            raise FileNotFoundError(filename)
        return bytes(data)

    def restore(self):
        # SQLAlchemy verwendet für sqlite:// eine einzelne In-Memory-Verbindung.
        with db.engine.connect() as connection:
            self.sqlite = connection.connection.driver_connection
            count = self.kv.get('blocks')
            if count:
                blocks = [self.read(f'db:{i}') for i in range(count)]
                self.sqlite.deserialize(b''.join(blocks))
                self.hashes = [hashlib.sha256(block).digest() for block in blocks]
            # Für die SQLite-Kopie und die Bildverarbeitung gilt das Worker-Speicherlimit.
            self.sqlite.execute('PRAGMA max_page_count=1536')
        run_upgrades()
        self.save()

    def save(self):
        data = self.sqlite.serialize()
        size = 64 * 1024
        blocks = [memoryview(data)[i:i + size] for i in range(0, len(data), size)]
        hashes = [hashlib.sha256(block).digest() for block in blocks]

        def write():
            for i, block in enumerate(blocks):
                if i >= len(self.hashes) or hashes[i] != self.hashes[i]:
                    self.kv.put(f'db:{i}', bytes(block))
            if len(hashes) != len(self.hashes):
                for i in range(len(hashes), len(self.hashes)):
                    self.kv.delete(f'db:{i}')
                self.kv.put('blocks', len(hashes))
            for filename, image in self.pending.items():
                if image is None:
                    self.kv.delete(filename)
                else:
                    self.kv.put(filename, image)

        callback = create_proxy(write)
        try:
            self.storage.transactionSync(callback)
        finally:
            callback.destroy()
        self.hashes = hashes
        self.pending.clear()


class MoneyMates(DurableObject):
    def __init__(self, ctx, env):
        super().__init__(ctx, env)
        self.lock = asyncio.Lock()
        self.store = Storage(self.ctx.storage)
        self.app = create_app({
            'SQLALCHEMY_DATABASE_URI': 'sqlite://',
            'PROPAGATE_EXCEPTIONS': True,
            'SECRET_KEY': self.store.secret,
            'SESSION_COOKIE_SECURE': True,
            'SESSION_COOKIE_SAMESITE': 'Lax',
            'HASH_PASSWORD': hash_password,
            'VERIFY_PASSWORD': verify_password,
            'RECEIPT_MAX_UPLOAD_MB': 2,
            'RECEIPT_MAX_PIXELS': 2_500_000,
            'MAX_CONTENT_LENGTH': 3 * 1024 * 1024,
            'RECEIPT_PROVIDER': 'demo',
        })
        self.app.extensions['receipt_storage'] = self.store

        @self.app.after_request
        def prevent_session_caching(response):
            # HTML und Weiterleitungen können sitzungsgebundene CSRF-Tokens enthalten.
            if response.mimetype == 'text/html':
                response.cache_control.no_store = True
            return response

        set_rate_provider(self.app, WorkerRates())
        key = getattr(self.env, 'ANTHROPIC_API_KEY', None)
        if key:
            set_extractor(self.app, WorkerClaude(key, getattr(self.env, 'RECEIPT_AI_MODEL', DEFAULT_MODEL)))
        with self.app.app_context():
            self.store.restore()

    async def fetch(self, request):
        # Auch während externer Kursabfragen nur eine DB-Transaktion gleichzeitig.
        async with self.lock:
            before = self.store.sqlite.total_changes
            stage = 'flask'
            try:
                response = await wsgi.fetch(self.app, request, self.env)
                if response.status >= 500:
                    raise RuntimeError('Flask-Fehler')
                if self.store.sqlite.total_changes != before:
                    stage = 'save'
                    self.store.save()
                return response
            except BaseException as exc:
                log_failure(request, stage, exc)
                self.ctx.abort('Vorgang abgebrochen, letzten gespeicherten Stand neu laden')
            finally:
                self.store.pending.clear()
