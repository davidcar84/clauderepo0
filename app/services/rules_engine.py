"""
Rules Engine — evaluates rules against transactions and applies actions.

Condition types:
  text_contains   → field (notes) contains value string
  amount_gt       → |amount| > value
  amount_lt       → |amount| < value
  amount_between  → min <= |amount| <= max
  account_is      → account_id == value
  type_is         → transaction type == value

Action types:
  add_tag         → append tag_id to transaction.tags
  remove_tag      → remove tag_id from transaction.tags
  mark_recurring  → set is_recurring = True
  set_type        → set transaction.type = value
"""
from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models import Transaction, Rule


def _evaluate_condition(transaction: 'Transaction', condition: dict) -> bool:
    ctype = condition.get('type', '')
    amount = float(transaction.amount)

    if ctype == 'text_contains':
        field_val = (transaction.notes or '').lower()
        return condition.get('value', '').lower() in field_val

    if ctype == 'amount_gt':
        return amount > float(condition.get('value', 0))

    if ctype == 'amount_lt':
        return amount < float(condition.get('value', 0))

    if ctype == 'amount_between':
        return float(condition.get('min', 0)) <= amount <= float(condition.get('max', 0))

    if ctype == 'account_is':
        return str(transaction.account_id) == str(condition.get('value', ''))

    if ctype == 'type_is':
        return transaction.type == condition.get('value', '')

    return False


def _evaluate_conditions(transaction: 'Transaction', conditions: list) -> bool:
    """All conditions must pass (AND logic)."""
    if not conditions:
        return False
    return all(_evaluate_condition(transaction, c) for c in conditions)


def _apply_action(transaction: 'Transaction', action: dict) -> None:
    from app.models import Tag

    atype = action.get('type', '')

    if atype == 'add_tag':
        tag_id = action.get('tag_id')
        if tag_id:
            tag = Tag.query.get(tag_id)
            if tag and tag not in transaction.tags:
                transaction.tags.append(tag)

    elif atype == 'remove_tag':
        tag_id = action.get('tag_id')
        if tag_id:
            transaction.tags = [t for t in transaction.tags if t.id != int(tag_id)]

    elif atype == 'mark_recurring':
        transaction.is_recurring = True

    elif atype == 'set_type':
        value = action.get('value', '')
        from app.models import TRANSACTION_TYPES
        if value in TRANSACTION_TYPES:
            transaction.type = value


def apply_rules(transaction: 'Transaction', rules: list['Rule']) -> list[str]:
    """
    Apply all active rules (sorted by priority asc) to the transaction.
    Returns list of rule names that matched.
    """
    matched = []
    sorted_rules = sorted(
        (r for r in rules if r.is_active),
        key=lambda r: r.priority
    )
    for rule in sorted_rules:
        if _evaluate_conditions(transaction, rule.conditions):
            for action in rule.actions:
                _apply_action(transaction, action)
            matched.append(rule.name)
    return matched


def apply_all_rules(transaction: 'Transaction') -> list[str]:
    """Convenience wrapper that fetches all active rules from DB."""
    from app.models import Rule
    rules = Rule.query.filter_by(is_active=True).order_by(Rule.priority).all()
    return apply_rules(transaction, rules)
