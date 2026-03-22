from datetime import datetime, timezone
from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash
from sqlalchemy import or_, and_
from app import db
from app.models import Transaction, Tag, Account, TRANSACTION_TYPES
from app.services.rules_engine import apply_all_rules
from app.routes.tags import get_flat_tags

bp = Blueprint('transactions', __name__)

PER_PAGE = 25


def _parse_date(s: str):
    if not s:
        return None
    for fmt in ('%Y-%m-%d', '%Y-%m-%dT%H:%M', '%Y-%m-%dT%H:%M:%S'):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _build_query(args):
    """Build a filtered Transaction query from request args."""
    q = Transaction.query

    date_from = _parse_date(args.get('date_from', ''))
    date_to = _parse_date(args.get('date_to', ''))
    tag_ids = [int(t) for t in args.getlist('tag_ids') if t.isdigit()]
    account_id = args.get('account_id', type=int)
    txn_type = args.get('type', '')
    amount_min = args.get('amount_min', type=float)
    amount_max = args.get('amount_max', type=float)
    search = args.get('q', '').strip()

    if date_from:
        q = q.filter(Transaction.date >= date_from)
    if date_to:
        # Include the full end day
        from datetime import timedelta
        q = q.filter(Transaction.date < date_to + timedelta(days=1))
    if tag_ids:
        for tid in tag_ids:
            q = q.filter(Transaction.tags.any(Tag.id == tid))
    if account_id:
        q = q.filter(Transaction.account_id == account_id)
    if txn_type and txn_type in TRANSACTION_TYPES:
        q = q.filter(Transaction.type == txn_type)
    if amount_min is not None:
        q = q.filter(Transaction.amount >= amount_min)
    if amount_max is not None:
        q = q.filter(Transaction.amount <= amount_max)
    if search:
        q = q.filter(Transaction.notes.ilike(f'%{search}%'))

    return q.order_by(Transaction.date.desc(), Transaction.id.desc())


# ── Page routes ───────────────────────────────────────────────────────────────

@bp.route('/')
def home():
    return redirect(url_for('transactions.index'))


@bp.route('/transactions')
def index():
    query = _build_query(request.args)
    page = request.args.get('page', 1, type=int)
    pagination = query.paginate(page=page, per_page=PER_PAGE, error_out=False)

    accounts = Account.query.order_by(Account.name).all()
    flat_tags = get_flat_tags()
    # Pre-serialize for JS consumption
    flat_tags_json = [
        {'id': item['tag'].id, 'name': item['tag'].name,
         'color': item['tag'].color, 'level': item['level'],
         'parent_id': item['tag'].parent_id}
        for item in flat_tags
    ]

    return render_template(
        'transactions/index.html',
        transactions=pagination.items,
        pagination=pagination,
        accounts=accounts,
        flat_tags=flat_tags,
        flat_tags_json=flat_tags_json,
        transaction_types=TRANSACTION_TYPES,
        filters=request.args,
    )


# ── JSON API ──────────────────────────────────────────────────────────────────

@bp.route('/api/transactions', methods=['GET'])
def api_list():
    query = _build_query(request.args)
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', PER_PAGE, type=int)
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)

    return jsonify({
        'items': [t.to_dict() for t in pagination.items],
        'total': pagination.total,
        'page': pagination.page,
        'pages': pagination.pages,
        'per_page': pagination.per_page,
    })


@bp.route('/api/transactions', methods=['POST'])
def api_create():
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400

    errors = _validate_transaction_data(data)
    if errors:
        return jsonify({'errors': errors}), 422

    date = _parse_date(data['date']) or datetime.now(timezone.utc)
    tag_ids = [int(t) for t in data.get('tag_ids', []) if str(t).isdigit()]
    tags = Tag.query.filter(Tag.id.in_(tag_ids)).all() if tag_ids else []

    txn = Transaction(
        amount=float(data['amount']),
        date=date,
        account_id=int(data['account_id']),
        type=data['type'],
        notes=data.get('notes', ''),
        attachments=data.get('attachments', []),
        is_recurring=bool(data.get('is_recurring', False)),
        tags=tags,
    )
    db.session.add(txn)
    db.session.flush()   # assign ID so rules engine can use it

    apply_all_rules(txn)

    db.session.commit()
    # Refresh to ensure relationships (tags) are loaded after commit
    db.session.refresh(txn)
    return jsonify(txn.to_dict()), 201


@bp.route('/api/transactions/<int:txn_id>', methods=['GET'])
def api_get(txn_id):
    txn = db.session.get(Transaction, txn_id)
    if txn is None:
        from flask import abort
        abort(404)
    return jsonify(txn.to_dict())


@bp.route('/api/transactions/<int:txn_id>', methods=['PUT'])
def api_update(txn_id):
    txn = db.session.get(Transaction, txn_id)
    if txn is None:
        from flask import abort; abort(404)
    data = request.get_json()

    if 'amount' in data:
        txn.amount = float(data['amount'])
    if 'date' in data:
        d = _parse_date(data['date'])
        if d:
            txn.date = d
    if 'account_id' in data:
        txn.account_id = int(data['account_id'])
    if 'type' in data and data['type'] in TRANSACTION_TYPES:
        txn.type = data['type']
    if 'notes' in data:
        txn.notes = data['notes']
    if 'is_recurring' in data:
        txn.is_recurring = bool(data['is_recurring'])
    if 'tag_ids' in data:
        tag_ids = [int(t) for t in data['tag_ids'] if str(t).isdigit()]
        txn.tags = Tag.query.filter(Tag.id.in_(tag_ids)).all() if tag_ids else []

    db.session.commit()
    return jsonify(txn.to_dict())


@bp.route('/api/transactions/<int:txn_id>', methods=['DELETE'])
def api_delete(txn_id):
    txn = db.session.get(Transaction, txn_id)
    if txn is None:
        from flask import abort; abort(404)
    db.session.delete(txn)
    db.session.commit()
    return jsonify({'success': True})


@bp.route('/api/transactions/bulk', methods=['POST'])
def api_bulk():
    data = request.get_json()
    action = data.get('action')
    ids = [int(i) for i in data.get('ids', []) if str(i).isdigit()]

    if not ids:
        return jsonify({'error': 'No transaction IDs provided'}), 400

    transactions = Transaction.query.filter(Transaction.id.in_(ids)).all()

    if action == 'delete':
        for txn in transactions:
            db.session.delete(txn)
        db.session.commit()
        return jsonify({'success': True, 'count': len(transactions)})

    elif action == 'add_tag':
        tag_id = data.get('tag_id')
        tag = Tag.query.get(tag_id)
        if not tag:
            return jsonify({'error': 'Tag not found'}), 404
        for txn in transactions:
            if tag not in txn.tags:
                txn.tags.append(tag)
        db.session.commit()
        return jsonify({'success': True, 'count': len(transactions)})

    elif action == 'remove_tag':
        tag_id = data.get('tag_id')
        for txn in transactions:
            txn.tags = [t for t in txn.tags if t.id != int(tag_id)]
        db.session.commit()
        return jsonify({'success': True, 'count': len(transactions)})

    elif action == 'set_type':
        new_type = data.get('type')
        if new_type not in TRANSACTION_TYPES:
            return jsonify({'error': 'Invalid type'}), 400
        for txn in transactions:
            txn.type = new_type
        db.session.commit()
        return jsonify({'success': True, 'count': len(transactions)})

    elif action == 'set_account':
        account_id = data.get('account_id')
        account = Account.query.get(account_id)
        if not account:
            return jsonify({'error': 'Account not found'}), 404
        for txn in transactions:
            txn.account_id = account_id
        db.session.commit()
        return jsonify({'success': True, 'count': len(transactions)})

    return jsonify({'error': f'Unknown action: {action}'}), 400


def _validate_transaction_data(data: dict) -> list:
    errors = []
    if not data.get('amount'):
        errors.append('amount is required')
    else:
        try:
            float(data['amount'])
        except (ValueError, TypeError):
            errors.append('amount must be a number')

    if not data.get('date'):
        errors.append('date is required')

    if not data.get('account_id'):
        errors.append('account_id is required')
    else:
        if not Account.query.get(int(data['account_id'])):
            errors.append('account not found')

    if not data.get('type'):
        errors.append('type is required')
    elif data['type'] not in TRANSACTION_TYPES:
        errors.append(f'type must be one of: {", ".join(TRANSACTION_TYPES)}')

    return errors
