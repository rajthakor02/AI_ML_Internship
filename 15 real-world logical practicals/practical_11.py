"""Practical 11: Price Tracker using requests, BeautifulSoup, SQLite, and Matplotlib."""

from __future__ import annotations

import argparse
import re
import sqlite3
import tempfile
import time
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any, Callable, Iterator, Sequence
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import matplotlib
import requests
from bs4 import BeautifulSoup

matplotlib.use("Agg")
import matplotlib.pyplot as plt

BASE_URL = "https://books.toscrape.com/"
ALLOWED_DOMAINS = {"books.toscrape.com"}
DROP_THRESHOLD_PERCENT = 10.0
DEFAULT_REQUEST_DELAY_SECONDS = 0.5
DEFAULT_TIMEOUT_SECONDS = 10.0

PRICE_NUMBER_PATTERN = re.compile(r"(\d+(?:\.\d+)?)")


def extract_price_value(price_text: str) -> float:
    """Extract numeric price from text such as '£51.77' or 'Â£51.77'."""
    match = PRICE_NUMBER_PATTERN.search(price_text.replace(",", ""))
    if not match:
        raise ValueError(f"Could not parse numeric price from '{price_text}'.")
    return round(float(match.group(1)), 2)


def calculate_drop_percent(previous_price: float, current_price: float) -> float:
    """Return percentage drop from previous_price to current_price (positive means price dropped)."""
    if previous_price <= 0:
        return 0.0
    return ((previous_price - current_price) / previous_price) * 100.0


def parse_books_page(html: str, page_url: str) -> list[dict[str, Any]]:
    """Parse product titles, URLs, and prices from a books.toscrape.com catalog page."""
    soup = BeautifulSoup(html, "html.parser")
    products: list[dict[str, Any]] = []

    for article in soup.select("article.product_pod"):
        link = article.select_one("h3 a")
        price_el = article.select_one("p.price_color")
        if link is None or price_el is None:
            continue

        title = (link.get("title") or link.get_text(strip=True)).strip()
        href = (link.get("href") or "").strip()
        if not title or not href:
            continue

        product_url = urljoin(page_url, href)
        price = extract_price_value(price_el.get_text(strip=True))
        products.append(
            {
                "title": title,
                "product_url": product_url,
                "price": price,
            }
        )

    return products


class PriceTracker:
    """Web price scraper, SQLite history tracker, drop detector, and plotter."""

    def __init__(
        self,
        db_path: str | Path = "price_tracker.db",
        session: Any | None = None,
        request_delay_seconds: float = DEFAULT_REQUEST_DELAY_SECONDS,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        sleep_fn: Callable[[float], None] = time.sleep,
        check_robots: bool = True,
    ) -> None:
        self.db_path = str(db_path)
        self.conn = sqlite3.connect(self.db_path, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.session = session or requests.Session()
        self.request_delay_seconds = request_delay_seconds
        self.timeout_seconds = timeout_seconds
        self.sleep_fn = sleep_fn
        self.check_robots = check_robots
        self.initialize_schema()

    def close(self) -> None:
        """Close the SQLite database connection."""
        self.conn.close()

    def __enter__(self) -> PriceTracker:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Cursor]:
        """Run database writes inside an explicit atomic SQLite transaction."""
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
        """Create normalized products and price_history tables."""
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                product_url TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS price_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                price REAL NOT NULL CHECK (price >= 0),
                recorded_date TEXT NOT NULL,
                recorded_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE,
                UNIQUE (product_id, recorded_date)
            );
            """
        )

    def _verify_permitted_url(self, url: str) -> None:
        """Ensure scraping is restricted to permitted domains and allowed by robots.txt."""
        parsed = urlparse(url)
        domain = parsed.netloc.lower()
        if domain not in ALLOWED_DOMAINS:
            raise ValueError(
                f"Domain '{domain}' is not permitted. Allowed domains: {sorted(ALLOWED_DOMAINS)}"
            )

        if not self.check_robots:
            return

        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        try:
            resp = self.session.get(robots_url, timeout=self.timeout_seconds)
            if resp.status_code == 200:
                rp = RobotFileParser()
                rp.parse(resp.text.splitlines())
                if not rp.can_fetch("*", url):
                    raise ValueError(f"Scraping disallowed by robots.txt for '{url}'.")
        except requests.RequestException:
            # If robots.txt cannot be fetched, domain allowlist still gates the target.
            pass

    def scrape_pages(
        self,
        num_pages: int = 3,
        base_url: str = BASE_URL,
    ) -> list[dict[str, Any]]:
        """Scrape `num_pages` catalog pages politely with pauses between requests."""
        if isinstance(num_pages, bool) or not isinstance(num_pages, int) or num_pages < 1:
            raise ValueError("Number of pages must be a positive integer.")

        self._verify_permitted_url(base_url)

        all_products: list[dict[str, Any]] = []
        seen_urls: set[str] = set()

        for page_num in range(1, num_pages + 1):
            if page_num > 1 and self.request_delay_seconds > 0:
                self.sleep_fn(self.request_delay_seconds)

            page_url = (
                urljoin(base_url, "catalogue/page-1.html")
                if page_num == 1
                else urljoin(base_url, f"catalogue/page-{page_num}.html")
            )
            response = self.session.get(page_url, timeout=self.timeout_seconds)
            response.raise_for_status()
            if not getattr(response, "encoding", None) or response.encoding.lower() == "iso-8859-1":
                response.encoding = "utf-8"

            parsed_items = parse_books_page(response.text, page_url)
            for item in parsed_items:
                if item["product_url"] not in seen_urls:
                    seen_urls.add(item["product_url"])
                    all_products.append(item)

        return all_products

    def record_prices(
        self,
        items: Sequence[dict[str, Any]],
        recorded_date: str | None = None,
        min_drop_percent: float = DROP_THRESHOLD_PERCENT,
    ) -> dict[str, Any]:
        """Store daily price readings (ignoring same-day duplicates) and report >=10% drops."""
        target_date = recorded_date or date.today().isoformat()
        inserted_count = 0
        duplicate_skipped = 0
        drops: list[dict[str, Any]] = []

        with self.transaction() as cur:
            for item in items:
                title = str(item["title"]).strip()
                product_url = str(item["product_url"]).strip()
                new_price = round(float(item["price"]), 2)
                if new_price < 0:
                    raise ValueError(f"Price cannot be negative for '{title}'.")

                product_row = cur.execute(
                    "SELECT id, title FROM products WHERE product_url = ?;",
                    (product_url,),
                ).fetchone()

                if product_row is None:
                    cur.execute(
                        "INSERT INTO products (title, product_url) VALUES (?, ?);",
                        (title, product_url),
                    )
                    product_id = cur.lastrowid
                else:
                    product_id = product_row["id"]

                # Do not store a duplicate reading for the same product and day
                existing_today = cur.execute(
                    """
                    SELECT id FROM price_history
                    WHERE product_id = ? AND recorded_date = ?;
                    """,
                    (product_id, target_date),
                ).fetchone()
                if existing_today is not None:
                    duplicate_skipped += 1
                    continue

                prev_row = cur.execute(
                    """
                    SELECT price, recorded_date
                    FROM price_history
                    WHERE product_id = ? AND recorded_date < ?
                    ORDER BY recorded_date DESC, id DESC
                    LIMIT 1;
                    """,
                    (product_id, target_date),
                ).fetchone()

                cur.execute(
                    """
                    INSERT INTO price_history (product_id, price, recorded_date)
                    VALUES (?, ?, ?);
                    """,
                    (product_id, new_price, target_date),
                )
                inserted_count += 1

                if prev_row is not None:
                    prev_price = float(prev_row["price"])
                    drop_pct = calculate_drop_percent(prev_price, new_price)
                    if round(drop_pct, 6) >= min_drop_percent:
                        drops.append(
                            {
                                "product_id": product_id,
                                "title": title,
                                "product_url": product_url,
                                "previous_date": prev_row["recorded_date"],
                                "previous_price": prev_price,
                                "current_date": target_date,
                                "current_price": new_price,
                                "drop_percent": round(drop_pct, 2),
                            }
                        )

        drops.sort(key=lambda d: (-d["drop_percent"], d["title"]))
        return {
            "recorded_date": target_date,
            "inserted_count": inserted_count,
            "duplicate_skipped": duplicate_skipped,
            "drops": drops,
        }

    def scrape_and_record(
        self,
        num_pages: int = 3,
        recorded_date: str | None = None,
        base_url: str = BASE_URL,
    ) -> dict[str, Any]:
        """Scrape pages from books.toscrape.com, store history, and return price drops."""
        scraped = self.scrape_pages(num_pages=num_pages, base_url=base_url)
        summary = self.record_prices(scraped, recorded_date=recorded_date)
        summary["scraped_count"] = len(scraped)
        return summary

    def list_products(self) -> list[dict[str, Any]]:
        """List tracked products with their latest recorded price and reading count."""
        rows = self.conn.execute(
            """
            SELECT
                p.id,
                p.title,
                p.product_url,
                COUNT(ph.id) AS reading_count,
                MAX(ph.recorded_date) AS latest_date,
                (
                    SELECT ph2.price
                    FROM price_history ph2
                    WHERE ph2.product_id = p.id
                    ORDER BY ph2.recorded_date DESC, ph2.id DESC
                    LIMIT 1
                ) AS latest_price
            FROM products p
            LEFT JOIN price_history ph ON ph.product_id = p.id
            GROUP BY p.id, p.title, p.product_url
            ORDER BY p.id ASC;
            """
        ).fetchall()
        return [dict(r) for r in rows]

    def get_product_history(self, product_query: int | str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Fetch product metadata and chronological price history by product ID or title substring."""
        if isinstance(product_query, int):
            prod = self.conn.execute(
                "SELECT id, title, product_url FROM products WHERE id = ?;",
                (product_query,),
            ).fetchone()
        else:
            cleaned = product_query.strip()
            prod = self.conn.execute(
                "SELECT id, title, product_url FROM products WHERE LOWER(title) = LOWER(?);",
                (cleaned,),
            ).fetchone()
            if prod is None:
                prod = self.conn.execute(
                    "SELECT id, title, product_url FROM products WHERE LOWER(title) LIKE LOWER(?) ORDER BY id ASC LIMIT 1;",
                    (f"%{cleaned}%",),
                ).fetchone()

        if prod is None:
            raise ValueError(f"Tracked product '{product_query}' not found.")

        history_rows = self.conn.execute(
            """
            SELECT recorded_date, price, recorded_at
            FROM price_history
            WHERE product_id = ?
            ORDER BY recorded_date ASC, id ASC;
            """,
            (prod["id"],),
        ).fetchall()
        return dict(prod), [dict(r) for r in history_rows]

    def get_price_drops(self, min_drop_percent: float = DROP_THRESHOLD_PERCENT) -> list[dict[str, Any]]:
        """Compare each product's latest price against its previous stored reading."""
        products = self.conn.execute("SELECT id, title, product_url FROM products;").fetchall()
        drops: list[dict[str, Any]] = []

        for prod in products:
            recent = self.conn.execute(
                """
                SELECT price, recorded_date
                FROM price_history
                WHERE product_id = ?
                ORDER BY recorded_date DESC, id DESC
                LIMIT 2;
                """,
                (prod["id"],),
            ).fetchall()
            if len(recent) < 2:
                continue

            current_price = float(recent[0]["price"])
            previous_price = float(recent[1]["price"])
            drop_pct = calculate_drop_percent(previous_price, current_price)
            if round(drop_pct, 6) >= min_drop_percent:
                drops.append(
                    {
                        "product_id": prod["id"],
                        "title": prod["title"],
                        "product_url": prod["product_url"],
                        "previous_date": recent[1]["recorded_date"],
                        "previous_price": previous_price,
                        "current_date": recent[0]["recorded_date"],
                        "current_price": current_price,
                        "drop_percent": round(drop_pct, 2),
                    }
                )

        drops.sort(key=lambda d: (-d["drop_percent"], d["title"]))
        return drops

    def plot_product_history(
        self,
        product_query: int | str,
        output_path: str | Path = "price_history.png",
    ) -> Path:
        """Plot a product's price history over time using Matplotlib and save as PNG."""
        product, history = self.get_product_history(product_query)
        if not history:
            raise ValueError(f"No price history recorded for '{product['title']}'.")

        dates = [row["recorded_date"] for row in history]
        prices = [row["price"] for row in history]

        fig, ax = plt.subplots(figsize=(8, 4.5))
        ax.plot(dates, prices, marker="o", linewidth=2, color="#1f77b4")
        for x_val, y_val in zip(dates, prices):
            ax.annotate(f"{y_val:.2f}", (x_val, y_val), textcoords="offset points", xytext=(0, 8), ha="center")

        ax.set_title(f"Price History: {product['title']}")
        ax.set_xlabel("Date")
        ax.set_ylabel("Price")
        ax.grid(True, linestyle="--", alpha=0.5)
        fig.autofmt_xdate()

        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_file, dpi=120, bbox_inches="tight")
        plt.close(fig)
        return out_file


# ----------------------------------------------------------------------
# Formatting Helpers
# ----------------------------------------------------------------------


def print_drops(drops: list[dict[str, Any]]) -> None:
    """Display price drops >= 10%."""
    print(f"\n--- Price Drops (>= {DROP_THRESHOLD_PERCENT:.0f}%) ---")
    if not drops:
        print("No price drops of 10% or more detected.")
        return

    print(f"{'Product':<36} {'Prev':>9} {'Curr':>9} {'Drop %':>8}")
    print("-" * 66)
    for d in drops:
        title = d["title"][:34] + ".." if len(d["title"]) > 36 else d["title"]
        print(
            f"{title:<36} {d['previous_price']:>9.2f} {d['current_price']:>9.2f} "
            f"{d['drop_percent']:>7.2f}%"
        )


def print_products(products: list[dict[str, Any]]) -> None:
    """Display tracked products summary."""
    if not products:
        print("No tracked products in database.")
        return

    print(f"\n{'ID':>4} {'Title':<38} {'Latest':>9} {'Date':<12} {'Runs':>5}")
    print("-" * 72)
    for p in products:
        title = p["title"][:36] + ".." if len(p["title"]) > 38 else p["title"]
        latest = f"{p['latest_price']:.2f}" if p["latest_price"] is not None else "-"
        latest_date = p["latest_date"] or "-"
        print(f"{p['id']:>4} {title:<38} {latest:>9} {latest_date:<12} {p['reading_count']:>5}")


# ----------------------------------------------------------------------
# Automated Tests & Demo
# ----------------------------------------------------------------------


def _build_mock_html(books: Sequence[tuple[str, str, float]]) -> str:
    cards = []
    for title, slug, price in books:
        cards.append(
            f"""
            <article class="product_pod">
                <h3><a href="{slug}" title="{title}">{title}</a></h3>
                <div class="product_price">
                    <p class="price_color">£{price:.2f}</p>
                </div>
            </article>
            """
        )
    return f"<html><body><section><ol class='row'>{''.join(cards)}</ol></section></body></html>"


class _MockResponse:
    def __init__(self, status_code: int, text: str) -> None:
        self.status_code = status_code
        self.text = text
        self.encoding = "utf-8"

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


class _MockBooksSession:
    """Simulates multi-page books.toscrape.com responses across runs."""

    def __init__(self, pages: dict[str, str]) -> None:
        self.pages = pages
        self.requested_urls: list[str] = []

    def get(self, url: str, timeout: float | None = None) -> _MockResponse:
        self.requested_urls.append(url)
        if url.endswith("/robots.txt"):
            return _MockResponse(200, "User-agent: *\nAllow: /\n")
        if url in self.pages:
            return _MockResponse(200, self.pages[url])
        return _MockResponse(404, "Not Found")


def run_tests() -> None:
    """Run unit and integration tests for Practical 11."""
    # 1. Price parsing & drop math tests
    assert extract_price_value("Â£51.77") == 51.77
    assert extract_price_value("£100.00") == 100.0
    assert calculate_drop_percent(100.0, 89.0) == 11.0
    assert calculate_drop_percent(100.0, 95.0) == 5.0

    # 2. Multi-page scraping, polite pause, domain guard, duplicate-day guard, and REQUIRED TEST CASE
    day1_pages = {
        "https://books.toscrape.com/catalogue/page-1.html": _build_mock_html(
            [
                ("Clean Code", "clean-code_1/index.html", 100.00),
                ("The Pragmatic Programmer", "pragmatic_2/index.html", 100.00),
            ]
        ),
        "https://books.toscrape.com/catalogue/page-2.html": _build_mock_html(
            [
                ("Fluent Python", "fluent-python_3/index.html", 100.00),
                ("Design Patterns", "design-patterns_4/index.html", 50.00),
            ]
        ),
    }
    day2_pages = {
        "https://books.toscrape.com/catalogue/page-1.html": _build_mock_html(
            [
                ("Clean Code", "clean-code_1/index.html", 89.00),              # 100 -> 89 (11% drop: REPORTED)
                ("The Pragmatic Programmer", "pragmatic_2/index.html", 95.00),  # 100 -> 95 (5% drop: NOT reported)
            ]
        ),
        "https://books.toscrape.com/catalogue/page-2.html": _build_mock_html(
            [
                ("Fluent Python", "fluent-python_3/index.html", 90.00),        # 100 -> 90 (10% drop: REPORTED)
                ("Design Patterns", "design-patterns_4/index.html", 55.00),    # price increased: NOT reported
            ]
        ),
    }

    sleeps: list[float] = []
    session = _MockBooksSession(day1_pages)

    with PriceTracker(":memory:", session=session, request_delay_seconds=0.5, sleep_fn=sleeps.append) as tracker:
        # Unpermitted domain must be rejected
        try:
            tracker.scrape_pages(num_pages=1, base_url="https://example.com/")
            raise AssertionError("Expected unpermitted domain to be rejected.")
        except ValueError:
            pass

        # Day 1 scrape (2 pages -> polite pause called once between page 1 and page 2)
        run1 = tracker.scrape_and_record(num_pages=2, recorded_date="2026-12-14")
        assert run1["scraped_count"] == 4
        assert run1["inserted_count"] == 4
        assert run1["duplicate_skipped"] == 0
        assert run1["drops"] == []
        assert sleeps == [0.5]

        # Same day re-run must NOT store duplicate readings
        dup_run = tracker.scrape_and_record(num_pages=2, recorded_date="2026-12-14")
        assert dup_run["inserted_count"] == 0
        assert dup_run["duplicate_skipped"] == 4

        # Day 2 scrape: REQUIRED TEST CASE (100 -> 89 reported, 100 -> 95 NOT reported)
        session.pages = day2_pages
        run2 = tracker.scrape_and_record(num_pages=2, recorded_date="2026-12-15")
        assert run2["inserted_count"] == 4
        dropped_titles = {d["title"] for d in run2["drops"]}
        assert "Clean Code" in dropped_titles             # 100 -> 89 (11%)
        assert "Fluent Python" in dropped_titles          # 100 -> 90 (10%)
        assert "The Pragmatic Programmer" not in dropped_titles  # 100 -> 95 (5%)
        assert "Design Patterns" not in dropped_titles

        # Verify query-based drop report matches
        queried_drops = tracker.get_price_drops()
        assert {d["title"] for d in queried_drops} == {"Clean Code", "Fluent Python"}

        # Day 3 reading + Matplotlib plot verification in temp dir
        tracker.record_prices(
            [{"title": "Clean Code", "product_url": "https://books.toscrape.com/catalogue/clean-code_1/index.html", "price": 79.00}],
            recorded_date="2026-12-16",
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            chart_path = tracker.plot_product_history("Clean Code", output_path=Path(tmpdir) / "clean_code.png")
            assert chart_path.exists()
            assert chart_path.stat().st_size > 0

    print("All Practical 11 price tracker tests passed!")


def run_demo() -> None:
    """Demonstrate multi-page scraping, duplicate-day protection, drop reporting, and plotting."""
    day1_pages = {
        "https://books.toscrape.com/catalogue/page-1.html": _build_mock_html(
            [
                ("A Light in the Attic", "a-light_1/index.html", 100.00),
                ("Tipping the Velvet", "tipping_2/index.html", 100.00),
            ]
        ),
        "https://books.toscrape.com/catalogue/page-2.html": _build_mock_html(
            [
                ("Soumission", "soumission_3/index.html", 60.00),
            ]
        ),
    }
    day2_pages = {
        "https://books.toscrape.com/catalogue/page-1.html": _build_mock_html(
            [
                ("A Light in the Attic", "a-light_1/index.html", 89.00),
                ("Tipping the Velvet", "tipping_2/index.html", 95.00),
            ]
        ),
        "https://books.toscrape.com/catalogue/page-2.html": _build_mock_html(
            [
                ("Soumission", "soumission_3/index.html", 48.00),
            ]
        ),
    }

    session = _MockBooksSession(day1_pages)
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        with PriceTracker(tmp / "demo_prices.db", session=session, sleep_fn=lambda _: None) as tracker:
            res1 = tracker.scrape_and_record(num_pages=2, recorded_date="2026-12-15")
            print(f"Run 1 (2026-12-15): scraped {res1['scraped_count']} items, inserted {res1['inserted_count']}.")

            session.pages = day2_pages
            res2 = tracker.scrape_and_record(num_pages=2, recorded_date="2026-12-16")
            print(f"Run 2 (2026-12-16): scraped {res2['scraped_count']} items, inserted {res2['inserted_count']}.")
            print_drops(res2["drops"])

            print_products(tracker.list_products())
            chart = tracker.plot_product_history("A Light in the Attic", output_path=tmp / "history.png")
            print(f"\nGenerated Matplotlib price history chart ({chart.stat().st_size} bytes in temp dir).")


def interactive_cli(db_path: str | Path) -> None:
    """Run an interactive terminal menu for the Price Tracker."""
    menu = (
        "\n--- Price Tracker (books.toscrape.com) ---\n"
        "1. Scrape Pages & Record Today's Prices\n"
        "2. List Tracked Products\n"
        "3. Report Price Drops (>= 10%)\n"
        "4. Plot Product Price History (PNG)\n"
        "5. Run Built-in Tests\n"
        "0. Exit"
    )

    with PriceTracker(db_path) as tracker:
        while True:
            print(menu)
            choice = input("Select an option: ").strip()

            try:
                if choice == "1":
                    pages_raw = input("How many pages to scrape? (default 3): ").strip()
                    num_pages = int(pages_raw) if pages_raw else 3
                    result = tracker.scrape_and_record(num_pages=num_pages)
                    print(
                        f"Scraped {result['scraped_count']} book(s): "
                        f"stored {result['inserted_count']} new reading(s), "
                        f"skipped {result['duplicate_skipped']} same-day duplicate(s)."
                    )
                    print_drops(result["drops"])

                elif choice == "2":
                    print_products(tracker.list_products())

                elif choice == "3":
                    print_drops(tracker.get_price_drops())

                elif choice == "4":
                    query = input("Product ID or Title: ").strip()
                    product_ref: int | str = int(query) if query.isdigit() else query
                    out = input("Output PNG path (default price_history.png): ").strip() or "price_history.png"
                    saved = tracker.plot_product_history(product_ref, output_path=out)
                    print(f"Saved price history chart to: {saved}")

                elif choice == "5":
                    run_tests()

                elif choice == "0":
                    print("Goodbye.")
                    break

                else:
                    print("Invalid choice. Please select a valid option.")

            except (ValueError, requests.RequestException) as exc:
                print(f"Error: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Practical 11: Price Tracker")
    parser.add_argument(
        "--db",
        default="price_tracker.db",
        help="Path to SQLite database file (default: price_tracker.db)",
    )
    parser.add_argument("--scrape", action="store_true", help="Scrape books.toscrape.com now and exit")
    parser.add_argument("--pages", type=int, default=3, help="Number of pages to scrape (default: 3)")
    parser.add_argument("--test", action="store_true", help="Run built-in automated tests and exit")
    parser.add_argument("--demo", action="store_true", help="Run an isolated demonstration and exit")
    args = parser.parse_args()

    if args.test:
        run_tests()
        return

    if args.demo:
        run_tests()
        run_demo()
        return

    if args.scrape:
        with PriceTracker(args.db) as tracker:
            res = tracker.scrape_and_record(num_pages=args.pages)
            print(
                f"Scraped {res['scraped_count']} book(s): "
                f"inserted {res['inserted_count']}, skipped duplicates {res['duplicate_skipped']}."
            )
            print_drops(res["drops"])
        return

    interactive_cli(args.db)


if __name__ == "__main__":
    main()
