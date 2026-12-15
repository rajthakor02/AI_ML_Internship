# Inventory Tracker with SQLite

A small, local Python application for tracking office IT accessories. It uses Python's built-in `sqlite3` module; no third-party packages are needed. The SQLite database (`inventory.db`) is created beside the Python file the first time the app runs and persists between runs.

## Table design

| Column | SQLite type | Purpose |
| --- | --- | --- |
| `item_id` | `TEXT PRIMARY KEY` | Unique item identifier; duplicate IDs are rejected. |
| `item_name` | `TEXT NOT NULL` | Item description. |
| `category` | `TEXT NOT NULL` | Item category. |
| `quantity` | `INTEGER NOT NULL` | Current stock; constrained to non-negative values. |
| `minimum_quantity` | `INTEGER NOT NULL` | Reorder threshold; constrained to non-negative values. |

All user-provided values in SQL statements use `?` parameters. Successful inserts and updates are committed immediately.

## Run the application

From this folder, run:

```bash
python inventory_tracker.py
```

Use the menu to add items, receive or issue stock, show all stock, or generate the low-stock report. For a stock change, enter a positive integer to receive stock or a negative integer to issue it. Changes that would make stock negative are refused. Enter `5` to exit; the database remains saved for the next run.

## Sample records

`sample_inventory.csv` contains starter data. To enter it, start the app and use **1. Add item** for each row. The database is intentionally created empty so sample records are only added when requested. These records yield two low-stock items:

| ID | Name | Category | Quantity | Minimum |
| --- | --- | --- | ---: | ---: |
| KB-001 | USB Keyboard | Keyboard | 12 | 5 |
| MS-001 | Wireless Mouse | Mouse | 3 | 5 |
| MN-001 | 24-inch Monitor | Monitor | 2 | 2 |
| HD-001 | USB-C Hub | Adapter | 8 | 3 |

## Example evidence

With the sample rows entered, choose **2. Receive or issue stock**, enter `MS-001`, then enter `2`:

```text
Stock updated. New quantity: 5.
```

Choose **4. Low-stock report** afterward. The mouse remains in the report because the threshold is inclusive (`quantity <= minimum_quantity`):

```text
Low-stock items (quantity <= minimum):
ID           Name                     Category         Quantity  Minimum
------------------------------------------------------------------------
MN-001       24-inch Monitor          Monitor                 2        2
MS-001       Wireless Mouse           Mouse                   5        5
```

## Validation behavior

- Negative or non-integer item quantities and minimum quantities are rejected.
- Duplicate item IDs produce a clear message without replacing the existing record.
- Updating an unknown item produces a not-found message.
- Issuing more stock than is available is refused.
- The low-stock report includes only items at or below their minimum quantity.
