import os
from flask import Flask, render_template, render_template_string, redirect, url_for, request, flash, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, UserMixin, login_user,
    login_required, logout_user, current_user
)
from datetime import datetime
from jinja2 import exceptions as jinja_exceptions
from typing import Optional, cast
app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET', 'секрет')

# Prefer DATABASE_URL from environment (Postgres via pgAdmin). Fallback to local sqlite.
db_url = os.getenv('DATABASE_URL')
if db_url:
    app.config['SQLALCHEMY_DATABASE_URI'] = db_url
else:
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'

db = SQLAlchemy(app)

login_manager = LoginManager()
login_manager.login_view = cast(Optional[str], 'login')
login_manager.init_app(app)


def safe_render(template_name: str, **context):
    """Попытаться отрисовать шаблон; если его нет — вернуть простой HTML-результат.

    Это позволяет приложению работать даже если набор шаблонов неполон.
    """
    try:
        return render_template(template_name, **context)
    except jinja_exceptions.TemplateNotFound:
        # Навигация для переключения таблиц
        nav = ("<p>Переключиться: "
               "<a href=\"/data?table=clients\">Клиенты</a> | "
               "<a href=\"/data?table=orders\">Заказы</a></p>")

        if 'clients' in context:
            clients = context.get('clients') or []
            if not clients:
                body = f"{nav}<h2>Клиенты</h2><p>Клиентов не найдено.</p>"
                return render_template_string(body)
            rows = "\n".join(
                f"<tr><td>{c.id}</td><td>{c.username}</td><td>{c.role}</td>"
                f"<td><a href='/clients/{c.id}'>Просмотр</a> | "
                f"<a href='/clients/{c.id}/edit'>Ред.</a></td></tr>" for c in clients)
            body = (f"{nav}<h2>Клиенты</h2>"
                    f"<table class='table'><thead><tr><th>ID</th><th>Имя</th><th>Роль</th><th>Действия</th></tr></thead>"
                    f"<tbody>{rows}</tbody></table>")
            return render_template_string(body)

        if 'orders' in context:
            orders = context.get('orders') or []
            if not orders:
                body = f"{nav}<h2>Заказы</h2><p>Заказов не найдено.</p>"
                return render_template_string(body)
            rows = "\n".join(
                f"<tr><td>{o.id}</td><td>{o.product}</td><td>{o.quantity}</td>"
                f"<td><a href='/orders/{o.id}'>Просмотр</a> | "
                f"<a href='/orders/{o.id}/edit'>Ред.</a></td></tr>" for o in orders)
            body = (f"{nav}<h2>Заказы</h2>"
                    f"<table class='table'><thead><tr><th>ID</th><th>Товар</th><th>Кол-во</th><th>Действия</th></tr></thead>"
                    f"<tbody>{rows}</tbody></table>")
            return render_template_string(body)

        # Общий fallback: перечислим контекст
        items = "<br>".join(f"<strong>{k}:</strong> {v}" for k, v in context.items())
        body = f"{nav}<h2>Страница (fallback)</h2><div>{items}</div>"
        return render_template_string(body)


# =========================
#        МОДЕЛИ
# =========================
class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)  # ФИО клиента
    password = db.Column(db.String(150), nullable=False)
    role = db.Column(db.String(10), nullable=False)   # 'admin' или 'user'
    orders = db.relationship('Order', backref='owner', lazy=True)


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


class Order(db.Model):
    __tablename__ = 'orders'
    id = db.Column(db.Integer, primary_key=True)
    product = db.Column(db.String(200), nullable=False)
    details = db.Column(db.Text, nullable=True)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)


# =========================
#     АВТОРИЗАЦИЯ (ЛОГИН)
# =========================
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        role = request.form.get('role', '').strip()

        if not username or not password or not role:
            flash('Пожалуйста, заполните логин, пароль и роль.', 'warning')
            return safe_render('login.html')

        user = User.query.filter_by(username=username, role=role).first()
        if user and user.password == password:
            login_user(user)
            return redirect(url_for('view_data', table='clients'))

        flash('Неверный логин, пароль или роль.', 'danger')

    return safe_render('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))


@app.route('/')
def dashboard():
    # Если пользователь уже залогинен — перенаправляем на просмотр данных.
    # Если нет — показываем окно входа (корень — страница логина).
    if current_user.is_authenticated:
        return redirect(url_for('view_data', table='clients'))
    return safe_render('login.html')


# =========================
#   РАБОТА С ДАННЫМИ (КЛИЕНТЫ / ЗАКАЗЫ)
# =========================
@app.route('/data')
@login_required
def view_data():
    """Choose between 'clients' and 'orders' via ?table=clients|orders"""
    table = request.args.get('table', 'clients')
    if table == 'clients':
        # show clients (users)
        if current_user.role == 'user':
            items = User.query.filter_by(id=current_user.id).all()
        else:
            items = User.query.order_by(User.username).all()
        return safe_render('clients.html', clients=items, show_admin_actions=(current_user.role == 'admin'))

    if table == 'orders':
        # attempt to show orders; if table not created yet, catch exception and show message
        try:
            if current_user.role == 'user':
                items = Order.query.filter_by(user_id=current_user.id).order_by(Order.created_at.desc()).all()
            else:
                items = Order.query.order_by(Order.created_at.desc()).all()
            return safe_render('orders.html', orders=items, show_admin_actions=(current_user.role == 'admin'))
        except Exception as e:
            msg = f"Orders table unavailable: {e}"
            flash('Таблица заказов пока отсутствует или недоступна.', 'warning')
            return safe_render('orders.html', orders=[], show_admin_actions=(current_user.role == 'admin'), error=msg)

    abort(404)


# CRUD для клиентов
@app.route('/clients/create', methods=['GET', 'POST'])
@login_required
def create_client():
    if current_user.role != 'admin':
        abort(403)
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        role = request.form.get('role', 'user').strip()
        if not username or not password:
            flash('Имя пользователя и пароль обязательны.', 'warning')
            return redirect(url_for('create_client'))
        if User.query.filter_by(username=username).first():
            flash('Пользователь с таким именем уже существует.', 'warning')
            return redirect(url_for('create_client'))
        user = User(username=username, password=password, role=role)
        db.session.add(user)
        db.session.commit()
        flash('Клиент создан.', 'success')
        return redirect(url_for('view_data', table='clients'))
    return safe_render('client_form.html', action='create')


@app.route('/clients/<int:client_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_client(client_id):
    if current_user.role != 'admin':
        abort(403)
    client = User.query.get_or_404(client_id)
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        role = request.form.get('role', '').strip() or client.role
        if not username or not password:
            flash('Имя пользователя и пароль обязательны.', 'warning')
            return redirect(url_for('edit_client', client_id=client_id))
        client.username = username
        client.password = password
        client.role = role
        db.session.commit()
        flash('Клиент успешно изменён.', 'success')
        return redirect(url_for('view_data', table='clients'))
    return safe_render('client_form.html', client=client)


@app.route('/clients/<int:client_id>/delete', methods=['POST'])
@login_required
def delete_client(client_id):
    if current_user.role != 'admin':
        abort(403)
    client = User.query.get_or_404(client_id)
    if client.username == 'admin' and client.role == 'admin':
        flash('Нельзя удалить администратора.', 'warning')
        return redirect(url_for('view_data', table='clients'))
    db.session.delete(client)
    db.session.commit()
    flash('Клиент удалён.', 'info')
    return redirect(url_for('view_data', table='clients'))


# CRUD для заказов
@app.route('/orders/create', methods=['GET', 'POST'])
@login_required
def create_order():
    if current_user.role != 'admin':
        abort(403)
    if request.method == 'POST':
        product = request.form.get('product', '').strip()
        details = request.form.get('details', '').strip()
        quantity = request.form.get('quantity', '1').strip()
        user_id = request.form.get('user_id', '').strip()
        if not product or not user_id:
            flash('Название товара и клиент обязательны.', 'warning')
            return redirect(url_for('create_order'))
        try:
            q = int(quantity)
            if q <= 0:
                raise ValueError()
        except Exception:
            flash('Количество должно быть положительным целым числом.', 'warning')
            return redirect(url_for('create_order'))
        user = User.query.get(int(user_id))
        if not user:
            flash('Клиент не найден.', 'warning')
            return redirect(url_for('create_order'))
        order = Order(product=product, details=details, quantity=q, user_id=user.id)
        db.session.add(order)
        db.session.commit()
        flash('Заказ создан.', 'success')
        return redirect(url_for('view_data', table='orders'))
    users = User.query.order_by(User.username).all()
    return safe_render('order_form.html', action='create', users=users)


@app.route('/orders/<int:order_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_order(order_id):
    if current_user.role != 'admin':
        abort(403)
    order = Order.query.get_or_404(order_id)
    if request.method == 'POST':
        product = request.form.get('product', '').strip()
        details = request.form.get('details', '').strip()
        quantity = request.form.get('quantity', '1').strip()
        try:
            q = int(quantity)
            if q <= 0:
                raise ValueError()
        except Exception:
            flash('Количество должно быть положительным целым числом.', 'warning')
            return redirect(url_for('edit_order', order_id=order_id))
        if not product:
            flash('Название товара обязательно.', 'warning')
            return redirect(url_for('edit_order', order_id=order_id))
        order.product = product
        order.details = details
        order.quantity = q
        db.session.commit()
        flash('Заказ изменён.', 'success')
        return redirect(url_for('view_data', table='orders'))
    return safe_render('order_form.html', order=order)


@app.route('/orders/<int:order_id>/delete', methods=['POST'])
@login_required
def delete_order(order_id):
    if current_user.role != 'admin':
        abort(403)
    order = Order.query.get_or_404(order_id)
    db.session.delete(order)
    db.session.commit()
    flash('Заказ удалён.', 'info')
    return redirect(url_for('view_data', table='orders'))


@app.route('/clients/<int:client_id>')
@login_required
def view_client(client_id):
    client = User.query.get_or_404(client_id)
    if current_user.role == 'user' and client.id != current_user.id:
        abort(403)
    return safe_render('client_view.html',
                       client=client,
                       show_admin_actions=(current_user.role == 'admin'))


@app.route('/orders/<int:order_id>')
@login_required
def view_order(order_id):
    order = Order.query.get_or_404(order_id)
    if current_user.role == 'user' and order.user_id != current_user.id:
        abort(403)
    return safe_render('order_view.html',
                       order=order,
                       show_admin_actions=(current_user.role == 'admin'))


@app.route('/change_password', methods=['GET', 'POST'])
@login_required
def change_password():
    if request.method == 'POST':
        current = request.form.get('current_password', '').strip()
        new = request.form.get('new_password', '').strip()
        confirm = request.form.get('confirm_password', '').strip()

        if not current or not new or not confirm:
            flash('Все поля обязательны.', 'warning')
            return redirect(url_for('change_password'))

        if current != current_user.password:
            flash('Неверный текущий пароль.', 'danger')
            return redirect(url_for('change_password'))

        if new != confirm:
            flash('Новый пароль и подтверждение не совпадают.', 'warning')
            return redirect(url_for('change_password'))

        current_user.password = new
        db.session.commit()
        flash('Пароль успешно изменён.', 'success')
        return redirect(url_for('dashboard'))

    return safe_render('change_password.html')


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        # Ensure default users exist (credentials requested by user)
        if not User.query.filter_by(username='admin', role='admin').first():
            db.session.add(User(username='admin', password='admin', role='admin'))
        if not User.query.filter_by(username='user', role='user').first():
            db.session.add(User(username='user', password='user123', role='user'))
        db.session.commit()
    app.run(debug=True)