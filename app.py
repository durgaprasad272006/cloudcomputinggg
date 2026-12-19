#!/usr/bin/env python3
"""
Cloud-Based Inventory Management — Backend Server
Course: Cloud Computing (M23BCS505B)
Student: DURGA PRASAD (4MH24CA015)
Department of CSE (AI), MIT Mysore

Zero-dependency REST API and static HTML server built with Python 3's
standard library (http.server, sqlite3, json) for Ubuntu VM & Docker deployment.
"""

from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sqlite3
from urllib.parse import unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DATA_DIR = BASE_DIR / "data"
DB_PATH = Path(os.environ.get("INVENTORY_DB_PATH", str(DATA_DIR / "inventory.db"))).resolve()
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "5000"))

INITIAL_PRODUCTS = [
    ("PRD-001", "Wireless Optical Mouse", 25, 599.00, 10),
    ("PRD-002", "Mechanical Keyboard", 18, 2499.00, 8),
    ("PRD-003", "USB-C Multiport Hub", 14, 1499.00, 10),
    ("PRD-004", "Aluminum Laptop Stand", 20, 1299.00, 6),
    ("PRD-005", "27-inch Full HD Monitor", 9, 13999.00, 5),
    ("PRD-006", "1TB NVMe External SSD", 12, 6499.00, 5),
    ("PRD-007", "1080p HD Webcam", 16, 1999.00, 7),
    ("PRD-008", "Braided HDMI 2.1 Cable", 40, 449.00, 15),
    ("PRD-009", "20000mAh Power Bank", 11, 1799.00, 8),
    ("PRD-010", "LED Desk Task Lamp", 22, 899.00, 10),
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def get_db_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    conn = get_db_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity >= 0),
                price REAL NOT NULL CHECK (price >= 0),
                min_threshold INTEGER NOT NULL DEFAULT 5 CHECK (min_threshold >= 0),
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS stock_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id TEXT NOT NULL,
                action TEXT NOT NULL,
                delta INTEGER NOT NULL,
                previous_qty INTEGER NOT NULL,
                new_qty INTEGER NOT NULL,
                note TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (product_id) REFERENCES products(id)
            );
            """
        )

        count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if count == 0:
            now = utc_now_iso()
            conn.executemany(
                """
                INSERT INTO products (id, name, quantity, price, min_threshold, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [(pid, name, qty, price, thresh, now) for pid, name, qty, price, thresh in INITIAL_PRODUCTS],
            )
        conn.commit()
    finally:
        conn.close()


def serialize_product(row: sqlite3.Row) -> dict:
    qty = row["quantity"]
    thresh = row["min_threshold"]
    return {
        "id": row["id"],
        "name": row["name"],
        "quantity": qty,
        "price": row["price"],
        "min_threshold": thresh,
        "low_stock": qty <= thresh,
        "updated_at": row["updated_at"],
    }


def serialize_log(row: sqlite3.Row) -> dict:
    return {
        "log_id": row["log_id"],
        "product_id": row["product_id"],
        "action": row["action"],
        "delta": row["delta"],
        "previous_qty": row["previous_qty"],
        "new_qty": row["new_qty"],
        "note": row["note"] or "",
        "created_at": row["created_at"],
    }


class InventoryRequestHandler(BaseHTTPRequestHandler):
    server_version = "CloudInventoryHTTP/1.0"

    def log_message(self, format: str, *args) -> None:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{ts}] {self.client_address[0]} - {format % args}", flush=True)

    def send_json(self, status: HTTPStatus, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(int(status))
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, file_path: Path) -> None:
        if not file_path.is_file():
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "Dashboard file not found."})
            return
        content = file_path.read_bytes()
        self.send_response(int(HTTPStatus.OK))
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def read_json_body(self) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid Content-Length header."})
            return None
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON payload."})
            return None
        if not isinstance(data, dict):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "JSON payload must be an object."})
            return None
        return data

    def do_GET(self) -> None:
        path = urlparse(self.path).path

        if path in ("/", "/index.html"):
            self.send_html(STATIC_DIR / "index.html")
            return

        if path == "/api/health":
            self.send_json(
                HTTPStatus.OK,
                {
                    "status": "ok",
                    "service": "Cloud-Based Inventory Management",
                    "database": str(DB_PATH),
                },
            )
            return

        if path == "/api/products":
            self.handle_list_products()
            return

        self.send_json(HTTPStatus.NOT_FOUND, {"error": f"Endpoint not found: {path}"})

    def do_POST(self) -> None:
        path = urlparse(self.path).path.rstrip("/")

        if path == "/api/products":
            self.handle_create_product()
            return

        parts = [unquote(p) for p in path.strip("/").split("/")]
        if len(parts) == 4 and parts[0] == "api" and parts[1] == "products":
            pid = parts[2]
            action = parts[3]
            if action == "stock":
                self.handle_update_stock(pid)
                return
            if action == "threshold":
                self.handle_update_threshold(pid)
                return

        self.send_json(HTTPStatus.NOT_FOUND, {"error": f"Endpoint not found: {path}"})

    def handle_list_products(self) -> None:
        conn = get_db_connection()
        try:
            rows = conn.execute(
                "SELECT id, name, quantity, price, min_threshold, updated_at FROM products ORDER BY id ASC"
            ).fetchall()
            products = [serialize_product(r) for r in rows]

            low_stock_alerts = [p for p in products if p["low_stock"]]
            total_units = sum(p["quantity"] for p in products)
            total_value = round(sum(p["quantity"] * p["price"] for p in products), 2)

            log_rows = conn.execute(
                """
                SELECT log_id, product_id, action, delta, previous_qty, new_qty, note, created_at
                FROM stock_logs
                ORDER BY log_id DESC
                LIMIT 20
                """
            ).fetchall()
            recent_logs = [serialize_log(r) for r in log_rows]

            self.send_json(
                HTTPStatus.OK,
                {
                    "products": products,
                    "summary": {
                        "total_products": len(products),
                        "total_units": total_units,
                        "total_value": total_value,
                        "low_stock_count": len(low_stock_alerts),
                    },
                    "low_stock_alerts": low_stock_alerts,
                    "recent_logs": recent_logs,
                },
            )
        finally:
            conn.close()

    def handle_create_product(self) -> None:
        data = self.read_json_body()
        if data is None:
            return

        pid = str(data.get("id", "")).strip().upper()
        name = str(data.get("name", "")).strip()
        if not pid or not name:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Product ID and Name are required."})
            return

        try:
            quantity = int(data.get("quantity", 0))
            price = float(data.get("price", 0))
            min_threshold = int(data.get("min_threshold", 5))
        except (TypeError, ValueError):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Quantity, price, and min_threshold must be valid numbers."})
            return

        if quantity < 0 or price < 0 or min_threshold < 0:
            self.send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "Quantity, price, and min_threshold must be non-negative."},
            )
            return

        now = utc_now_iso()
        conn = get_db_connection()
        try:
            try:
                conn.execute(
                    """
                    INSERT INTO products (id, name, quantity, price, min_threshold, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (pid, name, quantity, price, min_threshold, now),
                )
            except sqlite3.IntegrityError:
                self.send_json(HTTPStatus.CONFLICT, {"error": f"Product ID '{pid}' already exists."})
                return

            conn.execute(
                """
                INSERT INTO stock_logs (product_id, action, delta, previous_qty, new_qty, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (pid, "PRODUCT_CREATE", quantity, 0, quantity, f"Created product {name}", now),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
            self.send_json(HTTPStatus.CREATED, {"product": serialize_product(row)})
        finally:
            conn.close()

    def handle_update_stock(self, pid: str) -> None:
        data = self.read_json_body()
        if data is None:
            return

        operation = str(data.get("operation", "")).strip().lower()
        if operation not in ("add", "remove"):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Operation must be 'add' or 'remove'."})
            return

        try:
            amount = int(data.get("amount", 0))
        except (TypeError, ValueError):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Amount must be a positive integer."})
            return

        if amount <= 0:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Amount must be greater than zero."})
            return

        note = str(data.get("note", "")).strip()
        conn = get_db_connection()
        try:
            row = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
            if row is None:
                self.send_json(HTTPStatus.NOT_FOUND, {"error": f"Product '{pid}' not found."})
                return

            prev_qty = row["quantity"]
            delta = amount if operation == "add" else -amount
            new_qty = prev_qty + delta
            if new_qty < 0:
                self.send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": f"Cannot remove {amount} units; only {prev_qty} in stock."},
                )
                return

            now = utc_now_iso()
            conn.execute(
                "UPDATE products SET quantity = ?, updated_at = ? WHERE id = ?",
                (new_qty, now, pid),
            )
            conn.execute(
                "INSERT INTO stock_logs (product_id, action, delta, previous_qty, new_qty, note, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    pid,
                    "STOCK_ADD" if operation == "add" else "STOCK_REMOVE",
                    delta,
                    prev_qty,
                    new_qty,
                    note,
                    now,
                ),
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
            self.send_json(HTTPStatus.OK, {"product": serialize_product(updated)})
        finally:
            conn.close()

    def handle_update_threshold(self, pid: str) -> None:
        data = self.read_json_body()
        if data is None:
            return

        try:
            min_threshold = int(data.get("min_threshold"))
        except (TypeError, ValueError):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "min_threshold must be a non-negative integer."})
            return

        if min_threshold < 0:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "min_threshold cannot be negative."})
            return

        conn = get_db_connection()
        try:
            row = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
            if row is None:
                self.send_json(HTTPStatus.NOT_FOUND, {"error": f"Product '{pid}' not found."})
                return

            old_threshold = row["min_threshold"]
            qty = row["quantity"]
            now = utc_now_iso()
            conn.execute(
                "UPDATE products SET min_threshold = ?, updated_at = ? WHERE id = ?",
                (min_threshold, now, pid),
            )
            conn.execute(
                "INSERT INTO stock_logs (product_id, action, delta, previous_qty, new_qty, note, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    pid,
                    "THRESHOLD_UPDATE",
                    0,
                    qty,
                    qty,
                    f"Threshold changed from {old_threshold} to {min_threshold}",
                    now,
                ),
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
            self.send_json(HTTPStatus.OK, {"product": serialize_product(updated)})
        finally:
            conn.close()


def run_server() -> None:
    init_db()
    server = ThreadingHTTPServer((HOST, PORT), InventoryRequestHandler)
    print(f"Cloud-Based Inventory Management running at http://localhost:{PORT}", flush=True)
    print(f"Persistent SQLite database: {DB_PATH}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Cloud-Based Inventory Management server...", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    run_server()
