from flask import Blueprint, request, jsonify, render_template
from app import db
from app.models import Tag

bp = Blueprint('tags', __name__)


def _build_tree(all_tags: list, parent_id=None, level=0) -> list:
    """Recursively build a hierarchical tree structure."""
    result = []
    for tag in all_tags:
        if tag.parent_id == parent_id:
            result.append({
                'tag': tag,
                'level': level,
                'children': _build_tree(all_tags, tag.id, level + 1),
            })
    return result


def _flatten_tree(tree: list) -> list:
    """Flatten a tree into ordered list with level info, depth-first."""
    result = []
    for node in tree:
        result.append({'tag': node['tag'], 'level': node['level']})
        result.extend(_flatten_tree(node['children']))
    return result


def get_flat_tags():
    """Return all tags as an ordered flat list with depth info, for use in selects."""
    all_tags = Tag.query.all()
    tree = _build_tree(all_tags)
    return _flatten_tree(tree)


@bp.route('/tags')
def index():
    all_tags = Tag.query.all()
    tree = _build_tree(all_tags)
    flat = _flatten_tree(tree)
    return render_template('tags/index.html', tree=tree, flat=flat)


# ── JSON API ──────────────────────────────────────────────────────────────────

@bp.route('/api/tags', methods=['GET'])
def api_list():
    all_tags = Tag.query.all()
    tree = _build_tree(all_tags)
    flat = _flatten_tree(tree)
    return jsonify([
        {**item['tag'].to_dict(), 'level': item['level']}
        for item in flat
    ])


@bp.route('/api/tags', methods=['POST'])
def api_create():
    data = request.get_json()
    if not data or not data.get('name'):
        return jsonify({'error': 'name is required'}), 400

    parent_id = data.get('parent_id')
    if parent_id:
        if not Tag.query.get(parent_id):
            return jsonify({'error': 'parent tag not found'}), 404

    tag = Tag(
        name=data['name'].strip(),
        parent_id=parent_id or None,
        color=data.get('color', '#6366f1'),
    )
    db.session.add(tag)
    db.session.commit()
    return jsonify({**tag.to_dict(), 'level': tag.depth}), 201


@bp.route('/api/tags/<int:tag_id>', methods=['PUT'])
def api_update(tag_id):
    tag = Tag.query.get_or_404(tag_id)
    data = request.get_json()

    if data.get('name'):
        tag.name = data['name'].strip()
    if 'parent_id' in data:
        new_parent_id = data['parent_id']
        if new_parent_id and new_parent_id == tag_id:
            return jsonify({'error': 'Tag cannot be its own parent'}), 400
        tag.parent_id = new_parent_id or None
    if 'color' in data:
        tag.color = data['color']

    db.session.commit()
    return jsonify({**tag.to_dict(), 'level': tag.depth})


@bp.route('/api/tags/<int:tag_id>', methods=['DELETE'])
def api_delete(tag_id):
    tag = Tag.query.get_or_404(tag_id)

    # Re-parent children to this tag's parent
    for child in tag.children:
        child.parent_id = tag.parent_id

    db.session.delete(tag)
    db.session.commit()
    return jsonify({'success': True})
