from __future__ import annotations

import sqlite3
from pathlib import Path

from . import config
from .models import Order, OrderItem


SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    order_number TEXT PRIMARY KEY,
    order_date TEXT,
    customer_name TEXT,
    customer_surname TEXT,
    status TEXT,
    total_price REAL,
    gross_amount REAL,
    cargo_provider TEXT,
    cargo_tracking TEXT,
    raw TEXT
);
CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_number TEXT,
    sku TEXT,
    product_name TEXT,
    barcode TEXT,
    quantity INTEGER,
    price REAL,
    discount REAL,
    commission REAL,
    cargo_cost REAL,
    merchant_sku_id TEXT,
    FOREIGN KEY(order_number) REFERENCES orders(order_number)
);
CREATE TABLE IF NOT EXISTS cargo_costs (
    sku TEXT PRIMARY KEY,
    avg_cargo_cost REAL,
    sample_count INTEGER,
    updated_at TEXT
);
"""


def get_conn(db_path: Path | None = None) -> sqlite3.Connection:
    db_path = db_path or config.DB_FILE
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)
    return conn


def save_order(conn: sqlite3.Connection, order: Order) -> None:
    import json

    conn.execute(
        """
        INSERT OR REPLACE INTO orders
        (order_number, order_date, customer_name, customer_surname, status,
         total_price, gross_amount, cargo_provider, cargo_tracking, raw)
        VALUES (?,?,?,?,?,?,?,?,?,?)
        """,
        (
            order.order_number,
            order.order_date,
            order.customer_name,
            order.customer_surname,
            order.status,
            order.total_price,
            order.gross_amount,
            order.cargo_provider,
            order.cargo_tracking,
            json.dumps(order.raw, ensure_ascii=False),
        ),
    )
    conn.execute("DELETE FROM order_items WHERE order_number=?", (order.order_number,))
    for item in order.items:
        conn.execute(
            """
            INSERT INTO order_items
            (order_number, sku, product_name, barcode, quantity, price,
             discount, commission, cargo_cost, merchant_sku_id)
            VALUES (?,?,?,?,?,?,?,?,?,?)
            """,
            (
                order.order_number,
                item.sku,
                item.product_name,
                item.barcode,
                item.quantity,
                item.price,
                item.discount,
                item.commission,
                item.cargo_cost,
                item.merchant_sku_id,
            ),
        )


def save_orders(conn: sqlite3.Connection, orders: list[Order]) -> None:
    for o in orders:
        save_order(conn, o)
    conn.commit()


def historical_cargo_costs(conn: sqlite3.Connection) -> dict[str, float]:

    cur = conn.execute(
        "SELECT sku, AVG(cargo_cost) FROM order_items "
        "WHERE cargo_cost > 0 GROUP BY sku"
    )
    return {sku: round(avg, 2) for sku, avg in cur.fetchall()}


def sku_profit_analysis(conn: sqlite3.Connection) -> list[dict]:

    cur = conn.execute(
        """
        SELECT sku, product_name,
               SUM(quantity) AS qty,
               SUM((price - discount) * quantity) AS revenue,
               SUM(commission * quantity) AS commission,
               SUM(cargo_cost * quantity) AS cargo
        FROM order_items
        GROUP BY sku, product_name
        ORDER BY revenue DESC
        """
    )
    cols = ["sku", "product_name", "qty", "revenue", "commission", "cargo"]
    return [dict(zip(cols, row)) for row in cur.fetchall()]
