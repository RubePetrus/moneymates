"""
Erzeugt die Bilddateien der Demo-Belege (app/static/demo/receipts/*.png).

Die Inhalte stammen aus app/receipts/demo.py, damit Bild und simuliertes
Erkennungsergebnis immer übereinstimmen. Aufruf (im Projektordner):

    python tools/generate_demo_receipts.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from app.receipts.demo import DEMO_RECEIPTS, DEMO_DIR  # noqa: E402

WIDTH = 560


def font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # ältere Pillow-Versionen
        return ImageFont.load_default()


def render(receipt):
    data = receipt.result
    lines = []
    lines.append(('center', data['merchant'], 30, True))
    for extra in receipt.header_lines:
        lines.append(('center', extra, 18, False))
    lines.append(('center', f"Datum: {data['date']}", 18, False))
    lines.append(('rule', '', 0, False))
    for item in data['items']:
        qty = f"{item['quantity']} x " if item['quantity'] and item['quantity'] != '1' else ''
        lines.append(('pair', (f"{qty}{item['description']}", item['line_total']), 20, False))
    lines.append(('rule', '', 0, False))
    lines.append(('pair', (f"SUMME {data['currency']}", data['total']), 26, True))
    for extra in receipt.footer_lines:
        lines.append(('center', extra, 16, False))
    lines.append(('center', 'DEMO-BELEG - MoneyMates', 16, False))

    height = 90 + sum(44 if kind != 'rule' else 24 for kind, *_ in lines)
    image = Image.new('RGB', (WIDTH, height), (252, 251, 247))
    draw = ImageDraw.Draw(image)
    y = 40
    for kind, text, size, bold in lines:
        if kind == 'rule':
            draw.line((40, y + 10, WIDTH - 40, y + 10), fill=(90, 90, 90), width=2)
            y += 24
            continue
        f = font(size)
        if kind == 'center':
            w = draw.textlength(text, font=f)
            draw.text(((WIDTH - w) / 2, y), text, fill=(20, 20, 20), font=f, stroke_width=1 if bold else 0)
        else:
            left, right = text
            draw.text((40, y), left, fill=(20, 20, 20), font=f, stroke_width=1 if bold else 0)
            w = draw.textlength(right, font=f)
            draw.text((WIDTH - 40 - w, y), right, fill=(20, 20, 20), font=f, stroke_width=1 if bold else 0)
        y += 44
    return image


def main():
    target = Path(__file__).resolve().parents[1] / DEMO_DIR
    target.mkdir(parents=True, exist_ok=True)
    for receipt in DEMO_RECEIPTS:
        path = target / receipt.filename
        render(receipt).save(path, format='PNG', optimize=True)
        print('erstellt:', path)


if __name__ == '__main__':
    main()
