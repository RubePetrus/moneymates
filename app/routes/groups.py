import secrets
from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user
from app import db
from app.models import Group, GroupMember
from app.helpers import get_member_group_or_403
from app.currency.codes import DEFAULT_CURRENCY, get_currency

groups_bp = Blueprint('groups', __name__)


@groups_bp.route('/dashboard')
@login_required
def dashboard():
    from app.routes.expenses import calculate_balances
    memberships = GroupMember.query.filter_by(user_id=current_user.id).all()
    groups = [m.group for m in memberships]
    # Pro Gruppe: eigener Saldo und Summe der Ausgaben (ohne Begleichungen).
    # Beträge verschiedener Gruppen werden bewusst nicht addiert (unterschiedliche Währungen möglich).
    summaries = {}
    for group in groups:
        balances = dict(calculate_balances(group)) if group.expenses else {}
        summaries[group.id] = {
            'balance': balances.get(current_user.username, 0),
            'total': sum(e.amount_cents for e in group.expenses if e.split_type != 'settlement'),
            'count': sum(1 for e in group.expenses if e.split_type != 'settlement'),
        }
    return render_template('groups/dashboard.html', groups=groups, summaries=summaries)


@groups_bp.route('/groups/create', methods=['GET', 'POST'])
@login_required
def create():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        if not name:
            flash('Bitte einen Gruppennamen eingeben.', 'danger')
            return render_template('groups/create.html')

        currency = (request.form.get('currency') or DEFAULT_CURRENCY).strip().upper()
        if get_currency(currency) is None:
            flash('Bitte eine gültige Abrechnungswährung auswählen.', 'danger')
            return render_template('groups/create.html')

        invite_code = secrets.token_urlsafe(6)

        group = Group(name=name, invite_code=invite_code, created_by=current_user.id, currency=currency)
        db.session.add(group)
        db.session.flush()

        member = GroupMember(user_id=current_user.id, group_id=group.id)
        db.session.add(member)
        db.session.commit()

        flash(f'Gruppe „{group.name}" wurde erstellt! Einladungscode: {invite_code}', 'success')
        return redirect(url_for('groups.detail', group_id=group.id))

    return render_template('groups/create.html')


@groups_bp.route('/groups/join', methods=['GET', 'POST'])
@login_required
def join():
    if request.method == 'POST':
        code = request.form.get('invite_code', '').strip()
        if not code:
            flash('Bitte einen Einladungscode eingeben.', 'danger')
            return render_template('groups/join.html')

        group = Group.query.filter_by(invite_code=code).first()
        if not group:
            flash('Kein gültiger Einladungscode. Bitte prüfe die Eingabe.', 'danger')
            return render_template('groups/join.html')

        already_member = GroupMember.query.filter_by(
            user_id=current_user.id, group_id=group.id
        ).first()
        if already_member:
            flash(f'Du bist bereits Mitglied der Gruppe „{group.name}".', 'info')
            return redirect(url_for('groups.detail', group_id=group.id))

        member = GroupMember(user_id=current_user.id, group_id=group.id)
        db.session.add(member)
        db.session.commit()

        flash(f'Du bist der Gruppe „{group.name}" beigetreten!', 'success')
        return redirect(url_for('groups.detail', group_id=group.id))

    return render_template('groups/join.html')


@groups_bp.route('/groups/<int:group_id>')
@login_required
def detail(group_id):
    from app.routes.expenses import calculate_balances
    group = get_member_group_or_403(group_id)
    members = [m.user for m in group.members]
    balances = calculate_balances(group) if group.expenses else []
    return render_template('groups/detail.html', group=group, members=members, balances=balances)


@groups_bp.errorhandler(403)
def forbidden(e):
    flash('Du hast keinen Zugriff auf diese Gruppe.', 'danger')
    return redirect(url_for('groups.dashboard'))
