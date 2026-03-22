from datetime import datetime, timezone
from decimal import Decimal
from app import db


# ── Association table ────────────────────────────────────────────────────────
transaction_tags = db.Table(
    'transaction_tags',
    db.Column('transaction_id', db.Integer, db.ForeignKey('transactions.id', ondelete='CASCADE'), primary_key=True),
    db.Column('tag_id', db.Integer, db.ForeignKey('tags.id', ondelete='CASCADE'), primary_key=True),
)


# ── Account ──────────────────────────────────────────────────────────────────
class Account(db.Model):
    __tablename__ = 'accounts'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    type = db.Column(db.String(50), nullable=False)        # checking | savings | credit | investment
    currency = db.Column(db.String(10), default='USD', nullable=False)
    initial_balance = db.Column(db.Numeric(15, 2), default=0, nullable=False)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))

    transactions = db.relationship('Transaction', back_populates='account', lazy='dynamic',
                                   cascade='all, delete-orphan')

    @property
    def balance(self):
        """Computed balance: initial + sum of signed amounts."""
        total = Decimal(str(self.initial_balance))
        for t in self.transactions:
            total += t.signed_amount
        return total

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'type': self.type,
            'currency': self.currency,
            'initial_balance': float(self.initial_balance),
            'balance': float(self.balance),
            'notes': self.notes,
        }

    def __repr__(self):
        return f'<Account {self.name}>'


# ── Tag ───────────────────────────────────────────────────────────────────────
class Tag(db.Model):
    __tablename__ = 'tags'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey('tags.id'), nullable=True)
    color = db.Column(db.String(7), default='#6366f1', nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    children = db.relationship('Tag', back_populates='parent', lazy='select',
                               foreign_keys=[parent_id])
    parent = db.relationship('Tag', remote_side=[id], back_populates='children',
                             foreign_keys=[parent_id])

    @property
    def full_path(self):
        if self.parent:
            return f'{self.parent.full_path} > {self.name}'
        return self.name

    @property
    def depth(self):
        depth = 0
        p = self.parent
        while p:
            depth += 1
            p = p.parent
        return depth

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'parent_id': self.parent_id,
            'color': self.color,
            'full_path': self.full_path,
            'depth': self.depth,
        }

    def __repr__(self):
        return f'<Tag {self.full_path}>'


# ── Transaction ───────────────────────────────────────────────────────────────
TRANSACTION_TYPES = ('expense', 'income', 'transfer', 'shared_expense', 'refund')

# Signs for balance calculation: positive types add to balance, negative subtract
TYPE_SIGN = {
    'expense': -1,
    'income': +1,
    'transfer': -1,       # debit from this account (credit to destination handled separately)
    'shared_expense': -1,
    'refund': +1,
}


class Transaction(db.Model):
    __tablename__ = 'transactions'

    id = db.Column(db.Integer, primary_key=True)
    amount = db.Column(db.Numeric(15, 2), nullable=False)   # always stored positive
    date = db.Column(db.DateTime, nullable=False)
    account_id = db.Column(db.Integer, db.ForeignKey('accounts.id', ondelete='CASCADE'), nullable=False)
    type = db.Column(db.String(50), nullable=False, default='expense')
    notes = db.Column(db.Text, nullable=True)
    attachments = db.Column(db.JSON, default=list, nullable=False)
    is_recurring = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))

    account = db.relationship('Account', back_populates='transactions')
    tags = db.relationship('Tag', secondary=transaction_tags, lazy='subquery',
                           backref=db.backref('transactions', lazy=True))

    @property
    def signed_amount(self):
        sign = TYPE_SIGN.get(self.type, -1)
        return Decimal(str(self.amount)) * sign

    def to_dict(self):
        return {
            'id': self.id,
            'amount': float(self.amount),
            'signed_amount': float(self.signed_amount),
            'date': self.date.isoformat(),
            'account_id': self.account_id,
            'account_name': self.account.name if self.account else None,
            'type': self.type,
            'notes': self.notes or '',
            'attachments': self.attachments or [],
            'is_recurring': self.is_recurring,
            'tag_ids': [t.id for t in self.tags],
            'tags': [t.to_dict() for t in self.tags],
        }

    def __repr__(self):
        return f'<Transaction {self.type} {self.amount}>'


# ── Rule ─────────────────────────────────────────────────────────────────────
class Rule(db.Model):
    __tablename__ = 'rules'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    priority = db.Column(db.Integer, default=0, nullable=False)
    conditions = db.Column(db.JSON, nullable=False, default=list)
    actions = db.Column(db.JSON, nullable=False, default=list)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'priority': self.priority,
            'conditions': self.conditions,
            'actions': self.actions,
            'is_active': self.is_active,
        }

    def __repr__(self):
        return f'<Rule {self.name}>'
