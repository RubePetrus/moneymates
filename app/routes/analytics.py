from datetime import date, timedelta

from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user

from app.analytics.categories import CATEGORIES, get_category
from app.analytics.service import build_group_analytics, build_personal_overview, parse_filters
from app.helpers import get_member_group_or_403
from app.models import GroupMember
from app.routes.expenses import calculate_balances, calculate_settlements

analytics_bp = Blueprint('analytics', __name__)


@analytics_bp.app_context_processor
def category_context():
    return {'expense_categories': CATEGORIES, 'get_expense_category': get_category}


@analytics_bp.route('/groups/<int:group_id>/analytics')
@login_required
def group(group_id):
    group = get_member_group_or_403(group_id)
    member_ids = {m.user_id for m in group.members}
    filters, warnings = parse_filters(request.args, member_ids)
    for message in warnings:
        flash(message, 'warning')

    data = build_group_analytics(
        group, filters, current_user.id,
        balances=calculate_balances(group),
        suggested_payments=calculate_settlements(group),
    )
    today = date.today()
    quick_ranges = [
        ('Letzte 30 Tage', url_for('analytics.group', group_id=group.id,
                                   **{'from': (today - timedelta(days=29)).isoformat(), 'to': today.isoformat()})),
        ('Dieses Jahr', url_for('analytics.group', group_id=group.id,
                                **{'from': today.replace(month=1, day=1).isoformat(), 'to': today.isoformat()})),
    ]
    return render_template('analytics/group.html', group=group, data=data, quick_ranges=quick_ranges)


@analytics_bp.route('/analytics')
@login_required
def overview():
    memberships = GroupMember.query.filter_by(user_id=current_user.id).all()
    rows = build_personal_overview([m.group for m in memberships], current_user.id, calculate_balances)
    return render_template('analytics/overview.html', rows=rows)


@analytics_bp.errorhandler(403)
def forbidden(e):
    flash('Du hast keinen Zugriff auf diese Gruppe.', 'danger')
    return redirect(url_for('groups.dashboard'))
