"""Local SQLite inventory tracker for office IT accessories."""

from pathlib import Path
import sqlite3

DB_FILE = Path(__file__).resolve().parent / "inventory.db"


def connect_db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS inventory (
            item_id TEXT PRIMARY KEY,
            item_name TEXT NOT NULL,
            category TEXT NOT NULL,
            quantity INTEGER NOT NULL CHECK (quantity >= 0),
            minimum_quantity INTEGER NOT NULL CHECK (minimum_quantity >= 0)
        )
    """)
    return conn


def _valid_quantity(value, label="Quantity"):
    # Reject floats, booleans, negatives, and non-numeric input.
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a non-negative integer.")
    try:
        result = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a non-negative integer.")
    if str(value).strip() != str(result) or result < 0:
        raise ValueError(f"{label} must be a non-negative integer.")
    return result


def add_item(conn, item_id, item_name, category, quantity, minimum_quantity):
    item_id, item_name, category = item_id.strip(), item_name.strip(), category.strip()
    if not item_id or not item_name or not category:
        raise ValueError("Item ID, item name, and category cannot be blank.")
    quantity = _valid_quantity(quantity)
    minimum_quantity = _valid_quantity(minimum_quantity, "Minimum quantity")
    try:
        conn.execute(
            "INSERT INTO inventory (item_id, item_name, category, quantity, minimum_quantity) VALUES (?, ?, ?, ?, ?)",
            (item_id, item_name, category, quantity, minimum_quantity),
        )
        conn.commit()
        return f"Added item {item_id}."
    except sqlite3.IntegrityError:
        return f"Item ID '{item_id}' already exists. Choose a unique ID."


def list_items(conn):
    return conn.execute("SELECT * FROM inventory ORDER BY item_id").fetchall()


def update_stock(conn, item_id, change):
    """Apply a signed stock change: positive to receive, negative to issue."""
    if isinstance(change, bool):
        raise ValueError("Stock change must be a non-zero integer.")
    try:
        parsed = int(change)
    except (TypeError, ValueError):
        raise ValueError("Stock change must be a non-zero integer.")
    if str(change).strip() != str(parsed) or parsed == 0:
        raise ValueError("Stock change must be a non-zero integer.")
    current = conn.execute("SELECT quantity FROM inventory WHERE item_id = ?", (item_id.strip(),)).fetchone()
    if current is None:
        return f"Item ID '{item_id}' was not found."
    new_quantity = current["quantity"] + parsed
    if new_quantity < 0:
        return f"Cannot issue {-parsed} items; only {current['quantity']} in stock."
    conn.execute("UPDATE inventory SET quantity = ? WHERE item_id = ?", (new_quantity, item_id.strip()))
    conn.commit()
    return f"Stock updated. New quantity: {new_quantity}."


def low_stock_report(conn):
    return conn.execute(
        "SELECT * FROM inventory WHERE quantity <= minimum_quantity ORDER BY item_id"
    ).fetchall()


def show_items(rows):
    if not rows:
        print("No items found.")
        return
    print(f"{'ID':<12} {'Name':<24} {'Category':<16} {'Quantity':>8} {'Minimum':>8}")
    print("-" * 72)
    for row in rows:
        print(f"{row['item_id']:<12} {row['item_name']:<24} {row['category']:<16} {row['quantity']:>8} {row['minimum_quantity']:>8}")


def main():
    conn = connect_db()
    try:
        while True:
            print("\nInventory Tracker\n1. Add item\n2. Receive or issue stock\n3. Show all stock\n4. Low-stock report\n5. Exit")
            choice = input("Choose an option: ").strip()
            try:
                if choice == "1":
                    print(add_item(conn, input("Item ID: "), input("Item name: "), input("Category: "),
                                    input("Starting quantity: "), input("Minimum quantity: ")))
                elif choice == "2":
                    print("Enter a positive number to receive stock, or a negative number to issue stock.")
                    print(update_stock(conn, input("Item ID: "), input("Stock change: ")))
                elif choice == "3":
                    show_items(list_items(conn))
                elif choice == "4":
                    print("Low-stock items (quantity <= minimum):")
                    show_items(low_stock_report(conn))
                elif choice == "5":
                    print("Goodbye.")
                    break
                else:
                    print("Choose an option from 1 to 5.")
            except ValueError as exc:
                print(f"Invalid input: {exc}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
