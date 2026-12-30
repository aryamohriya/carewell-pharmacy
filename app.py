"""Carewell Pharmacy: Flask + SQLite locally, PostgreSQL on Vercel.

Everything is a demonstration of a pharmacy storefront. No prescriptions,
health records, actual sales, real payments, or delivery services are accepted.
"""
import os
import secrets
from datetime import datetime, timezone, timedelta
from functools import wraps
from pathlib import Path
from threading import Lock

from dotenv import load_dotenv
from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import select, update, CheckConstraint
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash, check_password_hash

load_dotenv(Path(__file__).with_name(".env"), interpolate=False)

# Local database: instance/carewell.db. Vercel: external PostgreSQL.
app = Flask(__name__)
hosted = bool(os.getenv("VERCEL"))
database_url = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
secret = os.getenv("SECRET_KEY")
if not secret or len(secret) < 32 or secret.startswith("replace-"):
    raise RuntimeError("Set SECRET_KEY (32+ random characters). Locally, run python setup.py first.")
if hosted and not database_url:
    raise RuntimeError("Vercel requires a persistent DATABASE_URL (hosted PostgreSQL).")
if database_url and database_url.startswith(("postgres://", "postgresql://")):
    database_url = "postgresql+psycopg://" + database_url.split("://", 1)[1]
app.config.update(
    SECRET_KEY=secret,
    SQLALCHEMY_DATABASE_URI=database_url or "sqlite:///carewell.db",
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True},
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=hosted or os.getenv("COOKIE_SECURE") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
    MAX_CONTENT_LENGTH=128 * 1024,
)
db = SQLAlchemy(app)

CATEGORIES = ("First aid", "Personal care", "Oral care", "Health devices", "Baby care", "Skin care")
IMAGES = ("bandages.webp", "handwash.webp", "oral.webp", "thermometer.webp", "wipes.webp", "moisturizer.webp")
STATUSES = ("Pending", "Confirmed", "Completed", "Cancelled")
SEED_PRODUCTS = [
    ("Adhesive bandage strips", "First aid", "Assorted sizes · 20 strips", 89, 35, "bandages.webp"),
    ("Gentle hand wash", "Personal care", "Pump bottle · 250 ml", 149, 25, "handwash.webp"),
    ("Daily oral care set", "Oral care", "Toothpaste & toothbrush", 179, 20, "oral.webp"),
    ("Digital thermometer", "Health devices", "Digital display · 1 unit", 349, 15, "thermometer.webp"),
    ("Soft baby wipes", "Baby care", "Resealable pack · 72 wipes", 199, 30, "wipes.webp"),
    ("Everyday moisturiser", "Skin care", "Moisturising cream · 100 g", 259, 18, "moisturizer.webp"),
]

# -------------------- DATABASE MODELS --------------------
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(200), unique=True, nullable=False)
    password_hash = db.Column(db.String(300), nullable=False)
    role = db.Column(db.String(10), nullable=False, default="customer")
    created = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True)
    category = db.Column(db.String(40), nullable=False)
    description = db.Column(db.String(300), nullable=False)
    price = db.Column(db.Integer, nullable=False)  # integer rupees; no float rounding
    stock = db.Column(db.Integer, nullable=False)
    image = db.Column(db.String(80), nullable=False)
    active = db.Column(db.Boolean, nullable=False, default=True)
    __table_args__ = (CheckConstraint("price > 0"), CheckConstraint("stock >= 0"))

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    total = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), default="Pending", nullable=False)
    created = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    customer = db.relationship(User)
    items = db.relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")

class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    price = db.Column(db.Integer, nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    order = db.relationship(Order, back_populates="items")

# -------------------- INITIAL DATA --------------------
def init_database():
    db.create_all()
    # Seed once: hidden products remain in the table, so never re-seed on deletion.
    if not db.session.scalar(select(Product.id).limit(1)):
        for name, category, desc, price, stock, image in SEED_PRODUCTS:
            db.session.add(Product(name=name, category=category, description=desc,
                                   price=price, stock=stock, image=image))
    if not db.session.scalar(select(User.id).where(User.role == "admin").limit(1)):
        email = os.getenv("ADMIN_EMAIL", "").strip().lower()
        password = os.getenv("ADMIN_PASSWORD", "")
        if not email or "@" not in email or len(email) > 200 or not 10 <= len(password) <= 128 or password.startswith("replace-"):
            raise RuntimeError("Set ADMIN_EMAIL and ADMIN_PASSWORD (10+ characters), or run python setup.py.")
        db.session.add(User(name="Administrator", email=email, role="admin",
                            password_hash=generate_password_hash(password)))
    try:
        db.session.commit()
    except IntegrityError:
        # Another process may have seeded the database at the same time.
        db.session.rollback()
        if not db.session.scalar(select(User.id).where(User.role == "admin").limit(1)):
            raise

# Initialize once per process, on first request (works on Vercel).
initialized = False
init_lock = Lock()
@app.before_request
def prepare_request():
    global initialized
    if not initialized:
        with init_lock:
            if not initialized:
                init_database()
                initialized = True
    # Every state-changing form must submit its own session CSRF token.
    if request.method == "POST":
        expected = session.get("csrf_token")
        supplied = request.form.get("csrf_token", "")
        if not expected or not secrets.compare_digest(expected.encode(), supplied.encode()):
            abort(400, "Invalid form token. Reload the page and try again.")

# -------------------- COMMON HELPERS --------------------
def current_user():
    return db.session.get(User, session.get("user_id")) if session.get("user_id") else None

def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]

def get_cart():
    raw = session.get("cart", {})
    return {str(k): v for k, v in raw.items() if isinstance(v, int) and 1 <= v <= 99 and str(k).isdigit()}

def cart_details():
    lines, total = [], 0
    basket = get_cart()
    for key, quantity in basket.items():
        product = db.session.get(Product, int(key))
        if product and product.active:
            lines.append({"product": product, "quantity": quantity, "subtotal": product.price * quantity})
            total += product.price * quantity
    # Remove hidden or missing products so a stale cart never blocks checkout.
    available = {str(line["product"].id): line["quantity"] for line in lines}
    if available != basket:
        session["cart"] = available
        flash("Unavailable products were removed from your cart.", "info")
    return lines, total

@app.context_processor
def inject_globals():
    return dict(user=current_user(), csrf_token=csrf_token, categories=CATEGORIES,
                cart_count=sum(get_cart().values()), images=IMAGES,
                statuses=STATUSES, rupees=lambda n: f"₹{n:,}")

def customer_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            flash("Please sign in before continuing.", "info")
            return redirect(url_for("login"))
        if user.role != "customer":
            abort(403)
        return fn(*args, **kwargs)
    return wrapper

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return redirect(url_for("admin_login"))
        if user.role != "admin":
            abort(403)
        return fn(*args, **kwargs)
    return wrapper

def sign_in(user):
    cart = get_cart() if user.role == "customer" else {}
    session.clear()
    session.permanent = True
    session["user_id"] = user.id
    session["cart"] = cart

def valid_email(email):
    return len(email) <= 200 and "@" in email and "." in email.split("@")[-1] and not any(c.isspace() for c in email)

# -------------------- CUSTOMER WEBSITE --------------------
@app.get("/")
def home():
    q = request.args.get("q", "").strip()[:100]
    category = request.args.get("category", "")
    sort = request.args.get("sort", "featured")
    query = select(Product).where(Product.active.is_(True))
    if category in CATEGORIES:
        query = query.where(Product.category == category)
    if q:
        query = query.where(Product.name.ilike(f"%{q}%") | Product.category.ilike(f"%{q}%") |
                            Product.description.ilike(f"%{q}%"))
    if sort == "low": query = query.order_by(Product.price)
    elif sort == "high": query = query.order_by(Product.price.desc())
    elif sort == "name": query = query.order_by(Product.name)
    else: query = query.order_by(Product.id)
    products = db.session.scalars(query).all()
    return render_template("home.html", products=products, q=q, category=category, sort=sort)

@app.get("/product/<int:product_id>")
def product_detail(product_id):
    product = db.get_or_404(Product, product_id)
    if not product.active: abort(404)
    return render_template("product.html", product=product)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")
        if not (1 <= len(name) <= 80 and valid_email(email)):
            flash("Enter a valid sample name and email address.", "error")
        elif not 8 <= len(password) <= 128:
            flash("Use a disposable password of 8–128 characters.", "error")
        elif password != confirm:
            flash("Passwords do not match.", "error")
        else:
            user = User(name=name, email=email, role="customer",
                        password_hash=generate_password_hash(password))
            db.session.add(user)
            try:
                db.session.commit()
                sign_in(user)
                flash("Account created. Welcome to Carewell!", "success")
                return redirect(url_for("home"))
            except IntegrityError:
                db.session.rollback()
                flash("An account with that email already exists.", "error")
    return render_template("auth.html", mode="register")

def authenticate(required_role):
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    user = db.session.scalar(select(User).where(User.email == email))
    if len(password) <= 128 and user and user.role == required_role and check_password_hash(user.password_hash, password):
        sign_in(user)
        flash("Signed in successfully.", "success")
        return True
    flash("Incorrect email/password or account type.", "error")
    return False

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST" and authenticate("customer"):
        return redirect(url_for("home"))
    return render_template("auth.html", mode="login")

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST" and authenticate("admin"):
        return redirect(url_for("admin_dashboard"))
    return render_template("auth.html", mode="admin")

@app.post("/logout")
def logout():
    session.clear()
    flash("You have signed out.", "success")
    return redirect(url_for("home"))

@app.get("/cart")
def cart():
    lines, total = cart_details()
    return render_template("cart.html", lines=lines, total=total)

@app.post("/cart/add/<int:product_id>")
def add_cart(product_id):
    p = db.get_or_404(Product, product_id)
    if not p.active or p.stock < 1:
        flash("This product is currently unavailable.", "error")
        return redirect(url_for("home") + "#shop")
    basket = get_cart()
    key = str(product_id)
    if basket.get(key, 0) >= min(p.stock, 99):
        flash("No more units available for this item.", "error")
    else:
        basket[key] = basket.get(key, 0) + 1
        session["cart"] = basket
        flash(f"{p.name} added to your cart.", "success")
    if request.form.get("go_cart") == "1":
        return redirect(url_for("cart"))
    return redirect(url_for("home") + "#shop")

@app.post("/cart/update/<int:product_id>")
def update_cart(product_id):
    basket = get_cart()
    key = str(product_id)
    if request.form.get("action") == "remove":
        basket.pop(key, None)
    else:
        p = db.session.get(Product, product_id)
        try: quantity = int(request.form.get("quantity", "0"))
        except ValueError: quantity = -1
        if not p or not p.active or not 0 <= quantity <= min(p.stock, 99):
            flash("Enter a valid available quantity.", "error")
            return redirect(url_for("cart"))
        if quantity == 0: basket.pop(key, None)
        else: basket[key] = quantity
    session["cart"] = basket
    return redirect(url_for("cart"))

@app.post("/checkout")
@customer_required
def checkout():
    lines, total = cart_details()
    if not lines:
        flash("Check your cart before placing a demo order.", "error")
        return redirect(url_for("cart"))
    if request.form.get("demo_agree") != "yes":
        flash("Confirm this is a demo order.", "error")
        return redirect(url_for("cart"))
    user = current_user()
    order = Order(user_id=user.id, total=total)
    db.session.add(order)
    # Update each row conditionally, preventing negative stock under concurrent requests.
    for line in sorted(lines, key=lambda line: line["product"].id):
        p, quantity = line["product"], line["quantity"]
        result = db.session.execute(update(Product).where(
            Product.id == p.id, Product.active.is_(True), Product.stock >= quantity,
            Product.price == p.price).values(stock=Product.stock - quantity))
        if result.rowcount != 1:
            db.session.rollback()
            flash("Stock or pricing changed. Review your cart again.", "error")
            return redirect(url_for("cart"))
        order.items.append(OrderItem(product_id=p.id, name=p.name, price=p.price, quantity=quantity))
    db.session.commit()
    session["cart"] = {}
    flash(f"Demo order #{order.id} created. No payment or delivery will occur.", "success")
    return redirect(url_for("my_orders"))

@app.get("/orders")
@customer_required
def my_orders():
    orders = db.session.scalars(select(Order).where(Order.user_id == current_user().id)
                               .order_by(Order.id.desc())).all()
    return render_template("orders.html", orders=orders)

# -------------------- ADMIN PANEL --------------------
@app.get("/admin")
@admin_required
def admin_dashboard():
    products = Product.query.all()
    orders = Order.query.order_by(Order.id.desc()).all()
    return render_template("admin.html", page="dashboard",
                           product_count=sum(p.active for p in products),
                           customers=User.query.filter_by(role="customer").count(),
                           order_count=len(orders), pending=sum(o.status == "Pending" for o in orders),
                           low_stock=[p for p in products if p.active and p.stock <= 5], recent=orders[:5])

@app.get("/admin/products")
@admin_required
def admin_products():
    return render_template("admin.html", page="products", products=Product.query.order_by(Product.id).all())

def save_product(product):
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "")
    desc = request.form.get("description", "").strip()
    image = request.form.get("image", "")
    try:
        price = int(request.form.get("price", ""))
        stock = int(request.form.get("stock", ""))
    except ValueError:
        flash("Price and stock must be whole numbers.", "error")
        return False
    if not (1 <= len(name) <= 120 and 1 <= len(desc) <= 300 and category in CATEGORIES
            and image in IMAGES and 1 <= price <= 100000 and 0 <= stock <= 100000):
        flash("Check product name, category, image, price and stock.", "error")
        return False
    product.name, product.category, product.description = name, category, desc
    product.price, product.stock, product.image = price, stock, image
    db.session.add(product)
    try:
        db.session.commit()
        flash("Product saved successfully.", "success")
        return True
    except IntegrityError:
        db.session.rollback()
        flash("This product name already exists.", "error")
        return False

@app.route("/admin/products/new", methods=["GET", "POST"])
@admin_required
def admin_product_new():
    product = Product(active=True)
    if request.method == "POST" and save_product(product):
        return redirect(url_for("admin_products"))
    return render_template("admin.html", page="product_form", product=product, new=True)

@app.route("/admin/products/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def admin_product_edit(product_id):
    p = db.get_or_404(Product, product_id)
    if request.method == "POST" and save_product(p):
        return redirect(url_for("admin_products"))
    return render_template("admin.html", page="product_form", product=p, new=False)

@app.post("/admin/products/<int:product_id>/toggle")
@admin_required
def admin_product_toggle(product_id):
    p = db.get_or_404(Product, product_id)
    p.active = not p.active
    db.session.commit()
    flash("Product visibility updated.", "success")
    return redirect(url_for("admin_products"))

@app.get("/admin/orders")
@admin_required
def admin_orders():
    orders = Order.query.order_by(Order.id.desc()).all()
    return render_template("admin.html", page="orders", orders=orders)

@app.post("/admin/orders/<int:order_id>/status")
@admin_required
def admin_order_status(order_id):
    order = db.get_or_404(Order, order_id)
    new_status = request.form.get("status")
    allowed = {"Pending": ("Confirmed", "Cancelled"), "Confirmed": ("Completed", "Cancelled"),
               "Completed": (), "Cancelled": ()}
    if new_status not in allowed.get(order.status, ()):
        flash("That status change is not permitted.", "error")
        return redirect(url_for("admin_orders"))
    old = order.status
    result = db.session.execute(update(Order).where(Order.id == order_id, Order.status == old)
                                .values(status=new_status))
    if result.rowcount != 1:
        db.session.rollback()
        flash("Order was already changed. Refresh and try again.", "error")
        return redirect(url_for("admin_orders"))
    if new_status == "Cancelled":
        for item in sorted(order.items, key=lambda item: item.product_id):
            db.session.execute(update(Product).where(Product.id == item.product_id)
                               .values(stock=Product.stock + item.quantity))
    db.session.commit()
    flash(f"Order #{order.id} updated.", "success")
    return redirect(url_for("admin_orders"))

@app.get("/admin/customers")
@admin_required
def admin_customers():
    customers = User.query.filter_by(role="customer").order_by(User.id.desc()).all()
    return render_template("admin.html", page="customers", customers=customers)

@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
def error_page(error):
    return render_template("error.html", error=error), error.code

if __name__ == "__main__":
    # Local development only; Vercel imports the Flask app above.
    with app.app_context():
        init_database()
        initialized = True
    app.run(host="127.0.0.1", port=5000, debug=False)
