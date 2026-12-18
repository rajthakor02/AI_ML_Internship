"""Practical 7: Inventory and Order Processing using SQLite."""

from __future__ import annotations

import argparse
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Sequence

VALID_ORDER_STATUSES = {"PLACED", "CANCELLED"}
DEFAULT_LOW_STOCK_THRESHOLD = 5


class InventoryOrderSystem:
    """SQLite-backed shop inventory and atomic order processing system."""

    def __init__(self, db_path: str | Path = "inventory.db") -> None:
        self.db_path = str(db_path)
        self.conn = sqlite3.connect(self.db_path, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.initialize_schema()

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self.conn.close()

    def __enter__(self) -> InventoryOrderSystem:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Cursor]:
        """Execute database operations inside an explicit atomic SQLite transaction."""
        cursor = self.conn.cursor()
        cursor.execute("BEGIN IMMEDIATE;")
        try:
            yield cursor
            self.conn.execute("COMMIT;")
        except Exception:
            self.conn.execute("ROLLBACK;")
            raise
        finally:
            cursor.close()

    def initialize_schema(self) -> None:
        """Create products, orders, and order_items tables with integrity constraints."""
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sku TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                unit_price REAL NOT NULL CHECK (unit_price > 0),
                stock INTEGER NOT NULL CHECK (stock >= 0),
                low_stock_threshold INTEGER NOT NULL DEFAULT 5 CHECK (low_stock_threshold >= 0),
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_name TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PLACED' CHECK (status IN ('PLACED', 'CANCELLED')),
                total_amount REAL NOT NULL DEFAULT 0 CHECK (total_amount >= 0),
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                cancelled_at TEXT
            );

            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                unit_price REAL NOT NULL CHECK (unit_price > 0),
                FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
                FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE RESTRICT,
                UNIQUE (order_id, product_id)
            );
            """
        )

    @staticmethod
    def _clean_sku(sku: str) -> str:
        cleaned = sku.strip().upper()
        if not cleaned:
            raise ValueError("Product SKU cannot be empty.")
        return cleaned

    @staticmethod
    def _validate_positive_int(value: int, field_name: str) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{field_name} must be a positive integer.")
        return value

    @staticmethod
    def _validate_non_negative_int(value: int, field_name: str) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{field_name} must be a non-negative integer.")
        return value

    # ------------------------------------------------------------------
    # Product Management
    # ------------------------------------------------------------------

    def add_product(
        self,
        sku: str,
        name: str,
        unit_price: float,
        stock: int,
        low_stock_threshold: int = DEFAULT_LOW_STOCK_THRESHOLD,
    ) -> dict:
        """Add a new product to inventory."""
        clean_sku = self._clean_sku(sku)
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Product name cannot be empty.")
        if unit_price <= 0:
            raise ValueError("Unit price must be greater than 0.")
        self._validate_non_negative_int(stock, "Initial stock")
        self._validate_non_negative_int(low_stock_threshold, "Low stock threshold")

        try:
            with self.transaction() as cur:
                cur.execute(
                    """
                    INSERT INTO products (sku, name, unit_price, stock, low_stock_threshold)
                    VALUES (?, ?, ?, ?, ?);
                    """,
                    (clean_sku, clean_name, round(float(unit_price), 2), stock, low_stock_threshold),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"Product with SKU '{clean_sku}' already exists.") from exc

        return self.get_product(clean_sku)

    def get_product(self, sku: str) -> dict:
        """Fetch a single product by SKU."""
        clean_sku = self._clean_sku(sku)
        row = self.conn.execute(
            """
            SELECT id, sku, name, unit_price, stock, low_stock_threshold, created_at, updated_at
            FROM products
            WHERE sku = ?;
            """,
            (clean_sku,),
        ).fetchone()
        if row is None:
            raise ValueError(f"Product '{clean_sku}' not found.")
        return dict(row)

    def list_products(self) -> list[dict]:
        """Return all products ordered by SKU."""
        rows = self.conn.execute(
            """
            SELECT id, sku, name, unit_price, stock, low_stock_threshold, created_at, updated_at
            FROM products
            ORDER BY sku ASC;
            """
        ).fetchall()
        return [dict(row) for row in rows]

    def update_product(
        self,
        sku: str,
        name: str | None = None,
        unit_price: float | None = None,
        low_stock_threshold: int | None = None,
    ) -> dict:
        """Update product details (name, unit price, or low stock threshold)."""
        product = self.get_product(sku)
        updates: list[str] = []
        params: list[object] = []

        if name is not None:
            clean_name = name.strip()
            if not clean_name:
                raise ValueError("Product name cannot be empty.")
            updates.append("name = ?")
            params.append(clean_name)

        if unit_price is not None:
            if unit_price <= 0:
                raise ValueError("Unit price must be greater than 0.")
            updates.append("unit_price = ?")
            params.append(round(float(unit_price), 2))

        if low_stock_threshold is not None:
            self._validate_non_negative_int(low_stock_threshold, "Low stock threshold")
            updates.append("low_stock_threshold = ?")
            params.append(low_stock_threshold)

        if not updates:
            raise ValueError("At least one field must be provided to update.")

        updates.append("updated_at = datetime('now')")
        params.append(product["id"])

        with self.transaction() as cur:
            cur.execute(f"UPDATE products SET {', '.join(updates)} WHERE id = ?;", params)

        return self.get_product(product["sku"])

    def restock_product(self, sku: str, quantity: int) -> dict:
        """Increase stock for an existing product by a positive quantity."""
        clean_sku = self._clean_sku(sku)
        self._validate_positive_int(quantity, "Restock quantity")

        with self.transaction() as cur:
            cur.execute(
                """
                UPDATE products
                SET stock = stock + ?, updated_at = datetime('now')
                WHERE sku = ?;
                """,
                (quantity, clean_sku),
            )
            if cur.rowcount == 0:
                raise ValueError(f"Product '{clean_sku}' not found.")

        return self.get_product(clean_sku)

    # ------------------------------------------------------------------
    # Order Processing (Atomic All-or-Nothing & Single-Restore Cancel)
    # ------------------------------------------------------------------

    def place_order(self, customer_name: str, items: Sequence[tuple[str, int]]) -> dict:
        """Place an order atomically.

        Stock is reduced only if every item is available; if any item fails
        availability or constraints, the transaction rolls back completely.
        """
        clean_customer = customer_name.strip()
        if not clean_customer:
            raise ValueError("Customer name cannot be empty.")
        if not items:
            raise ValueError("Order must contain at least one item.")

        merged_quantities: dict[str, int] = {}
        for raw_sku, qty in items:
            clean_sku = self._clean_sku(raw_sku)
            self._validate_positive_int(qty, f"Quantity for '{clean_sku}'")
            merged_quantities[clean_sku] = merged_quantities.get(clean_sku, 0) + qty

        with self.transaction() as cur:
            cur.execute(
                """
                INSERT INTO orders (customer_name, status, total_amount)
                VALUES (?, 'PLACED', 0);
                """,
                (clean_customer,),
            )
            order_id = cur.lastrowid
            total_amount = 0.0

            for clean_sku, qty in merged_quantities.items():
                product_row = cur.execute(
                    """
                    SELECT id, sku, name, unit_price, stock
                    FROM products
                    WHERE sku = ?;
                    """,
                    (clean_sku,),
                ).fetchone()

                if product_row is None:
                    raise ValueError(f"Product '{clean_sku}' not found.")

                try:
                    cur.execute(
                        """
                        UPDATE products
                        SET stock = stock - ?, updated_at = datetime('now')
                        WHERE id = ?;
                        """,
                        (qty, product_row["id"]),
                    )
                except sqlite3.IntegrityError as exc:
                    raise ValueError(
                        f"Insufficient stock for '{clean_sku}' ({product_row['name']}): "
                        f"requested {qty}, available {product_row['stock']}."
                    ) from exc

                unit_price = float(product_row["unit_price"])
                total_amount += unit_price * qty

                cur.execute(
                    """
                    INSERT INTO order_items (order_id, product_id, quantity, unit_price)
                    VALUES (?, ?, ?, ?);
                    """,
                    (order_id, product_row["id"], qty, unit_price),
                )

            cur.execute(
                """
                UPDATE orders
                SET total_amount = ?
                WHERE id = ?;
                """,
                (round(total_amount, 2), order_id),
            )

        return self.get_order(order_id)

    def cancel_order(self, order_id: int) -> dict:
        """Cancel a placed order and restore its item stock exactly once."""
        self._validate_positive_int(order_id, "Order ID")

        with self.transaction() as cur:
            order_row = cur.execute(
                """
                SELECT id, status
                FROM orders
                WHERE id = ?;
                """,
                (order_id,),
            ).fetchone()

            if order_row is None:
                raise ValueError(f"Order #{order_id} not found.")
            if order_row["status"] != "PLACED":
                raise ValueError(f"Order #{order_id} is already cancelled.")

            order_items = cur.execute(
                """
                SELECT product_id, quantity
                FROM order_items
                WHERE order_id = ?;
                """,
                (order_id,),
            ).fetchall()

            for item in order_items:
                cur.execute(
                    """
                    UPDATE products
                    SET stock = stock + ?, updated_at = datetime('now')
                    WHERE id = ?;
                    """,
                    (item["quantity"], item["product_id"]),
                )

            cur.execute(
                """
                UPDATE orders
                SET status = 'CANCELLED', cancelled_at = datetime('now')
                WHERE id = ? AND status = 'PLACED';
                """,
                (order_id,),
            )
            if cur.rowcount != 1:
                raise ValueError(f"Order #{order_id} could not be cancelled.")

        return self.get_order(order_id)

    def get_order(self, order_id: int) -> dict:
        """Fetch an order along with its line items."""
        self._validate_positive_int(order_id, "Order ID")
        order_row = self.conn.execute(
            """
            SELECT id, customer_name, status, total_amount, created_at, cancelled_at
            FROM orders
            WHERE id = ?;
            """,
            (order_id,),
        ).fetchone()
        if order_row is None:
            raise ValueError(f"Order #{order_id} not found.")

        item_rows = self.conn.execute(
            """
            SELECT
                oi.id,
                p.sku,
                p.name AS product_name,
                oi.quantity,
                oi.unit_price,
                ROUND(oi.quantity * oi.unit_price, 2) AS line_total
            FROM order_items oi
            INNER JOIN products p ON p.id = oi.product_id
            WHERE oi.order_id = ?
            ORDER BY oi.id ASC;
            """,
            (order_id,),
        ).fetchall()

        order = dict(order_row)
        order["items"] = [dict(row) for row in item_rows]
        return order

    def list_orders(self, status: str | None = None) -> list[dict]:
        """List orders with item counts using GROUP BY, optionally filtered by status."""
        query = """
            SELECT
                o.id,
                o.customer_name,
                o.status,
                o.total_amount,
                COUNT(oi.id) AS distinct_items,
                COALESCE(SUM(oi.quantity), 0) AS total_units,
                o.created_at,
                o.cancelled_at
            FROM orders o
            LEFT JOIN order_items oi ON oi.order_id = o.id
        """
        params: list[object] = []
        if status is not None:
            clean_status = status.strip().upper()
            if clean_status not in VALID_ORDER_STATUSES:
                raise ValueError(f"Invalid status '{status}'. Expected PLACED or CANCELLED.")
            query += " WHERE o.status = ?"
            params.append(clean_status)

        query += """
            GROUP BY o.id, o.customer_name, o.status, o.total_amount, o.created_at, o.cancelled_at
            ORDER BY o.id ASC;
        """
        rows = self.conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Reporting Queries (GROUP BY)
    # ------------------------------------------------------------------

    def get_low_stock_report(self, threshold: int | None = None) -> list[dict]:
        """Return products at or below stock threshold, aggregated with GROUP BY."""
        if threshold is not None:
            self._validate_non_negative_int(threshold, "Threshold")
            condition = "p.stock <= ?"
            params: tuple[object, ...] = (threshold,)
        else:
            condition = "p.stock <= p.low_stock_threshold"
            params = ()

        rows = self.conn.execute(
            f"""
            SELECT
                p.id,
                p.sku,
                p.name,
                p.unit_price,
                p.stock,
                p.low_stock_threshold,
                COALESCE(SUM(CASE WHEN o.status = 'PLACED' THEN oi.quantity ELSE 0 END), 0) AS units_sold
            FROM products p
            LEFT JOIN order_items oi ON oi.product_id = p.id
            LEFT JOIN orders o ON o.id = oi.order_id
            WHERE {condition}
            GROUP BY p.id, p.sku, p.name, p.unit_price, p.stock, p.low_stock_threshold
            ORDER BY p.stock ASC, p.sku ASC;
            """,
            params,
        ).fetchall()
        return [dict(row) for row in rows]

    def get_best_selling_products(self, limit: int | None = None) -> list[dict]:
        """Return products ranked by total units sold in active (PLACED) orders using GROUP BY."""
        query = """
            SELECT
                p.id,
                p.sku,
                p.name,
                p.unit_price,
                p.stock AS current_stock,
                SUM(oi.quantity) AS total_units_sold,
                COUNT(DISTINCT o.id) AS order_count,
                ROUND(SUM(oi.quantity * oi.unit_price), 2) AS total_revenue
            FROM order_items oi
            INNER JOIN orders o ON o.id = oi.order_id
            INNER JOIN products p ON p.id = oi.product_id
            WHERE o.status = 'PLACED'
            GROUP BY p.id, p.sku, p.name, p.unit_price, p.stock
            ORDER BY total_units_sold DESC, total_revenue DESC, p.sku ASC
        """
        params: tuple[object, ...] = ()
        if limit is not None:
            self._validate_positive_int(limit, "Limit")
            query += " LIMIT ?"
            params = (limit,)

        rows = self.conn.execute(query + ";", params).fetchall()
        return [dict(row) for row in rows]


# ----------------------------------------------------------------------
# Formatting Helpers
# ----------------------------------------------------------------------


def print_products(products: list[dict]) -> None:
    """Display inventory products in a formatted table."""
    if not products:
        print("No products found.")
        return

    print(f"\n{'SKU':<10} {'Name':<22} {'Price':>10} {'Stock':>8} {'Threshold':>10}")
    print("-" * 64)
    for item in products:
        print(
            f"{item['sku']:<10} {item['name']:<22} {item['unit_price']:>10.2f} "
            f"{item['stock']:>8} {item['low_stock_threshold']:>10}"
        )


def print_order(order: dict) -> None:
    """Display a single order with its line items."""
    print(f"\nOrder #{order['id']} | Customer: {order['customer_name']} | Status: {order['status']}")
    print(f"{'SKU':<10} {'Product':<22} {'Qty':>6} {'Price':>10} {'Line Total':>12}")
    print("-" * 64)
    for item in order["items"]:
        print(
            f"{item['sku']:<10} {item['product_name']:<22} {item['quantity']:>6} "
            f"{item['unit_price']:>10.2f} {item['line_total']:>12.2f}"
        )
    print("-" * 64)
    print(f"{'Total Amount:':>51} {order['total_amount']:>12.2f}")


def print_low_stock_report(rows: list[dict]) -> None:
    """Display the low stock report."""
    print("\n--- Low Stock Report ---")
    if not rows:
        print("All products have sufficient stock.")
        return

    print(f"{'SKU':<10} {'Name':<22} {'Stock':>8} {'Threshold':>10} {'Units Sold':>12}")
    print("-" * 66)
    for row in rows:
        print(
            f"{row['sku']:<10} {row['name']:<22} {row['stock']:>8} "
            f"{row['low_stock_threshold']:>10} {row['units_sold']:>12}"
        )


def print_best_selling_report(rows: list[dict]) -> None:
    """Display the best-selling products report."""
    print("\n--- Best Selling Products ---")
    if not rows:
        print("No active sales recorded yet.")
        return

    print(f"{'SKU':<10} {'Name':<22} {'Units Sold':>10} {'Orders':>8} {'Revenue':>12} {'Stock':>8}")
    print("-" * 74)
    for row in rows:
        print(
            f"{row['sku']:<10} {row['name']:<22} {row['total_units_sold']:>10} "
            f"{row['order_count']:>8} {row['total_revenue']:>12.2f} {row['current_stock']:>8}"
        )


# ----------------------------------------------------------------------
# Automated Tests & Demo
# ----------------------------------------------------------------------


def run_tests() -> None:
    """Run automated tests covering all Practical 7 rules and edge cases."""
    with InventoryOrderSystem(":memory:") as shop:
        # 1. Manage products
        shop.add_product("SKU01", "Wireless Mouse", 750.0, stock=10, low_stock_threshold=4)
        shop.add_product("SKU02", "Mechanical Keyboard", 2500.0, stock=5, low_stock_threshold=3)
        shop.add_product("SKU03", "USB-C Hub", 1200.0, stock=2, low_stock_threshold=3)
        shop.add_product("SKU04", "Webcam HD", 1800.0, stock=8, low_stock_threshold=2)

        shop.update_product("SKU01", name="Ergonomic Mouse", unit_price=800.0)
        p1 = shop.get_product("SKU01")
        assert p1["name"] == "Ergonomic Mouse"
        assert p1["unit_price"] == 800.0

        shop.restock_product("SKU04", 2)
        assert shop.get_product("SKU04")["stock"] == 10

        # 2. Verify CHECK constraint directly prevents negative stock
        try:
            shop.conn.execute("UPDATE products SET stock = -1 WHERE sku = 'SKU01';")
            raise AssertionError("Expected CHECK constraint (stock >= 0) to reject negative stock.")
        except sqlite3.IntegrityError:
            pass

        # 3. Test failing order (REQUIRED TEST CASE: 2 available + 1 unavailable changes no stock)
        before_stocks = {p["sku"]: p["stock"] for p in shop.list_products()}
        try:
            shop.place_order(
                "Riya Sharma",
                [
                    ("SKU01", 3),  # available (10 >= 3)
                    ("SKU02", 2),  # available (5 >= 2)
                    ("SKU03", 5),  # unavailable (2 < 5)
                ],
            )
            raise AssertionError("Expected order with 1 unavailable item to fail and roll back.")
        except ValueError:
            pass

        after_stocks = {p["sku"]: p["stock"] for p in shop.list_products()}
        assert after_stocks == before_stocks, "Failing order must not change any product stock."
        assert shop.list_orders() == [], "Failing order must not leave any order row behind."

        # 4. Successful multi-item order (including merged duplicate SKUs in one order)
        order1 = shop.place_order(
            "Aarav Patel",
            [
                ("SKU01", 4),
                ("SKU01", 3),  # total 7 -> SKU01 stock 10 -> 3 (triggers low stock)
                ("SKU02", 3),  # SKU02 stock 5 -> 2 (triggers low stock)
            ],
        )
        assert order1["status"] == "PLACED"
        assert order1["total_amount"] == round(7 * 800.0 + 3 * 2500.0, 2)
        assert shop.get_product("SKU01")["stock"] == 3
        assert shop.get_product("SKU02")["stock"] == 2

        # Second active order
        order2 = shop.place_order(
            "Neha Verma",
            [
                ("SKU02", 1),  # SKU02 stock 2 -> 1
                ("SKU04", 4),  # SKU04 stock 10 -> 6
            ],
        )
        assert order2["status"] == "PLACED"
        assert shop.get_product("SKU02")["stock"] == 1
        assert shop.get_product("SKU04")["stock"] == 6

        # Third order (will be cancelled to test single-restore rule)
        order3 = shop.place_order(
            "Kabir Mehta",
            [
                ("SKU04", 5),  # SKU04 stock 6 -> 1
                ("SKU03", 1),  # SKU03 stock 2 -> 1
            ],
        )
        assert shop.get_product("SKU04")["stock"] == 1
        assert shop.get_product("SKU03")["stock"] == 1

        # 5. Cancel order restores stock exactly once
        cancelled = shop.cancel_order(order3["id"])
        assert cancelled["status"] == "CANCELLED"
        assert cancelled["cancelled_at"] is not None
        assert shop.get_product("SKU04")["stock"] == 6
        assert shop.get_product("SKU03")["stock"] == 2

        # Cancelling the same order again must fail and must NOT restore stock twice
        try:
            shop.cancel_order(order3["id"])
            raise AssertionError("Expected second cancellation of the same order to fail.")
        except ValueError:
            pass
        assert shop.get_product("SKU04")["stock"] == 6
        assert shop.get_product("SKU03")["stock"] == 2

        # 6. Low stock report (GROUP BY)
        # Thresholds: SKU01 (3 <= 4), SKU02 (1 <= 3), SKU03 (2 <= 3); SKU04 (6 > 2) excluded
        low_stock = {row["sku"]: row for row in shop.get_low_stock_report()}
        assert set(low_stock.keys()) == {"SKU01", "SKU02", "SKU03"}
        assert low_stock["SKU01"]["units_sold"] == 7
        assert low_stock["SKU02"]["units_sold"] == 4
        assert low_stock["SKU03"]["units_sold"] == 0  # order3 was cancelled

        # 7. Best selling products report (GROUP BY, excludes cancelled orders)
        best_sellers = shop.get_best_selling_products()
        assert [row["sku"] for row in best_sellers] == ["SKU01", "SKU02", "SKU04"]
        assert best_sellers[0]["total_units_sold"] == 7
        assert best_sellers[0]["total_revenue"] == 5600.0
        assert best_sellers[1]["total_units_sold"] == 4
        assert best_sellers[1]["order_count"] == 2
        assert best_sellers[2]["total_units_sold"] == 4
        assert best_sellers[2]["total_revenue"] == 7200.0

    print("All Practical 7 inventory & order tests passed!")


def run_demo(db_path: str | Path = ":memory:") -> None:
    """Demonstrate inventory management, atomic rollback, cancellation, and reports."""
    with InventoryOrderSystem(db_path) as shop:
        shop.add_product("P101", "Laptop Stand", 1500.0, stock=8, low_stock_threshold=3)
        shop.add_product("P102", "USB Keyboard", 900.0, stock=5, low_stock_threshold=3)
        shop.add_product("P103", "HDMI Cable", 400.0, stock=1, low_stock_threshold=2)

        print("Initial Inventory:")
        print_products(shop.list_products())

        print("\nAttempting failing order (2 available + 1 unavailable)...")
        try:
            shop.place_order("Demo Buyer", [("P101", 2), ("P102", 2), ("P103", 4)])
        except ValueError as exc:
            print(f"Order rejected and rolled back: {exc}")

        print("\nInventory after failed order (unchanged):")
        print_products(shop.list_products())

        order_a = shop.place_order("Ananya Roy", [("P101", 5), ("P102", 3)])
        print_order(order_a)

        order_b = shop.place_order("Vikram Sen", [("P101", 1), ("P103", 1)])
        print_order(order_b)

        print(f"\nCancelling Order #{order_b['id']}...")
        cancelled_b = shop.cancel_order(order_b["id"])
        print_order(cancelled_b)

        print_low_stock_report(shop.get_low_stock_report())
        print_best_selling_report(shop.get_best_selling_products())


def interactive_cli(db_path: str | Path) -> None:
    """Run an interactive terminal menu for Inventory and Order Processing."""
    menu = (
        "\n--- Inventory & Order Processing ---\n"
        "1. Add Product\n"
        "2. Update Product\n"
        "3. Restock Product\n"
        "4. List Products\n"
        "5. Place Order\n"
        "6. Cancel Order\n"
        "7. View Order Details\n"
        "8. List Orders\n"
        "9. Low Stock Report\n"
        "10. Best Selling Products\n"
        "11. Run Built-in Tests\n"
        "0. Exit"
    )

    with InventoryOrderSystem(db_path) as shop:
        while True:
            print(menu)
            choice = input("Select an option: ").strip()

            try:
                if choice == "1":
                    sku = input("SKU (e.g., P101): ")
                    name = input("Product Name: ")
                    price = float(input("Unit Price: "))
                    stock = int(input("Initial Stock: "))
                    threshold_raw = input(
                        f"Low Stock Threshold (default {DEFAULT_LOW_STOCK_THRESHOLD}): "
                    ).strip()
                    threshold = int(threshold_raw) if threshold_raw else DEFAULT_LOW_STOCK_THRESHOLD
                    product = shop.add_product(sku, name, price, stock, threshold)
                    print(f"Added {product['sku']} ({product['name']}) with stock {product['stock']}.")

                elif choice == "2":
                    sku = input("SKU to update: ")
                    name = input("New Name (leave blank to keep): ").strip() or None
                    price_raw = input("New Unit Price (leave blank to keep): ").strip()
                    price = float(price_raw) if price_raw else None
                    threshold_raw = input("New Low Stock Threshold (leave blank to keep): ").strip()
                    threshold = int(threshold_raw) if threshold_raw else None
                    product = shop.update_product(
                        sku, name=name, unit_price=price, low_stock_threshold=threshold
                    )
                    print(
                        f"Updated {product['sku']}: {product['name']}, "
                        f"Price {product['unit_price']:.2f}, Threshold {product['low_stock_threshold']}."
                    )

                elif choice == "3":
                    sku = input("SKU to restock: ")
                    qty = int(input("Quantity to add: "))
                    product = shop.restock_product(sku, qty)
                    print(f"Restocked {product['sku']}. New stock: {product['stock']}.")

                elif choice == "4":
                    print_products(shop.list_products())

                elif choice == "5":
                    customer = input("Customer Name: ")
                    items: list[tuple[str, int]] = []
                    print("Enter items (leave SKU blank when done):")
                    while True:
                        item_sku = input("  Product SKU: ").strip()
                        if not item_sku:
                            break
                        item_qty = int(input("  Quantity: "))
                        items.append((item_sku, item_qty))
                    order = shop.place_order(customer, items)
                    print(f"Order #{order['id']} placed successfully.")
                    print_order(order)

                elif choice == "6":
                    order_id = int(input("Order ID to cancel: "))
                    order = shop.cancel_order(order_id)
                    print(f"Order #{order['id']} cancelled and stock restored.")

                elif choice == "7":
                    order_id = int(input("Order ID: "))
                    print_order(shop.get_order(order_id))

                elif choice == "8":
                    status = input("Filter by status (PLACED/CANCELLED, blank for all): ").strip() or None
                    orders = shop.list_orders(status=status)
                    if not orders:
                        print("No orders found.")
                    else:
                        print(f"\n{'ID':>4} {'Customer':<20} {'Status':<10} {'Items':>6} {'Units':>6} {'Total':>12}")
                        print("-" * 64)
                        for o in orders:
                            print(
                                f"{o['id']:>4} {o['customer_name']:<20} {o['status']:<10} "
                                f"{o['distinct_items']:>6} {o['total_units']:>6} {o['total_amount']:>12.2f}"
                            )

                elif choice == "9":
                    threshold_raw = input("Custom threshold (blank to use product threshold): ").strip()
                    threshold = int(threshold_raw) if threshold_raw else None
                    print_low_stock_report(shop.get_low_stock_report(threshold=threshold))

                elif choice == "10":
                    limit_raw = input("Top N products (blank for all): ").strip()
                    limit = int(limit_raw) if limit_raw else None
                    print_best_selling_report(shop.get_best_selling_products(limit=limit))

                elif choice == "11":
                    run_tests()

                elif choice == "0":
                    print("Goodbye.")
                    break

                else:
                    print("Invalid choice. Please select a valid option.")

            except ValueError as exc:
                print(f"Error: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Practical 7: Inventory and Order Processing")
    parser.add_argument(
        "--db",
        default="inventory.db",
        help="Path to SQLite database file (default: inventory.db)",
    )
    parser.add_argument("--test", action="store_true", help="Run built-in automated tests and exit")
    parser.add_argument("--demo", action="store_true", help="Run an in-memory demonstration and exit")
    args = parser.parse_args()

    if args.test:
        run_tests()
        return

    if args.demo:
        run_tests()
        run_demo(":memory:")
        return

    interactive_cli(args.db)


if __name__ == "__main__":
    main()
