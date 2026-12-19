"""Local demo store. No database or external services are required."""
import argparse
import hmac
import secrets
import threading
from flask import Flask, jsonify, request

try:
    from .data import USERS, PRODUCTS, PRODUCT_BY_ID
except ImportError:
    from data import USERS, PRODUCTS, PRODUCT_BY_ID

app = Flask(__name__)
# A separate cart per login session, even when CSV credentials are reused.
sessions = {}
lock = threading.Lock()

def error(message, status):
    return jsonify(error=message), status

def token_from_request():
    header = request.headers.get("Authorization", "")
    return header[7:] if header.startswith("Bearer ") else ""

def payload():
    value = request.get_json(silent=True)
    return value if isinstance(value, dict) else {}

@app.get("/health")
def health():
    return jsonify(status="ok")

@app.post("/api/login")
def login():
    body = payload()
    username, password = body.get("username"), body.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        return error("username and password required", 400)
    if username not in USERS or not hmac.compare_digest(USERS[username].encode("utf-8"), password.encode("utf-8")):
        return error("invalid credentials", 401)
    with lock:
        token = secrets.token_hex(32)
        sessions[token] = {"username": username, "cart": {}}
    return jsonify(token=token)

@app.get("/api/products")
def products():
    with lock:
        if token_from_request() not in sessions:
            return error("invalid session", 401)
    return jsonify(products=PRODUCTS)

@app.get("/api/search")
def search():
    with lock:
        if token_from_request() not in sessions:
            return error("invalid session", 401)
    query = request.args.get("q", "").strip().lower()
    if not query:
        return error("search query required", 400)
    return jsonify(products=[p for p in PRODUCTS if query in p["name"].lower()])

@app.post("/api/cart")
def cart():
    body = payload()
    product_id, quantity = body.get("product_id"), body.get("quantity")
    with lock:
        session = sessions.get(token_from_request())
        if session is None:
            return error("invalid session", 401)
        if not isinstance(product_id, str) or product_id not in PRODUCT_BY_ID:
            return error("product not found", 404)
        if type(quantity) is not int or not 1 <= quantity <= 100:
            return error("quantity must be an integer between 1 and 100", 400)
        items = session["cart"]
        items[product_id] = items.get(product_id, 0) + quantity
        return jsonify(status="added", product_id=product_id, quantity=items[product_id])

@app.post("/api/order")
def order():
    with lock:
        session = sessions.get(token_from_request())
        if session is None:
            return error("invalid session", 401)
        items = session["cart"]
        if not items:
            return error("cart is empty", 409)
        total = sum(PRODUCT_BY_ID[pid]["price"] * qty for pid, qty in items.items())
        order_id = secrets.token_hex(12)
        count = sum(items.values())
        items.clear()
        return jsonify(status="placed", order_id=order_id, total=total, item_count=count), 201

@app.post("/api/logout")
def logout():
    with lock:
        if sessions.pop(token_from_request(), None) is None:
            return error("invalid session", 401)
    return jsonify(status="logged_out")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()
    # Threaded Flask development server is deliberate for this local-only demo.
    app.run(host="127.0.0.1", port=args.port, threaded=True, debug=False, use_reloader=False)
