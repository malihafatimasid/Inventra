import os
import sqlite3
from flask import Flask, jsonify, request
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "inventra.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with get_db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            sku TEXT NOT NULL UNIQUE,
            category TEXT NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 0,
            price REAL NOT NULL DEFAULT 0,
            low_stock_limit INTEGER NOT NULL DEFAULT 5,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS stock_movements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            change_amount INTEGER NOT NULL,
            note TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
        );
        """)
        count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if count == 0:
            samples = [
                ("Wireless Mouse", "INV-1001", "Electronics", 25, 450, 5),
                ("Notebook Pack", "INV-1002", "Stationery", 18, 120, 6),
                ("USB-C Cable", "INV-1003", "Electronics", 8, 299, 5),
                ("Office Chair", "INV-1004", "Furniture", 3, 4200, 5),
            ]
            conn.executemany(
                "INSERT INTO products(name,sku,category,quantity,price,low_stock_limit) VALUES(?,?,?,?,?,?)",
                samples
            )
            for product_id, qty in conn.execute("SELECT id, quantity FROM products").fetchall():
                if qty:
                    conn.execute(
                        "INSERT INTO stock_movements(product_id,change_amount,note) VALUES(?,?,?)",
                        (product_id, qty, "Opening stock")
                    )

def rows(sql, params=()):
    with get_db() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]

def one(sql, params=()):
    result = rows(sql, params)
    return result[0] if result else None

@app.get("/api/health")
def health():
    try:
        one("SELECT 1 AS ok")
        return jsonify({"status": "ok", "database": "SQLite"})
    except sqlite3.Error as e:
        return jsonify({"error": str(e)}), 500

@app.get("/api/dashboard")
def dashboard():
    try:
        stats = one("""
            SELECT COUNT(*) AS total_products,
                   COALESCE(SUM(quantity),0) AS total_units,
                   COALESCE(SUM(quantity * price),0) AS inventory_value,
                   COALESCE(SUM(CASE WHEN quantity <= low_stock_limit THEN 1 ELSE 0 END),0) AS low_stock
            FROM products
        """)
        recent = rows("""
            SELECT sm.id, p.name AS product_name, sm.change_amount, sm.note, sm.created_at
            FROM stock_movements sm JOIN products p ON p.id=sm.product_id
            ORDER BY sm.id DESC LIMIT 8
        """)
        return jsonify({"stats": stats, "recent_movements": recent})
    except sqlite3.Error as e:
        return jsonify({"error": str(e)}), 500

@app.get("/api/products")
def get_products():
    search = request.args.get("search", "").strip()
    category = request.args.get("category", "").strip()
    try:
        return jsonify(rows("""
            SELECT * FROM products
            WHERE (name LIKE ? OR sku LIKE ?) AND category LIKE ?
            ORDER BY id DESC
        """, (f"%{search}%", f"%{search}%", f"%{category}%")))
    except sqlite3.Error as e:
        return jsonify({"error": str(e)}), 500

@app.post("/api/products")
def add_product():
    d = request.get_json(silent=True) or {}
    if not all(str(d.get(k, "")).strip() for k in ("name", "sku", "category")):
        return jsonify({"error": "Name, SKU and category are required."}), 400
    try:
        qty = int(d.get("quantity", 0))
        price = float(d.get("price", 0))
        limit = int(d.get("low_stock_limit", 5))
        if min(qty, price, limit) < 0:
            raise ValueError()
        with get_db() as conn:
            cur = conn.execute("""
                INSERT INTO products(name,sku,category,quantity,price,low_stock_limit)
                VALUES(?,?,?,?,?,?)
            """, (d["name"].strip(), d["sku"].strip(), d["category"].strip(), qty, price, limit))
            pid = cur.lastrowid
            if qty:
                conn.execute(
                    "INSERT INTO stock_movements(product_id,change_amount,note) VALUES(?,?,?)",
                    (pid, qty, "Opening stock")
                )
        return jsonify({"message": "Product added", "id": pid}), 201
    except ValueError:
        return jsonify({"error": "Quantity, price and low-stock limit must be non-negative numbers."}), 400
    except sqlite3.IntegrityError as e:
        return jsonify({"error": "SKU already exists."}), 400
    except sqlite3.Error as e:
        return jsonify({"error": str(e)}), 500

@app.put("/api/products/<int:pid>")
def update_product(pid):
    d = request.get_json(silent=True) or {}
    try:
        with get_db() as conn:
            conn.execute("""
                UPDATE products SET name=?,sku=?,category=?,quantity=?,price=?,low_stock_limit=?
                WHERE id=?
            """, (d["name"].strip(), d["sku"].strip(), d["category"].strip(),
                  int(d["quantity"]), float(d["price"]), int(d["low_stock_limit"]), pid))
        return jsonify({"message": "Product updated"})
    except (KeyError, ValueError, TypeError):
        return jsonify({"error": "Please provide valid product details."}), 400
    except sqlite3.IntegrityError:
        return jsonify({"error": "SKU already exists."}), 400
    except sqlite3.Error as e:
        return jsonify({"error": str(e)}), 500

@app.delete("/api/products/<int:pid>")
def delete_product(pid):
    try:
        with get_db() as conn:
            conn.execute("DELETE FROM products WHERE id=?", (pid,))
        return jsonify({"message": "Product deleted"})
    except sqlite3.Error as e:
        return jsonify({"error": str(e)}), 500

@app.post("/api/products/<int:pid>/stock")
def update_stock(pid):
    d = request.get_json(silent=True) or {}
    try:
        change = int(d.get("change", 0))
        if change == 0:
            return jsonify({"error": "Stock change cannot be zero."}), 400
        with get_db() as conn:
            product = conn.execute("SELECT quantity FROM products WHERE id=?", (pid,)).fetchone()
            if product is None:
                return jsonify({"error": "Product not found."}), 404
            new_qty = product["quantity"] + change
            if new_qty < 0:
                return jsonify({"error": "Stock cannot become negative."}), 400
            conn.execute("UPDATE products SET quantity=? WHERE id=?", (new_qty, pid))
            conn.execute(
                "INSERT INTO stock_movements(product_id,change_amount,note) VALUES(?,?,?)",
                (pid, change, d.get("note", "Manual stock update"))
            )
        return jsonify({"message": "Stock updated", "quantity": new_qty})
    except (ValueError, TypeError):
        return jsonify({"error": "Enter a valid stock change."}), 400
    except sqlite3.Error as e:
        return jsonify({"error": str(e)}), 500

@app.get("/api/categories")
def categories():
    try:
        return jsonify(rows("""
            SELECT category, COUNT(*) AS product_count
            FROM products GROUP BY category ORDER BY category
        """))
    except sqlite3.Error as e:
        return jsonify({"error": str(e)}), 500

@app.get("/api/low-stock")
def low_stock():
    try:
        return jsonify(rows("""
            SELECT * FROM products WHERE quantity <= low_stock_limit ORDER BY quantity ASC
        """))
    except sqlite3.Error as e:
        return jsonify({"error": str(e)}), 500

@app.get("/api/movements")
def movements():
    try:
        return jsonify(rows("""
            SELECT sm.id, p.name AS product_name, sm.change_amount, sm.note, sm.created_at
            FROM stock_movements sm JOIN products p ON p.id=sm.product_id
            ORDER BY sm.id DESC LIMIT 100
        """))
    except sqlite3.Error as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)
