from flask_login import UserMixin
from sqlalchemy import UniqueConstraint
from app import db, login_manager


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


class User(db.Model, UserMixin):
    __tablename__ = 'user'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(256), nullable=False)

    memberships = db.relationship('GroupMember', back_populates='user', cascade='all, delete-orphan')
    paid_expenses = db.relationship('Expense', back_populates='payer', foreign_keys='Expense.paid_by')
    participations = db.relationship('ExpenseParticipant', back_populates='user', cascade='all, delete-orphan')

    def __repr__(self):
        return f'<User {self.username}>'


class Group(db.Model):
    __tablename__ = 'group'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    invite_code = db.Column(db.String(10), unique=True, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

    creator = db.relationship('User', foreign_keys=[created_by])
    members = db.relationship('GroupMember', back_populates='group', cascade='all, delete-orphan')
    expenses = db.relationship('Expense', back_populates='group', cascade='all, delete-orphan', order_by='Expense.date.desc()')

    def __repr__(self):
        return f'<Group {self.name}>'


class GroupMember(db.Model):
    __tablename__ = 'group_member'
    __table_args__ = (UniqueConstraint('user_id', 'group_id', name='uq_group_member'),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'), nullable=False)

    user = db.relationship('User', back_populates='memberships')
    group = db.relationship('Group', back_populates='members')

    def __repr__(self):
        return f'<GroupMember user={self.user_id} group={self.group_id}>'


class Expense(db.Model):
    __tablename__ = 'expense'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    amount_cents = db.Column(db.Integer, nullable=False)
    date = db.Column(db.Date, nullable=False)
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'), nullable=False)
    paid_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    split_type = db.Column(db.String(20), nullable=False, default='equal')

    group = db.relationship('Group', back_populates='expenses')
    payer = db.relationship('User', back_populates='paid_expenses', foreign_keys=[paid_by])
    participants = db.relationship('ExpenseParticipant', back_populates='expense', cascade='all, delete-orphan')

    @property
    def amount_euro(self):
        return self.amount_cents / 100

    def __repr__(self):
        return f'<Expense {self.title} {self.amount_cents}ct>'


class ExpenseParticipant(db.Model):
    __tablename__ = 'expense_participant'
    __table_args__ = (UniqueConstraint('expense_id', 'user_id', name='uq_expense_participant'),)

    id = db.Column(db.Integer, primary_key=True)
    expense_id = db.Column(db.Integer, db.ForeignKey('expense.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    share_cents = db.Column(db.Integer, nullable=False)

    expense = db.relationship('Expense', back_populates='participants')
    user = db.relationship('User', back_populates='participations')

    def __repr__(self):
        return f'<ExpenseParticipant expense={self.expense_id} user={self.user_id}>'
