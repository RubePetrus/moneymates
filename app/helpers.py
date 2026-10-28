from flask import abort
from flask_login import current_user
from app.models import Group, GroupMember


def get_member_group_or_403(group_id):
    """Gibt die Gruppe zurück, wenn der aktuelle Nutzer Mitglied ist, sonst 403."""
    group = Group.query.get_or_404(group_id)
    member = GroupMember.query.filter_by(user_id=current_user.id, group_id=group_id).first()
    if not member:
        abort(403)
    return group
