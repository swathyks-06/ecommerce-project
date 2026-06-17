from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

from config import Config
from models import db, User, Product, Cart, Order, OrderItem

# -------------------- APP SETUP --------------------

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Please log in to access this page.'


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# -------------------- HELPER FUNCTIONS --------------------

def get_cart_count():
    """Returns the number of items in the current user's cart (for navbar badge)."""
    if current_user.is_authenticated:
        items = Cart.query.filter_by(user_id=current_user.id).all()
        return sum(item.quantity for item in items)
    return 0


@app.context_processor
def inject_cart_count():
    """Makes cart_count available in all templates automatically."""
    return dict(cart_count=get_cart_count())


# -------------------- HOME / PRODUCT ROUTES --------------------

@app.route('/')
def index():
    search = request.args.get('search', '')
    category = request.args.get('category', '')

    query = Product.query

    if search:
        query = query.filter(Product.name.ilike(f'%{search}%'))

    if category:
        query = query.filter_by(category=category)

    products = query.all()
    categories = ['Electronics', 'Books', 'Clothing', 'Home']

    return render_template('index.html', products=products, categories=categories,
                            search=search, selected_category=category)


@app.route('/product/<int:product_id>')
def product_details(product_id):
    product = Product.query.get_or_404(product_id)
    return render_template('product_details.html', product=product)


# -------------------- AUTH ROUTES --------------------

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        if not name or not email or not password:
            flash('All fields are required.', 'danger')
            return redirect(url_for('register'))

        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            flash('Email already registered. Please log in.', 'warning')
            return redirect(url_for('login'))

        hashed_password = generate_password_hash(password)
        new_user = User(name=name, email=email, password=hashed_password)
        db.session.add(new_user)
        db.session.commit()

        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password, password):
            login_user(user)
            flash(f'Welcome back, {user.name}!', 'success')

            if user.is_admin:
                return redirect(url_for('admin'))
            return redirect(url_for('index'))
        else:
            flash('Invalid email or password.', 'danger')
            return redirect(url_for('login'))

    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))


@app.route('/dashboard')
@login_required
def dashboard():
    orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.order_date.desc()).all()
    return render_template('dashboard.html', orders=orders)


# -------------------- CART ROUTES --------------------

@app.route('/cart')
@login_required
def cart():
    cart_items = Cart.query.filter_by(user_id=current_user.id).all()
    total = sum(item.product.price * item.quantity for item in cart_items)
    return render_template('cart.html', cart_items=cart_items, total=total)


@app.route('/add_to_cart/<int:product_id>', methods=['POST'])
@login_required
def add_to_cart(product_id):
    product = Product.query.get_or_404(product_id)
    quantity = int(request.form.get('quantity', 1))

    existing_item = Cart.query.filter_by(user_id=current_user.id, product_id=product_id).first()

    if existing_item:
        existing_item.quantity += quantity
    else:
        new_item = Cart(user_id=current_user.id, product_id=product_id, quantity=quantity)
        db.session.add(new_item)

    db.session.commit()
    flash(f'{product.name} added to cart!', 'success')
    return redirect(url_for('product_details', product_id=product_id))


@app.route('/update_cart/<int:cart_id>', methods=['POST'])
@login_required
def update_cart(cart_id):
    cart_item = Cart.query.get_or_404(cart_id)

    if cart_item.user_id != current_user.id:
        flash('Unauthorized action.', 'danger')
        return redirect(url_for('cart'))

    quantity = int(request.form.get('quantity', 1))

    if quantity <= 0:
        db.session.delete(cart_item)
    else:
        cart_item.quantity = quantity

    db.session.commit()
    return redirect(url_for('cart'))


@app.route('/remove_from_cart/<int:cart_id>')
@login_required
def remove_from_cart(cart_id):
    cart_item = Cart.query.get_or_404(cart_id)

    if cart_item.user_id != current_user.id:
        flash('Unauthorized action.', 'danger')
        return redirect(url_for('cart'))

    db.session.delete(cart_item)
    db.session.commit()
    flash('Item removed from cart.', 'info')
    return redirect(url_for('cart'))


# -------------------- CHECKOUT / ORDER ROUTES --------------------

@app.route('/checkout', methods=['GET', 'POST'])
@login_required
def checkout():
    cart_items = Cart.query.filter_by(user_id=current_user.id).all()

    if not cart_items:
        flash('Your cart is empty.', 'warning')
        return redirect(url_for('cart'))

    total = sum(item.product.price * item.quantity for item in cart_items)

    if request.method == 'POST':
        # Create the order
        new_order = Order(user_id=current_user.id, total_amount=total, order_date=datetime.utcnow())
        db.session.add(new_order)
        db.session.flush()  # Get new_order.id before commit

        # Move each cart item into order items
        for item in cart_items:
            order_item = OrderItem(
                order_id=new_order.id,
                product_id=item.product_id,
                quantity=item.quantity,
                price=item.product.price
            )
            db.session.add(order_item)
            db.session.delete(item)  # Clear cart item

        db.session.commit()
        flash('Order placed successfully!', 'success')
        return redirect(url_for('orders'))

    return render_template('checkout.html', cart_items=cart_items, total=total)


@app.route('/orders')
@login_required
def orders():
    user_orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.order_date.desc()).all()
    return render_template('orders.html', orders=user_orders)


# -------------------- JSON API ROUTES --------------------
# These endpoints return JSON instead of HTML pages, for use by
# external tools (Postman, mobile apps, other frontends, etc.)

def product_to_dict(product):
    return {
        'id': product.id,
        'name': product.name,
        'description': product.description,
        'price': product.price,
        'category': product.category,
        'image': product.image,
        'stock': product.stock
    }


def order_to_dict(order):
    return {
        'id': order.id,
        'user_id': order.user_id,
        'customer_name': order.user.name,
        'customer_email': order.user.email,
        'total_amount': order.total_amount,
        'order_date': order.order_date.strftime('%Y-%m-%d %H:%M:%S'),
        'status': order.status,
        'items': [
            {
                'product_id': item.product_id,
                'product_name': item.product.name,
                'quantity': item.quantity,
                'price': item.price
            } for item in order.items
        ]
    }


@app.route('/api/products', methods=['GET'])
def api_get_products():
    """Returns all products as JSON. Supports ?category= and ?search= query params."""
    search = request.args.get('search', '')
    category = request.args.get('category', '')

    query = Product.query
    if search:
        query = query.filter(Product.name.ilike(f'%{search}%'))
    if category:
        query = query.filter_by(category=category)

    products = query.all()
    return jsonify({
        'count': len(products),
        'products': [product_to_dict(p) for p in products]
    })


@app.route('/api/products/<int:product_id>', methods=['GET'])
def api_get_product(product_id):
    """Returns a single product as JSON."""
    product = Product.query.get(product_id)
    if not product:
        return jsonify({'error': 'Product not found'}), 404
    return jsonify(product_to_dict(product))


@app.route('/api/products', methods=['POST'])
@login_required
def api_create_product():
    """Creates a new product. Requires admin login. Expects JSON body."""
    if not current_user.is_admin:
        return jsonify({'error': 'Admin access required'}), 403

    data = request.get_json()
    if not data or not data.get('name') or not data.get('price'):
        return jsonify({'error': 'name and price are required'}), 400

    product = Product(
        name=data.get('name'),
        description=data.get('description', ''),
        price=float(data.get('price')),
        category=data.get('category', 'Electronics'),
        image=data.get('image') or 'https://picsum.photos/seed/newproduct/400/400',
        stock=int(data.get('stock', 100))
    )
    db.session.add(product)
    db.session.commit()
    return jsonify(product_to_dict(product)), 201


@app.route('/api/products/<int:product_id>', methods=['PUT'])
@login_required
def api_update_product(product_id):
    """Updates an existing product. Requires admin login. Expects JSON body."""
    if not current_user.is_admin:
        return jsonify({'error': 'Admin access required'}), 403

    product = Product.query.get(product_id)
    if not product:
        return jsonify({'error': 'Product not found'}), 404

    data = request.get_json() or {}
    product.name = data.get('name', product.name)
    product.description = data.get('description', product.description)
    product.price = float(data.get('price', product.price))
    product.category = data.get('category', product.category)
    product.image = data.get('image', product.image)
    product.stock = int(data.get('stock', product.stock))

    db.session.commit()
    return jsonify(product_to_dict(product))


@app.route('/api/products/<int:product_id>', methods=['DELETE'])
@login_required
def api_delete_product(product_id):
    """Deletes a product. Requires admin login."""
    if not current_user.is_admin:
        return jsonify({'error': 'Admin access required'}), 403

    product = Product.query.get(product_id)
    if not product:
        return jsonify({'error': 'Product not found'}), 404

    db.session.delete(product)
    db.session.commit()
    return jsonify({'message': f'Product {product_id} deleted successfully'})


@app.route('/api/orders', methods=['GET'])
@login_required
def api_get_orders():
    """Returns orders as JSON. Admins see all orders; regular users see only their own."""
    if current_user.is_admin:
        all_orders = Order.query.order_by(Order.order_date.desc()).all()
    else:
        all_orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.order_date.desc()).all()

    return jsonify({
        'count': len(all_orders),
        'orders': [order_to_dict(o) for o in all_orders]
    })


@app.route('/api/orders/<int:order_id>', methods=['GET'])
@login_required
def api_get_order(order_id):
    """Returns a single order as JSON. Admins can view any order; users only their own."""
    order = Order.query.get(order_id)
    if not order:
        return jsonify({'error': 'Order not found'}), 404
    if not current_user.is_admin and order.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    return jsonify(order_to_dict(order))


@app.route('/api/orders/<int:order_id>/status', methods=['PUT'])
@login_required
def api_update_order_status(order_id):
    """Updates an order's status. Requires admin login. Expects JSON body with 'status'."""
    if not current_user.is_admin:
        return jsonify({'error': 'Admin access required'}), 403

    order = Order.query.get(order_id)
    if not order:
        return jsonify({'error': 'Order not found'}), 404

    data = request.get_json() or {}
    new_status = data.get('status')
    if not new_status:
        return jsonify({'error': 'status is required'}), 400

    order.status = new_status
    db.session.commit()
    return jsonify(order_to_dict(order))


# -------------------- ADMIN ROUTES --------------------

def admin_required():
    return current_user.is_authenticated and current_user.is_admin


@app.route('/admin')
@login_required
def admin():
    if not admin_required():
        flash('Admin access required.', 'danger')
        return redirect(url_for('index'))

    products = Product.query.all()
    all_orders = Order.query.order_by(Order.order_date.desc()).all()
    return render_template('admin.html', products=products, orders=all_orders)


@app.route('/admin/add_product', methods=['GET', 'POST'])
@login_required
def add_product():
    if not admin_required():
        flash('Admin access required.', 'danger')
        return redirect(url_for('index'))

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        price = float(request.form.get('price', 0))
        category = request.form.get('category', '')
        image = request.form.get('image', '').strip() or 'https://picsum.photos/seed/newproduct/400/400'
        stock = int(request.form.get('stock', 100))

        new_product = Product(name=name, description=description, price=price,
                               category=category, image=image, stock=stock)
        db.session.add(new_product)
        db.session.commit()

        flash('Product added successfully!', 'success')
        return redirect(url_for('admin'))

    return render_template('add_product.html')


@app.route('/admin/edit_product/<int:product_id>', methods=['GET', 'POST'])
@login_required
def edit_product(product_id):
    if not admin_required():
        flash('Admin access required.', 'danger')
        return redirect(url_for('index'))

    product = Product.query.get_or_404(product_id)

    if request.method == 'POST':
        product.name = request.form.get('name', '').strip()
        product.description = request.form.get('description', '').strip()
        product.price = float(request.form.get('price', 0))
        product.category = request.form.get('category', '')
        product.image = request.form.get('image', '').strip()
        product.stock = int(request.form.get('stock', 100))

        db.session.commit()
        flash('Product updated successfully!', 'success')
        return redirect(url_for('admin'))

    return render_template('edit_product.html', product=product)


@app.route('/admin/delete_product/<int:product_id>')
@login_required
def delete_product(product_id):
    if not admin_required():
        flash('Admin access required.', 'danger')
        return redirect(url_for('index'))

    product = Product.query.get_or_404(product_id)
    db.session.delete(product)
    db.session.commit()
    flash('Product deleted successfully!', 'success')
    return redirect(url_for('admin'))


# -------------------- DATABASE INITIALIZATION --------------------

def seed_data():
    """Inserts default admin account and 10 sample products if database is empty."""

    # Create default admin account
    if not User.query.filter_by(email='admin@example.com').first():
        admin_user = User(
            name='Admin',
            email='admin@example.com',
            password=generate_password_hash('admin123'),
            is_admin=True
        )
        db.session.add(admin_user)

    # Insert 10 sample products if none exist
    if Product.query.count() == 0:
        sample_products = [
            Product(name='Wireless Headphones', description='High quality wireless headphones with noise cancellation.',
                     price=59.99, category='Electronics', image='https://picsum.photos/seed/headphones/400/400', stock=50),
            Product(name='Smartphone Stand', description='Adjustable stand compatible with all smartphones.',
                     price=14.99, category='Electronics', image='https://picsum.photos/seed/phonestand/400/400', stock=100),
            Product(name='Bluetooth Speaker', description='Portable speaker with deep bass and 12-hour battery life.',
                     price=39.99, category='Electronics', image='https://picsum.photos/seed/speaker/400/400', stock=70),
            Product(name='Python Programming Book', description='Beginner-friendly guide to learning Python programming.',
                     price=24.99, category='Books', image='https://picsum.photos/seed/pythonbook/400/400', stock=40),
            Product(name='Mystery Novel', description='A thrilling mystery novel that keeps you on edge.',
                     price=12.99, category='Books', image='https://picsum.photos/seed/novel/400/400', stock=60),
            Product(name='Cookbook for Beginners', description='Simple and delicious recipes for everyday cooking.',
                     price=18.99, category='Books', image='https://picsum.photos/seed/cookbook/400/400', stock=35),
            Product(name="Men's Cotton T-Shirt", description='Comfortable 100% cotton t-shirt available in multiple colors.',
                     price=15.99, category='Clothing', image='https://picsum.photos/seed/tshirt/400/400', stock=120),
            Product(name="Women's Denim Jacket", description='Stylish denim jacket suitable for all seasons.',
                     price=49.99, category='Clothing', image='https://picsum.photos/seed/denimjacket/400/400', stock=45),
            Product(name='Running Shoes', description='Lightweight running shoes with extra cushioning.',
                     price=64.99, category='Clothing', image='https://picsum.photos/seed/shoes/400/400', stock=55),
            Product(name='Ceramic Coffee Mug Set', description='Set of 4 ceramic mugs, perfect for home or office.',
                     price=22.99, category='Home', image='https://picsum.photos/seed/mugset/400/400', stock=80),
        ]
        db.session.bulk_save_objects(sample_products)

    db.session.commit()


with app.app_context():
    db.create_all()
    seed_data()


# -------------------- RUN APP --------------------

if __name__ == '__main__':
    app.run(debug=True)
