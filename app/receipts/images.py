"""
Sichere Verarbeitung hochgeladener Belegbilder.

- Prüfung von Dateigröße und tatsächlichem Bildformat (Inhalt, nicht Dateiendung)
- Schutz vor Dekompressionsbomben (maximale Pixelzahl)
- Neu-Kodierung als JPEG ohne Metadaten (EXIF inkl. GPS-Position wird entfernt),
  Ausrichtung gemäß EXIF wird vorher angewendet, lange Kante auf MAX_EDGE begrenzt
- Speicherung unter einem zufälligen Dateinamen außerhalb von /static
  (Standard: instance/receipts), Auslieferung nur über eine geschützte Route
"""
import os
import re
import secrets
from io import BytesIO
from pathlib import Path

from flask import current_app
from PIL import Image, ImageOps, UnidentifiedImageError

try:  # HEIC/HEIF (iPhone) – optional
    from pillow_heif import register_heif_opener
    register_heif_opener()
    HEIF_SUPPORTED = True
except ImportError:  # pragma: no cover - abhängig von der Installation
    HEIF_SUPPORTED = False

ALLOWED_FORMATS = {'JPEG', 'PNG', 'WEBP'} | ({'HEIF'} if HEIF_SUPPORTED else set())
ACCEPT_ATTRIBUTE = 'image/jpeg,image/png,image/webp' + (',image/heic,image/heif,.heic,.heif' if HEIF_SUPPORTED else '')
DEFAULT_MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 50_000_000
MAX_EDGE = 2400
JPEG_QUALITY = 85

_FILENAME_RE = re.compile(r'^[0-9a-f]{32}\.jpg$')


class InvalidImage(ValueError):
    """Die hochgeladene Datei ist kein zulässiges Bild."""


def _setting(name):
    return current_app.config.get(name) or os.environ.get(name) or None


def max_upload_bytes():
    configured = _setting('RECEIPT_MAX_UPLOAD_MB')
    return int(float(configured) * 1024 * 1024) if configured else DEFAULT_MAX_BYTES


def allowed_formats_label():
    return 'JPG, PNG, WebP' + (', HEIC' if HEIF_SUPPORTED else '')


def normalize_image(data):
    """Prüft die Bilddaten und gibt ein bereinigtes JPEG (bytes) zurück."""
    if not data:
        raise InvalidImage('Die Datei ist leer.')
    try:
        with Image.open(BytesIO(data)) as probe:
            image_format = probe.format
            width, height = probe.size
            if image_format not in ALLOWED_FORMATS:
                raise InvalidImage(f'Nicht unterstütztes Dateiformat. Erlaubt sind: {allowed_formats_label()}.')
            if width * height > current_app.config.get('RECEIPT_MAX_PIXELS', MAX_PIXELS):
                raise InvalidImage('Das Bild ist zu groß (Auflösung).')
            probe.verify()

        with Image.open(BytesIO(data)) as image:
            image = ImageOps.exif_transpose(image)
            image = image.convert('RGB')
            image.thumbnail((MAX_EDGE, MAX_EDGE))
            # Frisches Bild ohne jegliche Metadaten erzeugen
            clean = Image.new('RGB', image.size)
            clean.paste(image)
            output = BytesIO()
            clean.save(output, format='JPEG', quality=JPEG_QUALITY, optimize=True)
            return output.getvalue()
    except InvalidImage:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError):
        raise InvalidImage(f'Die Datei ist kein gültiges Bild. Erlaubt sind: {allowed_formats_label()}.')
    except (OSError, SyntaxError, ValueError):
        raise InvalidImage('Das Bild ist beschädigt oder konnte nicht gelesen werden.')


def read_upload(file_storage):
    """Liest eine hochgeladene Datei mit Größenbegrenzung."""
    limit = max_upload_bytes()
    data = file_storage.stream.read(limit + 1)
    if len(data) > limit:
        raise InvalidImage(f'Die Datei ist zu groß (maximal {limit // (1024 * 1024)} MB).')
    return data


def upload_dir():
    configured = _setting('RECEIPT_UPLOAD_DIR')
    path = Path(configured) if configured else Path(current_app.instance_path) / 'receipts'
    path.mkdir(parents=True, exist_ok=True)
    return path


def store_image(jpeg_bytes):
    filename = f'{secrets.token_hex(16)}.jpg'
    store = current_app.extensions.get('receipt_storage')
    if store is None:
        (upload_dir() / filename).write_bytes(jpeg_bytes)
    else:
        store.put(filename, jpeg_bytes)
    return filename


def read_image(filename):
    if not filename or not _FILENAME_RE.fullmatch(filename):
        raise ValueError('Ungültiger Dateiname.')
    store = current_app.extensions.get('receipt_storage')
    if store is not None:
        return store.read(filename)
    return (upload_dir() / filename).read_bytes()


def delete_image_file(filename):
    """Löscht die Bilddatei; eine bereits fehlende Datei gilt als gelöscht."""
    if not filename or not _FILENAME_RE.fullmatch(filename):
        return
    store = current_app.extensions.get('receipt_storage')
    if store is not None:
        store.delete(filename)
    else:
        (upload_dir() / filename).unlink(missing_ok=True)
