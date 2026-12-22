import os
import secrets

from dotenv import load_dotenv
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

db = SQLAlchemy()
login_manager = LoginManager()
# CSRF-Schutz für alle POST-Formulare (Token über {{ csrf_token() }} in den Templates)
csrf = CSRFProtect()


def _resolve_secret_key(app):
    """
    Liest den SECRET_KEY aus der Umgebung.
    In Produktion (MONEYMATES_ENV=production) ist ein gesetzter Schlüssel Pflicht.
    Sonst wird ein zufälliger Schlüssel pro Prozess erzeugt – niemals ein fester Standardwert.
    """
    key = os.environ.get('SECRET_KEY', '').strip()
    if key:
        return key
    if os.environ.get('MONEYMATES_ENV', 'development').strip().lower() == 'production':
        raise RuntimeError('SECRET_KEY muss in Produktion gesetzt sein (siehe local.env.template).')
    app.logger.warning(
        'SECRET_KEY ist nicht gesetzt – es wird ein zufälliger Schlüssel verwendet. '
        'Anmeldungen gehen beim Neustart verloren.'
    )
    return secrets.token_hex(32)


def create_app(test_config=None):
    load_dotenv()

    app = Flask(__name__, instance_relative_config=True)
    app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///moneymates.db')
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    if test_config:
        app.config.update(test_config)
    if not app.config.get('SECRET_KEY'):
        app.config['SECRET_KEY'] = _resolve_secret_key(app)

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Bitte melde dich an, um diese Seite zu sehen.'
    login_manager.login_message_category = 'warning'

    from app.routes.auth import auth_bp
    from app.routes.groups import groups_bp
    from app.routes.expenses import expenses_bp
    from app.routes.currency import currency_bp
    from app.routes.analytics import analytics_bp
    from app.routes.receipts import receipts_bp
    from app.ui import ui_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(groups_bp)
    app.register_blueprint(expenses_bp)
    app.register_blueprint(currency_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(receipts_bp)
    app.register_blueprint(ui_bp)

    from app.upgrades import register_cli
    register_cli(app)
    from app.demo_data import register_cli as register_demo_cli
    register_demo_cli(app)

    return app
