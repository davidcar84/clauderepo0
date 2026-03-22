from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash
from app import db
from app.models import Account

bp = Blueprint('accounts', __name__)

ACCOUNT_TYPES = ['checking', 'savings', 'credit', 'investment']


@bp.route('/accounts')
def index():
    accounts = Account.query.order_by(Account.name).all()
    return render_template('accounts/index.html', accounts=accounts, account_types=ACCOUNT_TYPES)


# ── JSON API ──────────────────────────────────────────────────────────────────

@bp.route('/api/accounts', methods=['GET'])
def api_list():
    accounts = Account.query.order_by(Account.name).all()
    return jsonify([a.to_dict() for a in accounts])


@bp.route('/api/accounts', methods=['POST'])
def api_create():
    data = request.get_json()
    if not data or not data.get('name') or not data.get('type'):
        return jsonify({'error': 'name and type are required'}), 400
    if data['type'] not in ACCOUNT_TYPES:
        return jsonify({'error': f'type must be one of {ACCOUNT_TYPES}'}), 400

    account = Account(
        name=data['name'].strip(),
        type=data['type'],
        currency=data.get('currency', 'USD'),
        initial_balance=float(data.get('initial_balance', 0)),
        notes=data.get('notes', ''),
    )
    db.session.add(account)
    db.session.commit()
    return jsonify(account.to_dict()), 201


@bp.route('/api/accounts/<int:account_id>', methods=['PUT'])
def api_update(account_id):
    account = Account.query.get_or_404(account_id)
    data = request.get_json()
    if data.get('name'):
        account.name = data['name'].strip()
    if data.get('type'):
        if data['type'] not in ACCOUNT_TYPES:
            return jsonify({'error': f'type must be one of {ACCOUNT_TYPES}'}), 400
        account.type = data['type']
    if 'currency' in data:
        account.currency = data['currency']
    if 'initial_balance' in data:
        account.initial_balance = float(data['initial_balance'])
    if 'notes' in data:
        account.notes = data['notes']
    db.session.commit()
    return jsonify(account.to_dict())


@bp.route('/api/accounts/<int:account_id>', methods=['DELETE'])
def api_delete(account_id):
    account = Account.query.get_or_404(account_id)
    if account.transactions.count() > 0:
        return jsonify({'error': 'Cannot delete account with transactions. Delete transactions first.'}), 400
    db.session.delete(account)
    db.session.commit()
    return jsonify({'success': True})
