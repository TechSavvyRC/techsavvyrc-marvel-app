# frontend/app.py
import os
import logging
import requests
import sqlite3
from flask import Flask, render_template, request, jsonify, redirect, url_for, flash
from datetime import timedelta


# Flask app
app = Flask(__name__, template_folder="templates", static_folder="static")


# Basic logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("frontend")


# NOW import Flask-Login
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_wtf.csrf import CSRFProtect
from flask_talisman import Talisman
from werkzeug.security import generate_password_hash, check_password_hash


# SESSION TIMEOUT CONFIGURATION (ADD THIS BLOCK)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'your-secret-key-here')
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(minutes=30)
app.config['SESSION_REFRESH_EACH_REQUEST'] = True


# CSRF PROTECTION SETUP (ADD THIS BLOCK)
app.config['WTF_CSRF_SECRET_KEY'] = os.environ.get('CSRF_SECRET', 'your-csrf-secret-here')
csrf = CSRFProtect(app)


# Security headers (for local dev: do NOT force HTTPS)
csp = {
    "default-src": ["'self'", "cdn.jsdelivr.net"],
    "img-src": ["'self'", "data:"]
}
# In production you should enforce HTTPS and HSTS. For local Docker dev we
# disable forcing HTTPS so the app can be accessed over plain HTTP.
#Talisman(
#    app,
#    content_security_policy=csp,
#    force_https=False,                 # don't redirect to HTTPS
#    strict_transport_security=False    # don't send HSTS header
#)


# Initialize Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'


# Service URLs (base URLs; do NOT include trailing "/products" etc.)
PRODUCT_URL = os.environ.get("PRODUCT_URL", "http://product-service:8000").rstrip("/")
CART_URL = os.environ.get("CART_URL", "http://cart-service:8000").rstrip("/")
ORDER_URL = os.environ.get("ORDER_URL", "http://order-service:8000/checkout").rstrip(
    "/"
)


# Currency options passed to templates
CURRENCY_OPTIONS = ["USD", "EUR", "INR"]
DEFAULT_CURRENCY = "USD"


# User class for Flask-Login
class User(UserMixin):
    def __init__(self, id, name, email):
        self.id = id
        self.name = name
        self.email = email


# Add this helper function at the top
def get_auth_headers():
    """Generate headers with user context"""
    if current_user.is_authenticated:
        logger.info(f"Sending request for user {current_user.id}")
        return {
            'X-User-ID': str(current_user.id),
            'X-User-Email': current_user.email
        }
    logger.warning("No authenticated user in request")
    return {}


# Utility to safely request JSON (returns None on error)
def safe_get_json(url, timeout=5):
    try:
        r = requests.get(url, timeout=timeout)
        if r.status_code == 200:
            return r.json()
        logger.warning("GET %s returned %s", url, r.status_code)
    except Exception as e:
        logger.exception("safe_get_json failed: %s", e)
    return None


@app.context_processor
def inject_currency():
    return {
        'currency_options': CURRENCY_OPTIONS,
        'default_currency': DEFAULT_CURRENCY
    }


# User loader callback with better error handling
@login_manager.user_loader
def load_user(user_id):
    try:
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute("SELECT id, name, email, password FROM users WHERE id = ?", (user_id,))
        user_data = c.fetchone()
        conn.close()
        
        if user_data:
            return User(id=user_data[0], name=user_data[1], email=user_data[2])
        return None
    except sqlite3.Error as e:
        logger.error(f"Database error loading user {user_id}: {e}")
        return None
    except Exception as e:
        logger.error(f"Unexpected error loading user {user_id}: {e}")
        return None


# Initialize user database
def init_user_db():
    conn = None
    try:
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT UNIQUE NOT NULL,
                    password TEXT NOT NULL)''')
        conn.commit()
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
    finally:
        if conn:
            conn.close()

init_user_db()


# Login route
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        
        conn = sqlite3.connect('users.db')
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE email = ?", (email,))
        user = c.fetchone()
        conn.close()
        
        if user and check_password_hash(user[3], password):
            user_obj = User(id=user[0], name=user[1], email=user[2])
            login_user(user_obj)
            return redirect(url_for('home'))
        else:
            flash('Invalid email or password', 'danger')
    return render_template('login.html')


# Registration route
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        
        if len(password) < 8:
            flash('Password must be at least 8 characters', 'danger')
            return redirect(url_for('register'))
        
        if not any(char.isdigit() for char in password):
            flash('Password must contain at least one digit', 'danger')
            return redirect(url_for('register'))
            
        if not any(char.isupper() for char in password):
            flash('Password must contain at least one uppercase letter', 'danger')
            return redirect(url_for('register'))
            
        if not any(char in "!@#$%^&*()" for char in password):
            flash('Password must contain at least one special character (!@#$%^&*)', 'danger')
            return redirect(url_for('register'))

        # NOW hash the validated password
        hashed_password = generate_password_hash(password)
        
        try:
            conn = sqlite3.connect('users.db')
            c = conn.cursor()
            c.execute("INSERT INTO users (name, email, password) VALUES (?, ?, ?)", 
                     (name, email, hashed_password))
            conn.commit()
            conn.close()
            flash('Registration successful! Please login', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Email already registered', 'danger')
    return render_template('register.html')


# Logout route
@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('home'))


# Home - show first 5 featured products
@app.route("/")
def home():
    data = safe_get_json(f"{PRODUCT_URL}/products")
    products = []
    if isinstance(data, dict):
        products = data.get("products") or []
    elif isinstance(data, list):
        products = data
    # Render only first 5 as Featured
    featured = products[:5]
    return render_template(
        "index.html",
        products=featured,
        currency_options=CURRENCY_OPTIONS,
        default_currency=DEFAULT_CURRENCY,
    )


# All products
@app.route("/products")
def products_list():
    data = safe_get_json(f"{PRODUCT_URL}/products")
    products = []
    if isinstance(data, dict):
        products = data.get("products") or []
    elif isinstance(data, list):
        products = data
    return render_template(
        "products.html",
        products=products,
        currency_options=CURRENCY_OPTIONS,
        default_currency=DEFAULT_CURRENCY,
    )


# Product detail
@app.route("/product/<int:pid>")
def product_detail(pid):
    try:
        headers = get_auth_headers()
        r = requests.get(f"{PRODUCT_URL}/products/{pid}", headers=headers, timeout=5)

        if r.status_code == 200:
            payload = r.json()
            # product-service might return a product dict or {"products": [...]}
            if isinstance(payload, dict) and "id" in payload:
                return render_template(
                    "product.html",
                    product=payload,
                    currency_options=CURRENCY_OPTIONS,
                    default_currency=DEFAULT_CURRENCY,
                )
            if isinstance(payload, dict) and "products" in payload:
                arr = payload.get("products") or []
                if arr:
                    return render_template(
                        "product.html",
                        product=arr[0],
                        currency_options=CURRENCY_OPTIONS,
                        default_currency=DEFAULT_CURRENCY,
                    )
            # if the service returned something unexpected, try to handle gracefully
    except Exception as e:
        logger.exception("product_detail fetch failed: %s", e)
    # fallback: product not found
    return render_template(
        "product.html",
        product=None,
        currency_options=CURRENCY_OPTIONS,
        default_currency=DEFAULT_CURRENCY,
    )


# Cart page - show user's cart (user_id = 1 for demo)
@app.route("/cart")
@login_required
def cart_page():
    user_id = current_user.id
    cart = {"items": [], "total": 0.0}
    try:
        headers = get_auth_headers()
        r = requests.get(f"{CART_URL}/cart/{user_id}", headers=headers, timeout=5)
        if r.status_code == 200:
            cart = r.json()

            # Fetch product details for each item in cart
            for item in cart.get("items", []):
                product_id = item.get("product_id")
                if product_id:
                    try:
                        # Get product details from product service
                        headers = get_auth_headers()
                        product_resp = requests.get(
                            f"{PRODUCT_URL}/products/{product_id}", headers=headers, timeout=3
                        )
                        if product_resp.status_code == 200:
                            product_data = product_resp.json()
                            # Extract product object from response
                            product = product_data
                            if (
                                isinstance(product_data, dict)
                                and "products" in product_data
                            ):
                                product = (
                                    product_data["products"][0]
                                    if product_data["products"]
                                    else {}
                                )
                            # Add product details to cart item
                            item["product"] = product
                    except Exception as e:
                        logger.error(f"Failed to fetch product {product_id}: {str(e)}")
                        # Add fallback product info
                        item["product"] = {
                            "name": item.get("name", "Unknown Product"),
                            "image": "000.logo.png",
                        }
    except Exception:
        logger.exception("Failed to fetch cart for user %s", user_id)

    return render_template(
        "cart.html",
        cart=cart,
        currency_options=CURRENCY_OPTIONS,
        default_currency=DEFAULT_CURRENCY,
    )


@app.route('/api/cart/count')
@login_required
def api_cart_count():
    """Proxy to cart service's count endpoint"""
    user_id = current_user.id
    try:
        headers = get_auth_headers()
        r = requests.get(f"{CART_URL}/cart/count?user_id={user_id}", headers=headers, timeout=5)
        return jsonify(r.json()), r.status_code
    except Exception as e:
        logger.exception("Cart count failed")
        return jsonify({"error": "Cart service unavailable"}), 500


# Proxy API: add to cart
@app.route("/api/cart/add", methods=["POST"])
@login_required
def api_cart_add():
    payload = request.get_json(force=True)
    payload['user_id'] = current_user.id
    try:
        headers = get_auth_headers()
        r = requests.post(f"{CART_URL}/cart/add", headers=headers, json=payload, timeout=5)
        try:
            return jsonify(r.json()), r.status_code
        except Exception:
            return (r.text, r.status_code, r.headers.items())
    except Exception:
        logger.exception("Cart add proxy failed")
        return jsonify({"error": "cart proxy failed"}), 500


# Proxy API: update cart item quantity
@app.route("/api/cart/update", methods=["POST"])
@login_required
def api_cart_update():
    payload = request.get_json(force=True)
    payload['user_id'] = current_user.id
    try:
        headers = get_auth_headers()
        r = requests.post(f"{CART_URL}/cart/update", headers=headers, json=payload, timeout=5)
        try:
            return jsonify(r.json()), r.status_code
        except Exception:
            return (r.text, r.status_code, r.headers.items())
    except Exception:
        logger.exception("Cart update proxy failed")
        return jsonify({"error": "cart update failed"}), 500


# Proxy API: remove item
@app.route("/api/cart/remove", methods=["POST"])
@login_required
def api_cart_remove():
    payload = request.get_json(force=True)
    payload['user_id'] = current_user.id
    try:
        headers = get_auth_headers()
        r = requests.post(f"{CART_URL}/cart/remove", headers=headers, json=payload, timeout=5)
        try:
            return jsonify(r.json()), r.status_code
        except Exception:
            return (r.text, r.status_code, r.headers.items())
    except Exception:
        logger.exception("Cart remove proxy failed")
        return jsonify({"error": "cart remove failed"}), 500


# Proxy API: checkout (calls order service)
@app.route("/api/checkout", methods=["POST"])
@login_required
def api_checkout():
    payload = request.get_json(force=True)
    payload['user_id'] = current_user.id
    try:
        # ORDER_URL may include /checkout by default; if not, ORDER_URL should be base + /checkout
        if ORDER_URL.endswith("/checkout"):
            target = ORDER_URL
        else:
            target = ORDER_URL
        headers = get_auth_headers()
        r = requests.post(target, headers=headers, json=payload, timeout=10)
        try:
            return jsonify(r.json()), r.status_code
        except Exception:
            return (r.text, r.status_code, r.headers.items())
    except Exception:
        logger.exception("Checkout proxy failed")
        return jsonify({"error": "checkout failed"}), 500


# Simple health
@app.route("/health")
def health():
    return jsonify({"status": "ok", "service": "frontend"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
