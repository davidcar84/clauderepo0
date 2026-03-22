from flask import Blueprint, request, jsonify, render_template
from app import db
from app.models import Rule, Transaction, Account, TRANSACTION_TYPES
from app.services.rules_engine import apply_rules
from app.routes.tags import get_flat_tags

bp = Blueprint('rules', __name__)


@bp.route('/rules')
def index():
    rules = Rule.query.order_by(Rule.priority, Rule.id).all()
    accounts = Account.query.order_by(Account.name).all()
    flat_tags = get_flat_tags()
    return render_template('rules/index.html', rules=rules,
                           accounts=accounts, flat_tags=flat_tags,
                           transaction_types=TRANSACTION_TYPES)


# ── JSON API ──────────────────────────────────────────────────────────────────

@bp.route('/api/rules', methods=['GET'])
def api_list():
    rules = Rule.query.order_by(Rule.priority, Rule.id).all()
    return jsonify([r.to_dict() for r in rules])


@bp.route('/api/rules', methods=['POST'])
def api_create():
    data = request.get_json()
    if not data or not data.get('name'):
        return jsonify({'error': 'name is required'}), 400
    if not data.get('conditions'):
        return jsonify({'error': 'at least one condition is required'}), 400
    if not data.get('actions'):
        return jsonify({'error': 'at least one action is required'}), 400

    # Auto-assign priority as max+1
    max_rule = Rule.query.order_by(Rule.priority.desc()).first()
    next_priority = (max_rule.priority + 1) if max_rule else 0

    rule = Rule(
        name=data['name'].strip(),
        priority=data.get('priority', next_priority),
        conditions=data['conditions'],
        actions=data['actions'],
        is_active=data.get('is_active', True),
    )
    db.session.add(rule)
    db.session.commit()
    return jsonify(rule.to_dict()), 201


@bp.route('/api/rules/<int:rule_id>', methods=['PUT'])
def api_update(rule_id):
    rule = Rule.query.get_or_404(rule_id)
    data = request.get_json()

    if data.get('name'):
        rule.name = data['name'].strip()
    if 'conditions' in data:
        rule.conditions = data['conditions']
    if 'actions' in data:
        rule.actions = data['actions']
    if 'is_active' in data:
        rule.is_active = bool(data['is_active'])
    if 'priority' in data:
        rule.priority = int(data['priority'])

    db.session.commit()
    return jsonify(rule.to_dict())


@bp.route('/api/rules/<int:rule_id>', methods=['DELETE'])
def api_delete(rule_id):
    rule = Rule.query.get_or_404(rule_id)
    db.session.delete(rule)
    db.session.commit()
    return jsonify({'success': True})


@bp.route('/api/rules/reorder', methods=['POST'])
def api_reorder():
    """Accepts ordered list of rule IDs and reassigns priority."""
    data = request.get_json()
    ids = data.get('ids', [])
    for idx, rule_id in enumerate(ids):
        rule = Rule.query.get(rule_id)
        if rule:
            rule.priority = idx
    db.session.commit()
    return jsonify({'success': True})


@bp.route('/api/rules/test', methods=['POST'])
def api_test():
    """Test rules against a sample transaction (without persisting)."""
    data = request.get_json()
    txn_id = data.get('transaction_id')
    if txn_id:
        txn = Transaction.query.get_or_404(txn_id)
    else:
        return jsonify({'error': 'transaction_id required'}), 400

    rules = Rule.query.order_by(Rule.priority).all()
    matched = apply_rules(txn, rules)
    return jsonify({'matched_rules': matched})
