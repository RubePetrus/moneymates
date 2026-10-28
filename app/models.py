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
    # Abrechnungswährung: alle amount_cents/share_cents der Gruppe sind in dieser Währung
    currency = db.Column(db.String(3), nullable=False, default='EUR', server_default='EUR')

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
    # Ausgabenkategorie (Schlüssel aus app/analytics/categories.py)
    category = db.Column(db.String(20), nullable=False, default='other', server_default='other')

    # Mehrwährung: amount_cents bleibt der Betrag in der kleinsten Einheit der Gruppenwährung.
    # Originalbetrag und verwendeter Kurs werden zur Nachvollziehbarkeit eingefroren gespeichert.
    # Bei Altdaten sind diese Felder leer (= Betrag wurde in der Gruppenwährung erfasst).
    original_currency = db.Column(db.String(3), nullable=True)
    original_amount_minor = db.Column(db.Integer, nullable=True)
    exchange_rate = db.Column(db.String(40), nullable=True)  # Decimal als Text: 1 original = rate Gruppenwährung
    rate_date = db.Column(db.Date, nullable=True)
    rate_source = db.Column(db.String(20), nullable=True)
    rate_fetched_at = db.Column(db.DateTime, nullable=True)

    group = db.relationship('Group', back_populates='expenses')
    payer = db.relationship('User', back_populates='paid_expenses', foreign_keys=[paid_by])
    participants = db.relationship('ExpenseParticipant', back_populates='expense', cascade='all, delete-orphan')

    @property
    def amount_euro(self):
        return self.amount_cents / 100

    @property
    def is_converted(self):
        """True, wenn die Ausgabe in einer anderen als der Gruppenwährung erfasst wurde."""
        return bool(self.original_currency) and self.original_currency != self.group.currency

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


class ExchangeRate(db.Model):
    """Zwischenspeicher abgerufener Wechselkurse (1 base = rate quote)."""
    __tablename__ = 'exchange_rate'
    __table_args__ = (UniqueConstraint('base', 'quote', 'requested_date', 'source', name='uq_exchange_rate'),)

    id = db.Column(db.Integer, primary_key=True)
    base = db.Column(db.String(3), nullable=False)
    quote = db.Column(db.String(3), nullable=False)
    requested_date = db.Column(db.Date, nullable=False)
    rate_date = db.Column(db.Date, nullable=False)
    rate = db.Column(db.String(40), nullable=False)
    source = db.Column(db.String(20), nullable=False)
    fetched_at = db.Column(db.DateTime, nullable=False)

    def __repr__(self):
        return f'<ExchangeRate {self.base}/{self.quote} {self.rate_date} {self.rate}>'


class Receipt(db.Model):
    """
    Hochgeladener Beleg mit den (korrigierbaren) Erkennungsergebnissen.
    Nach der Bestätigung verweist expense_id auf die daraus erzeugte reguläre Ausgabe.
    """
    __tablename__ = 'receipt'

    STATUS_PENDING = 'pending'      # hochgeladen, noch nicht übernommen
    STATUS_CONFIRMED = 'confirmed'  # als Ausgabe übernommen

    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'), nullable=False, index=True)
    uploaded_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), nullable=False, default=STATUS_PENDING)

    # Bilddatei (relativ zum Upload-Verzeichnis); None, sobald das Bild gelöscht wurde
    image_filename = db.Column(db.String(64), nullable=True)
    image_deleted_at = db.Column(db.DateTime, nullable=True)
    image_deleted_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)

    # Erkennung
    provider = db.Column(db.String(30), nullable=True)
    extraction_status = db.Column(db.String(20), nullable=True)  # ok | unreadable | failed | skipped
    extraction_message = db.Column(db.String(500), nullable=True)
    merchant = db.Column(db.String(200), nullable=True)
    receipt_date = db.Column(db.Date, nullable=True)
    currency = db.Column(db.String(3), nullable=True)
    detected_total_cents = db.Column(db.Integer, nullable=True)
    tax_included = db.Column(db.Boolean, nullable=True)
    raw_result = db.Column(db.Text, nullable=True)  # Rohantwort (JSON) zur Nachvollziehbarkeit

    # Entwurfswerte aus der Prüfung (bis zur Übernahme änderbar)
    title = db.Column(db.String(200), nullable=True)
    payer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    stated_total_cents = db.Column(db.Integer, nullable=True)  # Gesamtbetrag laut Beleg (vom Nutzer bestätigt)
    category = db.Column(db.String(20), nullable=True)  # Ausgabenkategorie für die erzeugte Ausgabe

    expense_id = db.Column(db.Integer, db.ForeignKey('expense.id'), nullable=True)
    confirmed_at = db.Column(db.DateTime, nullable=True)

    group = db.relationship('Group')
    uploader = db.relationship('User', foreign_keys=[uploaded_by])
    image_deleter = db.relationship('User', foreign_keys=[image_deleted_by])
    payer = db.relationship('User', foreign_keys=[payer_id])
    expense = db.relationship('Expense')
    items = db.relationship('ReceiptItem', back_populates='receipt', cascade='all, delete-orphan',
                            order_by='ReceiptItem.position')

    def __repr__(self):
        return f'<Receipt {self.id} group={self.group_id} {self.status}>'


class ReceiptItem(db.Model):
    """Eine Position eines Belegs. kind: item | tip | fee | tax | discount."""
    __tablename__ = 'receipt_item'

    id = db.Column(db.Integer, primary_key=True)
    receipt_id = db.Column(db.Integer, db.ForeignKey('receipt.id'), nullable=False, index=True)
    position = db.Column(db.Integer, nullable=False)
    description = db.Column(db.String(200), nullable=False)
    quantity = db.Column(db.String(20), nullable=True)
    unit_price_cents = db.Column(db.Integer, nullable=True)
    total_cents = db.Column(db.Integer, nullable=True)  # None = Preis nicht erkannt
    kind = db.Column(db.String(20), nullable=False, default='item')
    uncertain = db.Column(db.Boolean, nullable=False, default=False)

    receipt = db.relationship('Receipt', back_populates='items')
    assignments = db.relationship('ReceiptItemAssignment', back_populates='item', cascade='all, delete-orphan')

    def __repr__(self):
        return f'<ReceiptItem {self.description} {self.total_cents}>'


class ReceiptItemAssignment(db.Model):
    """Zuordnung einer Belegposition zu einem Gruppenmitglied (Mehrfachzuordnung = Teilung)."""
    __tablename__ = 'receipt_item_assignment'
    __table_args__ = (UniqueConstraint('item_id', 'user_id', name='uq_receipt_item_assignment'),)

    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey('receipt_item.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

    item = db.relationship('ReceiptItem', back_populates='assignments')
    user = db.relationship('User')
