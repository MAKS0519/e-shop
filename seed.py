from flask import Blueprint, render_template, jsonify, request, session, redirect, url_for, flash
from models import Category, Product, CartItem, Order, OrderItem, AuctionItem, Bid, User
from database import db
from datetime import datetime
from functools import wraps

main_bp = Blueprint('main', __name__)

# ══════════════════════════════════════════════════════════════════════════════
#  ДЕКОРАТОРИ ЗАХИСТУ
# ══════════════════════════════════════════════════════════════════════════════

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Спочатку увійдіть в акаунт.', 'warning')
            return redirect(url_for('main.login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Спочатку увійдіть в акаунт.', 'warning')
            return redirect(url_for('main.login'))
        if session.get('user_role') != 'admin':
            flash('Доступ заборонено. Тільки для адміністраторів.', 'danger')
            return redirect(url_for('main.index'))
        return f(*args, **kwargs)
    return decorated

# ══════════════════════════════════════════════════════════════════════════════
#  КОНТЕКСТ — поточний юзер у всіх шаблонах
# ══════════════════════════════════════════════════════════════════════════════

@main_bp.context_processor
def inject_current_user():
    user = None
    if 'user_id' in session:
        user = User.query.get(session['user_id'])
    return dict(current_user=user)

# ══════════════════════════════════════════════════════════════════════════════
#  AUTH — РЕЄСТРАЦІЯ / ВХІД / ВИХІД
# ══════════════════════════════════════════════════════════════════════════════

@main_bp.route('/register', methods=['GET', 'POST'])
def register():
    if 'user_id' in session:
        return redirect(url_for('main.index'))

    categories = Category.query.all()
    error = None

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email    = request.form.get('email', '').strip()
        password = request.form.get('password', '').strip()
        confirm  = request.form.get('confirm', '').strip()

        if not all([username, email, password, confirm]):
            error = 'Заповніть усі поля.'
        elif password != confirm:
            error = 'Паролі не збігаються.'
        elif len(password) < 6:
            error = 'Пароль повинен містити щонайменше 6 символів.'
        elif User.query.filter_by(username=username).first():
            error = 'Це ім\'я вже зайнято.'
        elif User.query.filter_by(email=email).first():
            error = 'Цей email вже зареєстрований.'
        else:
            user = User(username=username, email=email, role='buyer')
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            session['user_id']   = user.id
            session['user_role'] = user.role
            session['username']  = user.username
            flash(f'Ласкаво просимо, {user.username}! 🎉', 'success')
            return redirect(url_for('main.index'))

    return render_template('register.html', categories=categories, error=error)


@main_bp.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('main.index'))

    categories = Category.query.all()
    error = None
    # ?next=... — куди повернутись після логіну
    next_url = request.args.get('next', '')

    if request.method == 'POST':
        login_input = request.form.get('login', '').strip()
        password    = request.form.get('password', '').strip()
        next_url    = request.form.get('next_url', '')

        user = (User.query.filter_by(username=login_input).first() or
                User.query.filter_by(email=login_input).first())

        if not user or not user.check_password(password):
            error = 'Невірний логін або пароль.'
        else:
            session['user_id']   = user.id
            session['user_role'] = user.role
            session['username']  = user.username
            flash(f'З поверненням, {user.username}! 👋', 'success')
            if next_url:
                return redirect(next_url)
            if user.role == 'admin':
                return redirect(url_for('main.admin_orders'))
            return redirect(url_for('main.index'))

    return render_template('login.html', categories=categories, error=error, next_url=next_url)


@main_bp.route('/logout')
def logout():
    session.clear()
    flash('Ви вийшли з акаунту.', 'info')
    return redirect(url_for('main.index'))

# ══════════════════════════════════════════════════════════════════════════════
#  ГОЛОВНА
# ══════════════════════════════════════════════════════════════════════════════

@main_bp.route('/')
def index():
    categories = Category.query.all()
    products = Product.query.all()
    return render_template('index.html', categories=categories, products=products)

@main_bp.route('/product/<int:product_id>')
def product_detail(product_id):
    product = Product.query.get_or_404(product_id)
    categories = Category.query.all()
    return render_template('products.html', product=product, categories=categories)

@main_bp.route('/category/<int:category_id>')
def category_detail(category_id):
    category = Category.query.get_or_404(category_id)
    categories = Category.query.all()
    products = category.products
    return render_template('index.html', category=category, categories=categories, products=products)

# ══════════════════════════════════════════════════════════════════════════════
#  КОШИК
# ══════════════════════════════════════════════════════════════════════════════

@main_bp.route('/add-to-cart/<int:product_id>', methods=['POST'])
def add_to_cart(product_id):
    product = Product.query.get_or_404(product_id)
    if 'cart' not in session:
        session['cart'] = {}
    cart = session['cart']
    p_id_str = str(product_id)
    current_quantity = cart.get(p_id_str, 0)
    if current_quantity < product.stock:
        cart[p_id_str] = current_quantity + 1
        session.modified = True
        total_count = sum(cart.values())
        return jsonify({'success': True, 'total_count': total_count})
    return jsonify({'success': False, 'message': 'Цього товару більше немає на складі!'}), 400

@main_bp.route('/cart')
def view_cart():
    categories = Category.query.all()
    cart = session.get('cart', {})
    cart_items = []
    total_price = 0
    for product_id_str, quantity in cart.items():
        product = Product.query.get(int(product_id_str))
        if product:
            item_total = product.price * quantity
            total_price += item_total
            cart_items.append({'product': product, 'quantity': quantity, 'total': item_total})
    return render_template('cart.html', categories=categories, cart_items=cart_items, total_price=total_price)

@main_bp.route('/update-cart/<int:product_id>', methods=['POST'])
def update_cart(product_id):
    data = request.get_json()
    action = data.get('action')
    cart = session.get('cart', {})
    p_id_str = str(product_id)
    if p_id_str in cart:
        if action == 'remove' or (action == 'decrease' and cart[p_id_str] <= 1):
            del cart[p_id_str]
        elif action == 'decrease':
            cart[p_id_str] -= 1
        session['cart'] = cart
        session.modified = True
        return jsonify({'success': True})
    return jsonify({'success': False}), 400

# ══════════════════════════════════════════════════════════════════════════════
#  ОФОРМЛЕННЯ ЗАМОВЛЕННЯ
# ══════════════════════════════════════════════════════════════════════════════

DELIVERY_LABELS = {
    'nova_poshta': 'Нова Пошта',
    'ukrposhta':   'Укрпошта',
    'meest':       'Meest Express',
    'dhl':         'DHL',
    'fedex':       'FedEx',
    'ups':         'UPS',
    'self':        'Самовивіз',
}

@main_bp.route('/checkout', methods=['GET'])
def checkout_page():
    categories = Category.query.all()
    cart = session.get('cart', {})
    if not cart:
        return redirect('/')
    cart_items = []
    total_price = 0
    for product_id_str, quantity in cart.items():
        product = Product.query.get(int(product_id_str))
        if product:
            item_total = product.price * quantity
            total_price += item_total
            cart_items.append({'product': product, 'quantity': quantity, 'total': item_total})
    return render_template('checkout.html', categories=categories,
                           cart_items=cart_items, total_price=total_price)

@main_bp.route('/checkout', methods=['POST'])
def checkout():
    data = request.get_json() or {}
    cart = session.get('cart', {})
    if not cart:
        return jsonify({'success': False, 'message': 'Кошик порожній'}), 400

    full_name = data.get('fullName', '').strip()
    phone     = data.get('phone', '').strip()
    city      = data.get('city', '').strip()
    delivery  = data.get('delivery', '').strip()

    if not all([full_name, phone, city, delivery]):
        return jsonify({'success': False, 'message': 'Заповніть усі поля'}), 400

    total_price = 0
    order_items_data = []
    for product_id_str, quantity in cart.items():
        product = Product.query.get(int(product_id_str))
        if product:
            item_total = product.price * quantity
            total_price += item_total
            order_items_data.append({
                'product': product,
                'quantity': quantity,
                'price': product.price
            })

    order = Order(
        full_name=full_name,
        phone=phone,
        city=city,
        delivery=delivery,
        total_price=total_price,
    )
    db.session.add(order)
    db.session.flush()

    for item in order_items_data:
        oi = OrderItem(
            order_id=order.id,
            product_id=item['product'].id,
            product_name=item['product'].name,
            price=item['price'],
            quantity=item['quantity'],
        )
        db.session.add(oi)

    db.session.commit()
    session['cart'] = {}
    session.modified = True
    return jsonify({'success': True})

# ══════════════════════════════════════════════════════════════════════════════
#  АДМІН — ЗАМОВЛЕННЯ (тільки для адміна)
# ══════════════════════════════════════════════════════════════════════════════

@main_bp.route('/admin/orders')
@admin_required
def admin_orders():
    orders = Order.query.order_by(Order.created_at.desc()).all()
    categories = Category.query.all()
    return render_template('admin_orders.html', orders=orders,
                           categories=categories, delivery_labels=DELIVERY_LABELS)

# ══════════════════════════════════════════════════════════════════════════════
#  АУКЦІОН
# ══════════════════════════════════════════════════════════════════════════════

@main_bp.route('/auction')
def auction():
    categories = Category.query.all()
    items = AuctionItem.query.order_by(AuctionItem.ends_at).all()
    now = datetime.utcnow()
    return render_template('auction.html', categories=categories, items=items, now=now)

@main_bp.route('/auction/<int:item_id>')
def auction_detail(item_id):
    item = AuctionItem.query.get_or_404(item_id)
    categories = Category.query.all()
    bids = Bid.query.filter_by(auction_item_id=item_id).order_by(Bid.created_at.desc()).limit(20).all()
    now = datetime.utcnow()
    return render_template('auction_detail.html', item=item,
                           categories=categories, bids=bids, now=now)

@main_bp.route('/auction/<int:item_id>/bid', methods=['POST'])
def place_bid(item_id):
    item = AuctionItem.query.get_or_404(item_id)
    now = datetime.utcnow()
    if item.ends_at <= now:
        return jsonify({'success': False, 'message': 'Аукціон вже завершено'}), 400

    data = request.get_json() or {}
    bidder_name = data.get('bidder_name', '').strip()
    try:
        amount = float(data.get('amount', 0))
    except (ValueError, TypeError):
        return jsonify({'success': False, 'message': 'Невірна сума'}), 400

    min_bid = item.current_price + item.min_step
    if not bidder_name:
        return jsonify({'success': False, 'message': 'Вкажіть ваше ім\'я'}), 400
    if amount < min_bid:
        return jsonify({'success': False, 'message': f'Ставка повинна бути не менше {min_bid:.0f} грн'}), 400

    bid = Bid(auction_item_id=item_id, bidder_name=bidder_name, amount=amount)
    item.current_price = amount
    db.session.add(bid)
    db.session.commit()
    return jsonify({'success': True, 'current_price': item.current_price})
