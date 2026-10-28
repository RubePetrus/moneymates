"""
Demo-Daten für die Präsentation des Prototyps (CLI: ``flask seed-demo``).

Schreibt ausschließlich in eine LEERE Datenbank (keine Benutzer vorhanden) und
bricht sonst ab – bestehende Daten werden nie verändert. Empfohlen wird eine
eigene Demo-Datenbank, z. B. über ``start-demo.bat``.

Wechselkurse der Demo-Daten stammen aus dem DemoRateProvider und sind als
„Demo-Kurs“ gekennzeichnet; es werden keine externen Dienste benötigt.
"""
from datetime import date, datetime, timezone

import click
from werkzeug.security import generate_password_hash

from app import db
from app.currency.money import allocate, convert_minor
from app.currency.rates import DemoRateProvider
from app.currency.service import Conversion, apply_conversion
from app.models import Expense, ExpenseParticipant, Group, GroupMember, User

DEMO_PASSWORD = 'demo1234'
DEMO_USERS = ['anna', 'ben', 'clara', 'deniz']


def _split_equal(amount, user_ids):
    ids = sorted(user_ids)
    base, rest = divmod(amount, len(ids))
    return {uid: base + (rest if i == 0 else 0) for i, uid in enumerate(ids)}


def _add_expense(group, payer, title, original_amount, currency, on_date, category, user_ids, shares=None):
    """Legt eine Ausgabe an – bei Fremdwährung mit (gekennzeichnetem) Demo-Kurs."""
    if currency == group.currency:
        conversion = Conversion(currency, original_amount, original_amount, 1, on_date, 'identity', None)
    else:
        quote = DemoRateProvider().get_rate(currency, group.currency, on_date)
        conversion = Conversion(currency, original_amount,
                                convert_minor(original_amount, currency, group.currency, quote.rate),
                                quote.rate, quote.rate_date, quote.source,
                                datetime.now(timezone.utc).replace(tzinfo=None))
    if shares is None:
        split_type, group_shares = 'equal', _split_equal(conversion.amount_minor, user_ids)
    else:
        split_type, group_shares = 'custom', allocate(conversion.amount_minor, shares)
    expense = Expense(title=title, amount_cents=conversion.amount_minor, date=on_date, group_id=group.id,
                      paid_by=payer.id, split_type=split_type, category=category)
    apply_conversion(expense, conversion)
    db.session.add(expense)
    db.session.flush()
    for uid, share in group_shares.items():
        db.session.add(ExpenseParticipant(expense_id=expense.id, user_id=uid, share_cents=share))
    return expense


def _settlement(group, payer, recipient, amount, on_date, note='Begleichung'):
    expense = Expense(title=note, amount_cents=amount, date=on_date, group_id=group.id, paid_by=payer.id,
                      split_type='settlement', category='other')
    apply_conversion(expense, Conversion(group.currency, amount, amount, 1, on_date, 'identity', None))
    db.session.add(expense)
    db.session.flush()
    db.session.add(ExpenseParticipant(expense_id=expense.id, user_id=recipient.id, share_cents=amount))


def seed_demo_data():
    """Erzeugt Demo-Benutzer, -Gruppen und -Ausgaben. Erwartet eine leere Datenbank."""
    if User.query.first() is not None:
        raise RuntimeError('Die Datenbank enthält bereits Benutzer. Demo-Daten werden nur in eine leere '
                           'Datenbank geschrieben (z. B. mit start-demo.bat).')

    users = {}
    for name in DEMO_USERS:
        users[name] = User(username=name, email=f'{name}@demo.moneymates.local',
                           password=generate_password_hash(DEMO_PASSWORD))
        db.session.add(users[name])
    db.session.flush()
    anna, ben, clara, deniz = (users[n] for n in DEMO_USERS)

    def group(name, code, currency, owner, members):
        g = Group(name=name, invite_code=code, created_by=owner.id, currency=currency)
        db.session.add(g)
        db.session.flush()
        for member in members:
            db.session.add(GroupMember(user_id=member.id, group_id=g.id))
        return g

    everyone = [u.id for u in users.values()]

    # Thailand-Reise: Abrechnung in EUR, Ausgaben teils in THB (Demo-Kurs)
    thai = group('Thailand-Reise', 'DEMO-TH1', 'EUR', anna, users.values())
    _add_expense(thai, anna, 'Flughafentransfer', 2400, 'EUR', date(2026, 3, 9), 'transport', everyone)
    _add_expense(thai, clara, 'Hotel Bangkok (3 Nächte)', 1260000, 'THB', date(2026, 3, 9), 'accommodation', everyone)
    _add_expense(thai, ben, 'Street-Food-Tour', 240000, 'THB', date(2026, 3, 10), 'restaurant', everyone)
    _add_expense(thai, deniz, 'Tempel-Eintritt', 80000, 'THB', date(2026, 3, 11), 'leisure', everyone)
    _add_expense(thai, anna, '7-Eleven Einkauf', 64000, 'THB', date(2026, 3, 11), 'groceries',
                 [anna.id, ben.id], shares={anna.id: 40000, ben.id: 24000})
    _settlement(thai, ben, clara, 5000, date(2026, 3, 12), 'Rückzahlung Hotel')

    # WG Küche: Alltag in EUR
    wg = group('WG Küche', 'DEMO-WG1', 'EUR', ben, [anna, ben, clara])
    wg_ids = [anna.id, ben.id, clara.id]
    _add_expense(wg, ben, 'Wocheneinkauf', 8640, 'EUR', date(2026, 4, 2), 'groceries', wg_ids)
    _add_expense(wg, clara, 'Putzmittel', 1497, 'EUR', date(2026, 4, 6), 'other', wg_ids)
    _add_expense(wg, anna, 'Pizza-Abend', 3850, 'EUR', date(2026, 4, 12), 'restaurant', wg_ids,
                 shares={anna.id: 1450, ben.id: 1200, clara.id: 1200})

    # Tokio-Trip: Abrechnung in JPY (keine Nachkommastellen)
    tokyo = group('Tokio-Trip', 'DEMO-JP1', 'JPY', clara, [clara, deniz, anna])
    jp_ids = [clara.id, deniz.id, anna.id]
    _add_expense(tokyo, clara, 'Ryokan Kyoto', 54000, 'JPY', date(2026, 4, 1), 'accommodation', jp_ids)
    _add_expense(tokyo, deniz, 'Shinkansen Tokio–Kyoto', 41820, 'JPY', date(2026, 4, 1), 'transport', jp_ids)
    _add_expense(tokyo, anna, 'Ramen', 3600, 'JPY', date(2026, 4, 2), 'restaurant', jp_ids)
    _add_expense(tokyo, anna, 'Souvenirs (in EUR bezahlt)', 4500, 'EUR', date(2026, 4, 3), 'leisure',
                 [anna.id, deniz.id])

    db.session.commit()
    return {'users': len(users), 'groups': 3, 'password': DEMO_PASSWORD}


def register_cli(app):
    @app.cli.command('seed-demo')
    def seed_demo_command():
        """Füllt eine LEERE Datenbank mit Demo-Daten für die Präsentation."""
        from app.upgrades import run_upgrades
        run_upgrades()
        try:
            result = seed_demo_data()
        except RuntimeError as exc:
            raise click.ClickException(str(exc))
        click.echo(f'Demo-Daten angelegt: {result["users"]} Benutzer ({", ".join(DEMO_USERS)}), '
                   f'{result["groups"]} Gruppen. Passwort für alle: {result["password"]}')
