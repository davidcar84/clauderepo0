"""Phase 1 validation test suite."""
import json
from decimal import Decimal
from app import create_app, db
from app.models import Transaction, Rule, Tag, Account

app = create_app()
app.config['WTF_CSRF_ENABLED'] = False

all_passed = True

def check(label, condition):
    global all_passed
    if not condition:
        all_passed = False
    status = 'PASS' if condition else 'FAIL'
    print(f'  [{status}] {label}')
    return condition

print('=== Phase 1 Full Validation ===\n')

with app.test_client() as c:
    # Clean state — also clear association table to avoid UNIQUE violations on ID reuse
    with app.app_context():
        from sqlalchemy import text
        db.session.execute(text('DELETE FROM transaction_tags'))
        Transaction.query.delete()
        Rule.query.delete()
        Tag.query.filter(Tag.id > 8).delete()
        db.session.commit()

    # ── 1. CRUD ──────────────────────────────────────────────────────────────
    print('[1] Transaction CRUD')
    r = c.post('/api/transactions', json={
        'amount': '42.50', 'date': '2026-03-20', 'type': 'expense',
        'account_id': 1, 'notes': 'Lunch at restaurant', 'tag_ids': [2]
    })
    d = json.loads(r.data)
    check('Create returns 201', r.status_code == 201)
    check('Amount stored correctly', d['amount'] == 42.5)
    check('Explicit tag in response', len(d['tags']) == 1 and d['tags'][0]['name'] == 'Restaurants')
    txn1_id = d['id']

    r = c.get(f'/api/transactions/{txn1_id}')
    d = json.loads(r.data)
    check('GET returns correct data', r.status_code == 200 and d['notes'] == 'Lunch at restaurant')

    r = c.put(f'/api/transactions/{txn1_id}', json={'notes': 'Updated lunch', 'amount': 45.00})
    d = json.loads(r.data)
    check('PUT updates correctly', r.status_code == 200 and d['amount'] == 45.0)

    r = c.delete(f'/api/transactions/{txn1_id}')
    check('DELETE returns 200', r.status_code == 200)
    check('Transaction gone after delete', json.loads(c.get('/api/transactions').data)['total'] == 0)
    print()

    # ── 2. Tags ──────────────────────────────────────────────────────────────
    print('[2] Tags and nested hierarchy')
    r = c.post('/api/tags', json={'name': 'Fast Food', 'parent_id': 2, 'color': '#ff6b6b'})
    d = json.loads(r.data)
    ff_id = d['id']
    check('Nested tag depth=2', d['depth'] == 2)
    check('Full path correct', d['full_path'] == 'Food > Restaurants > Fast Food')

    r = c.post('/api/transactions', json={
        'amount': '10', 'date': '2026-03-22', 'type': 'expense',
        'account_id': 1, 'notes': 'Burger', 'tag_ids': [1, 2, ff_id]
    })
    d = json.loads(r.data)
    check('Many tags on one transaction', len(d['tag_ids']) == 3)
    txn2_id = d['id']

    r = c.get(f'/api/transactions?tag_ids={ff_id}')
    check('Filter by nested tag', json.loads(r.data)['total'] == 1)

    # Test tag update
    r = c.put(f'/api/tags/{ff_id}', json={'name': 'Fast Food Updated', 'color': '#ff0000'})
    d = json.loads(r.data)
    check('Tag update works', r.status_code == 200 and d['name'] == 'Fast Food Updated')
    print()

    # ── 3. Rules Engine ───────────────────────────────────────────────────────
    print('[3] Rules engine auto-triggers')
    r = c.post('/api/rules', json={
        'name': 'Coffee Rule', 'priority': 0,
        'conditions': [{'type': 'text_contains', 'value': 'coffee'}],
        'actions': [{'type': 'add_tag', 'tag_id': 1}, {'type': 'mark_recurring'}],
        'is_active': True,
    })
    check('Rule created', r.status_code == 201)

    r = c.post('/api/transactions', json={
        'amount': '5', 'date': '2026-03-22', 'type': 'expense',
        'account_id': 1, 'notes': 'Morning coffee run'
    })
    d = json.loads(r.data)
    check('text_contains rule: tag auto-added', any(t['name'] == 'Food' for t in d['tags']))
    check('text_contains rule: is_recurring set', d['is_recurring'])
    coffee_txn_id = d['id']

    r = c.post('/api/transactions', json={
        'amount': '200', 'date': '2026-03-22', 'type': 'income',
        'account_id': 1, 'notes': 'Paycheck deposit'
    })
    d = json.loads(r.data)
    check('Non-matching: no auto-tags', len(d['tags']) == 0)
    check('Non-matching: not recurring', not d['is_recurring'])

    # Amount threshold rule
    r = c.post('/api/rules', json={
        'name': 'Big Purchase Rule', 'priority': 1,
        'conditions': [{'type': 'amount_gt', 'value': '500'}],
        'actions': [{'type': 'add_tag', 'tag_id': 5}],
        'is_active': True,
    })
    r = c.post('/api/transactions', json={
        'amount': '1500', 'date': '2026-03-22', 'type': 'expense',
        'account_id': 1, 'notes': 'Rent payment'
    })
    d = json.loads(r.data)
    check('amount_gt rule triggered', any(t['name'] == 'Housing' for t in d['tags']))
    rent_txn_id = d['id']
    print()

    # ── 4. Filtering ─────────────────────────────────────────────────────────
    print('[4] Filtering accuracy')
    all_data = json.loads(c.get('/api/transactions').data)
    total = all_data['total']
    check('Total count is 4', total == 4)

    r = c.get('/api/transactions?type=expense')
    check('Filter by type=expense', json.loads(r.data)['total'] == 3)

    r = c.get('/api/transactions?q=coffee')
    check('Text search', json.loads(r.data)['total'] == 1)

    r = c.get('/api/transactions?amount_min=1000')
    check('Amount_min filter', json.loads(r.data)['total'] == 1)

    r = c.get('/api/transactions?date_from=2026-03-22&date_to=2026-03-22')
    check('Date range filter (all 4 on same date)', json.loads(r.data)['total'] == 4)

    r = c.get('/api/transactions?tag_ids=1')  # Food
    check('Filter by tag_id=Food', json.loads(r.data)['total'] >= 1)
    print()

    # ── 5. Bulk Operations ────────────────────────────────────────────────────
    print('[5] Bulk operations')
    all_ids = [i['id'] for i in all_data['items']]
    r = c.post('/api/transactions/bulk', json={
        'action': 'add_tag', 'ids': all_ids, 'tag_id': 4
    })
    d = json.loads(r.data)
    check('Bulk add_tag', r.status_code == 200 and d['count'] == len(all_ids))

    r = c.post('/api/transactions/bulk', json={
        'action': 'set_type', 'ids': [coffee_txn_id], 'type': 'refund'
    })
    check('Bulk set_type', r.status_code == 200)

    r = c.post('/api/transactions/bulk', json={'action': 'delete', 'ids': [rent_txn_id]})
    check('Bulk delete', r.status_code == 200)
    check('Item gone after bulk delete', json.loads(c.get('/api/transactions').data)['total'] == 3)
    print()

    # ── 6. Rules CRUD and Reorder ─────────────────────────────────────────────
    print('[6] Rules management')
    rules = json.loads(c.get('/api/rules').data)
    check('List rules returns 2', len(rules) == 2)

    r1_id, r2_id = rules[0]['id'], rules[1]['id']
    r = c.post('/api/rules/reorder', json={'ids': [r2_id, r1_id]})
    check('Reorder works', r.status_code == 200)
    after = json.loads(c.get('/api/rules').data)
    check('Order changed', after[0]['id'] == r2_id)

    r = c.put(f'/api/rules/{r1_id}', json={'is_active': False})
    check('Disable rule', not json.loads(r.data)['is_active'])

    r = c.delete(f'/api/rules/{r2_id}')
    check('Delete rule', r.status_code == 200)
    print()

    # ── 7. Account balance ────────────────────────────────────────────────────
    print('[7] Account balance')
    with app.app_context():
        acc = Account.query.first()
        bal = acc.balance
        check('Balance is Decimal', isinstance(bal, Decimal))
        print(f'  Balance: {acc.currency} {bal}')

    # ── 8. All UI pages load ──────────────────────────────────────────────────
    print('\n[8] UI pages')
    for page in ['/transactions', '/tags', '/rules', '/accounts']:
        r = c.get(page)
        check(f'{page} returns 200', r.status_code == 200)

print()
print('=' * 40)
if all_passed:
    print('ALL PHASE 1 CRITERIA: PASSED')
else:
    print('SOME TESTS FAILED')
print('=' * 40)
