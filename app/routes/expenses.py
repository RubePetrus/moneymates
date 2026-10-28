from datetime import date
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required
from app import db
from app.models import Expense, ExpenseParticipant
from app.helpers import get_member_group_or_403

expenses_bp = Blueprint('expenses', __name__)


def parse_cents(euro_str):
    """Wandelt einen Euro-String in Cent (int) um. Gibt None bei ungültiger Eingabe zurück."""
    try:
        value = Decimal(str(euro_str).replace(',', '.').strip())
        return int(value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP) * 100)
    except (InvalidOperation, ValueError):
        return None


def calculate_balances(group):
    """
    Berechnet den Netto-Saldo jedes Mitglieds in Cent anhand von share_cents.
    Positiver Saldo: Person bekommt Geld.
    Negativer Saldo: Person schuldet Geld.
    Gibt eine Liste von (username, saldo_cents) zurück, sortiert nach Saldo absteigend.
    """
    salden = {m.user_id: 0 for m in group.members}
    user_names = {m.user_id: m.user.username for m in group.members}

    for expense in group.expenses:
        salden[expense.paid_by] += expense.amount_cents
        for p in expense.participants:
            if p.user_id in salden:
                salden[p.user_id] -= p.share_cents

    result = [(user_names[uid], saldo) for uid, saldo in salden.items()]
    result.sort(key=lambda x: x[1], reverse=True)
    return result


def calculate_settlements(group):
    """
    Greedy-Algorithmus: Berechnet konkrete Ausgleichszahlungen aus den Netto-Salden.
    Gibt eine Liste von (schuldner_name, glaebiger_name, betrag_cents) zurück.
    """
    balances = calculate_balances(group)

    schuldner = [[name, saldo] for name, saldo in balances if saldo < 0]
    glaeubiger = [[name, saldo] for name, saldo in balances if saldo > 0]

    schuldner.sort(key=lambda x: x[1])
    glaeubiger.sort(key=lambda x: x[1], reverse=True)

    zahlungen = []
    while schuldner and glaeubiger:
        s = schuldner[0]
        g = glaeubiger[0]

        betrag = min(abs(s[1]), g[1])
        zahlungen.append((s[0], g[0], betrag))

        s[1] += betrag
        g[1] -= betrag

        if s[1] == 0:
            schuldner.pop(0)
        if g[1] == 0:
            glaeubiger.pop(0)

    return zahlungen


@expenses_bp.route('/groups/<int:group_id>/expenses/add', methods=['GET', 'POST'])
@login_required
def add(group_id):
    group = get_member_group_or_403(group_id)
    members = [m.user for m in group.members]
    member_ids = {m.id for m in members}

    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        amount_str = request.form.get('amount', '').strip()
        date_str = request.form.get('date', '').strip()
        paid_by_str = request.form.get('paid_by', '')
        split_type = request.form.get('split_type', 'equal')
        participant_ids_str = request.form.getlist('participants')

        def render_form(msg, category='danger'):
            flash(msg, category)
            return render_template('expenses/add.html', group=group, members=members, today=date.today())

        if not title or not amount_str or not date_str or not paid_by_str:
            return render_form('Bitte alle Felder ausfuellen.')

        amount_cents = parse_cents(amount_str)
        if amount_cents is None or amount_cents <= 0:
            return render_form('Bitte einen gueltigen positiven Betrag eingeben (z. B. 12.50).')

        try:
            expense_date = date.fromisoformat(date_str)
        except ValueError:
            return render_form('Ungueltiges Datum.')

        try:
            paid_by_id = int(paid_by_str)
        except ValueError:
            return render_form('Ungueltiger Zahler.')

        if paid_by_id not in member_ids:
            return render_form('Der Zahler muss Mitglied der Gruppe sein.')

        if split_type not in ('equal', 'custom'):
            return render_form('Ungueltiger Aufteilungstyp.')

        try:
            participant_ids = [int(pid) for pid in participant_ids_str]
        except ValueError:
            return render_form('Ungueltige Auswahl der beteiligten Personen.')

        # Doppelte Auswahl (z. B. durch manipulierte Formulardaten) entfernen, Reihenfolge bleibt erhalten
        participant_ids = list(dict.fromkeys(participant_ids))

        if not participant_ids:
            return render_form('Bitte mindestens eine beteiligte Person auswaehlen.')

        for pid in participant_ids:
            if pid not in member_ids:
                return render_form('Alle beteiligten Personen muessen Mitglieder der Gruppe sein.')

        # Anteile berechnen
        if split_type == 'equal':
            participant_ids_sorted = sorted(participant_ids)
            n = len(participant_ids_sorted)
            anteil = amount_cents // n
            rest = amount_cents - anteil * n
            shares = {}
            for i, pid in enumerate(participant_ids_sorted):
                shares[pid] = anteil + (rest if i == 0 else 0)

        else:  # custom
            shares = {}
            for pid in participant_ids:
                share_str = request.form.get(f'share_{pid}', '').strip()
                if not share_str:
                    return render_form('Bitte gib fuer jede ausgewaehlte Person einen gueltigen Betrag ein.')
                share = parse_cents(share_str)
                if share is None:
                    return render_form('Bitte gib fuer jede ausgewaehlte Person einen gueltigen Betrag ein.')
                if share <= 0:
                    return render_form('Einzelbetraege muessen groesser als 0 sein.')
                shares[pid] = share

            total_shares = sum(shares.values())
            if total_shares != amount_cents:
                diff_euro = abs(total_shares - amount_cents) / 100
                return render_form(
                    f'Die Summe der Einzelbetraege ({total_shares / 100:.2f} €) '
                    f'muss dem Gesamtbetrag ({amount_cents / 100:.2f} €) entsprechen '
                    f'(Differenz: {diff_euro:.2f} €).'
                )

        expense = Expense(
            title=title,
            amount_cents=amount_cents,
            date=expense_date,
            group_id=group.id,
            paid_by=paid_by_id,
            split_type=split_type
        )
        db.session.add(expense)
        db.session.flush()

        for pid, share in shares.items():
            db.session.add(ExpenseParticipant(
                expense_id=expense.id,
                user_id=pid,
                share_cents=share
            ))

        db.session.commit()
        flash(f'Ausgabe \"{title}\" ({amount_cents / 100:.2f} €) wurde eingetragen.', 'success')
        return redirect(url_for('groups.detail', group_id=group.id))

    return render_template('expenses/add.html', group=group, members=members, today=date.today())


@expenses_bp.route('/groups/<int:group_id>/settlements/add', methods=['GET', 'POST'])
@login_required
def add_settlement(group_id):
    group = get_member_group_or_403(group_id)
    members = [m.user for m in group.members]
    member_ids = {m.id for m in members}
    member_map = {m.id: m.username for m in members}

    if request.method == 'POST':
        paid_by_str = request.form.get('paid_by', '')
        recipient_str = request.form.get('recipient', '')
        amount_str = request.form.get('amount', '').strip()
        date_str = request.form.get('date', '').strip()
        note = request.form.get('note', '').strip()

        def render_form(msg, category='danger'):
            flash(msg, category)
            return render_template('expenses/add_settlement.html', group=group, members=members, today=date.today())

        if not paid_by_str or not recipient_str or not amount_str or not date_str:
            return render_form('Bitte alle Pflichtfelder ausfüllen.')

        amount_cents = parse_cents(amount_str)
        if amount_cents is None or amount_cents <= 0:
            return render_form('Bitte einen gültigen positiven Betrag eingeben (z. B. 12.50).')

        try:
            settlement_date = date.fromisoformat(date_str)
        except ValueError:
            return render_form('Ungültiges Datum.')

        try:
            paid_by_id = int(paid_by_str)
            recipient_id = int(recipient_str)
        except ValueError:
            return render_form('Ungültige Auswahl.')

        if paid_by_id not in member_ids or recipient_id not in member_ids:
            return render_form('Beide Personen müssen Mitglieder der Gruppe sein.')

        if paid_by_id == recipient_id:
            return render_form('Zahler und Empfänger dürfen nicht dieselbe Person sein.')

        title = note if note else 'Begleichung'

        expense = Expense(
            title=title,
            amount_cents=amount_cents,
            date=settlement_date,
            group_id=group.id,
            paid_by=paid_by_id,
            split_type='settlement'
        )
        db.session.add(expense)
        db.session.flush()

        db.session.add(ExpenseParticipant(
            expense_id=expense.id,
            user_id=recipient_id,
            share_cents=amount_cents
        ))

        db.session.commit()
        flash(
            f'Begleichung von {member_map[paid_by_id]} an {member_map[recipient_id]} '
            f'({amount_cents / 100:.2f} €) eingetragen.',
            'success'
        )
        return redirect(url_for('expenses.settlements', group_id=group.id))

    return render_template('expenses/add_settlement.html', group=group, members=members, today=date.today())


@expenses_bp.route('/groups/<int:group_id>/settlements')
@login_required
def settlements(group_id):
    group = get_member_group_or_403(group_id)
    balances = calculate_balances(group)
    zahlungen = calculate_settlements(group)
    recorded_settlements = [e for e in group.expenses if e.split_type == 'settlement']
    return render_template(
        'groups/settlements.html',
        group=group,
        balances=balances,
        zahlungen=zahlungen,
        recorded_settlements=recorded_settlements
    )


@expenses_bp.errorhandler(403)
def forbidden(e):
    flash('Du hast keinen Zugriff auf diese Gruppe.', 'danger')
    return redirect(url_for('groups.dashboard'))
