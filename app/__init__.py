from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import event
from sqlalchemy.engine import Engine
import sqlite3

db = SQLAlchemy()
migrate = Migrate()
csrf = CSRFProtect()


@event.listens_for(Engine, 'connect')
def _set_sqlite_pragma(dbapi_connection, _connection_record):
    """Enable FK constraints + cascade in SQLite on every new connection."""
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute('PRAGMA foreign_keys=ON')
        cursor.close()


def create_app(config_name='default'):
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

    from config import config as config_map

    app = Flask(__name__)
    app.config.from_object(config_map[config_name])

    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)

    from app.routes import transactions, tags, rules, accounts
    app.register_blueprint(transactions.bp)
    app.register_blueprint(tags.bp)
    app.register_blueprint(rules.bp)
    app.register_blueprint(accounts.bp)

    with app.app_context():
        db.create_all()
        _seed_defaults()

    return app


def _seed_defaults():
    """Create default account and starter tags if DB is empty."""
    from app.models import Account, Tag

    if Account.query.count() == 0:
        db.session.add(Account(name='Cash', type='checking', currency='USD', initial_balance=0))
        db.session.commit()

    if Tag.query.count() == 0:
        seed_tags = [
            # (name, parent_name, color)
            ('Food', None, '#f59e0b'),
            ('Restaurants', 'Food', '#f97316'),
            ('Groceries', 'Food', '#84cc16'),
            ('Transport', None, '#3b82f6'),
            ('Housing', None, '#8b5cf6'),
            ('Entertainment', None, '#ec4899'),
            ('Health', None, '#10b981'),
            ('Income', None, '#22c55e'),
        ]
        tag_map = {}
        for name, parent_name, color in seed_tags:
            parent_id = tag_map.get(parent_name)
            tag = Tag(name=name, parent_id=parent_id, color=color)
            db.session.add(tag)
            db.session.flush()
            tag_map[name] = tag.id
        db.session.commit()
