from flask import Blueprint, current_app, render_template, redirect, url_for, request, flash
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from app import db
from app.models import User

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('groups.dashboard'))
    return render_template('index.html')


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('groups.dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        password2 = request.form.get('password2', '')

        if not username or not email or not password:
            flash('Bitte alle Felder ausfüllen.', 'danger')
            return render_template('auth/register.html')

        if password != password2:
            flash('Die Passwörter stimmen nicht überein.', 'danger')
            return render_template('auth/register.html')

        if len(password) < 6:
            flash('Das Passwort muss mindestens 6 Zeichen lang sein.', 'danger')
            return render_template('auth/register.html')

        if User.query.filter_by(username=username).first():
            flash('Dieser Benutzername ist bereits vergeben.', 'danger')
            return render_template('auth/register.html')

        if User.query.filter_by(email=email).first():
            flash('Diese E-Mail-Adresse ist bereits registriert.', 'danger')
            return render_template('auth/register.html')

        user = User(
            username=username,
            email=email,
            password=current_app.config.get('HASH_PASSWORD', generate_password_hash)(password)
        )
        db.session.add(user)
        db.session.commit()

        flash('Registrierung erfolgreich! Du kannst dich jetzt anmelden.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('auth/register.html')


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('groups.dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        user = User.query.filter_by(username=username).first()

        verify = current_app.config.get('VERIFY_PASSWORD', check_password_hash)
        if not user or not verify(user.password, password):
            flash('Benutzername oder Passwort falsch.', 'danger')
            return render_template('auth/login.html')

        login_user(user)
        next_page = request.args.get('next')
        if not next_page or not next_page.startswith('/') or next_page.startswith('//'):
            next_page = url_for('groups.dashboard')
        return redirect(next_page)

    return render_template('auth/login.html')


# Nur per POST (mit CSRF-Token), damit fremde Links/Bilder niemanden abmelden können
@auth_bp.route('/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    flash('Du wurdest abgemeldet.', 'info')
    return redirect(url_for('auth.index'))
