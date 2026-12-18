"""Practical 8: Movie Seat Booking with Concurrency Safety using SQLite and Threading."""

from __future__ import annotations

import argparse
import re
import sqlite3
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Sequence

MAX_SEATS_PER_BOOKING = 6
DEFAULT_ROWS = 8
DEFAULT_SEATS_PER_ROW = 10
VALID_BOOKING_STATUSES = {"CONFIRMED", "CANCELLED"}

ROW_TYPE_PRICES: dict[str, float] = {
    "SILVER": 150.0,
    "GOLD": 250.0,
    "PLATINUM": 400.0,
}

SEAT_CODE_PATTERN = re.compile(r"^([A-Z])(\d+)$")


class SeatBookingError(ValueError):
    """Raised when a seat booking violates availability, constraint, or business rules."""


class SeatConflictError(SeatBookingError):
    """Raised when a database UNIQUE constraint prevents double-booking a seat."""


def get_row_type(row_label: str) -> str:
    """Map a row letter to its seat tier (SILVER, GOLD, or PLATINUM)."""
    clean_row = row_label.strip().upper()
    if clean_row in {"A", "B", "C"}:
        return "SILVER"
    if clean_row in {"D", "E", "F"}:
        return "GOLD"
    return "PLATINUM"


def get_row_price(row_label: str) -> tuple[str, float]:
    """Return (row_type, price) for a given row label."""
    row_type = get_row_type(row_label)
    return row_type, ROW_TYPE_PRICES[row_type]


def parse_seat_code(seat_code: str, max_rows: int, seats_per_row: int) -> tuple[str, str, int]:
    """Validate and parse a seat code (e.g., 'D5') into (normalized_code, row_label, seat_number)."""
    cleaned = seat_code.strip().upper()
    match = SEAT_CODE_PATTERN.match(cleaned)
    if not match:
        raise ValueError(f"Invalid seat code '{seat_code}'. Expected format like A1 or D5.")

    row_label = match.group(1)
    seat_number = int(match.group(2))
    valid_rows = [chr(ord("A") + idx) for idx in range(max_rows)]

    if row_label not in valid_rows:
        raise ValueError(
            f"Invalid row '{row_label}' in seat '{cleaned}'. Valid rows: {valid_rows[0]}-{valid_rows[-1]}."
        )
    if seat_number < 1 or seat_number > seats_per_row:
        raise ValueError(
            f"Invalid seat number '{seat_number}' in seat '{cleaned}'. Valid range: 1-{seats_per_row}."
        )

    return f"{row_label}{seat_number}", row_label, seat_number


def find_single_seat_gaps(booked_seat_numbers: set[int], seats_per_row: int) -> set[int]:
    """Return seat numbers that sit as a single empty seat between two booked seats in a row."""
    gaps: set[int] = set()
    for seat_num in range(2, seats_per_row):
        if (
            seat_num not in booked_seat_numbers
            and (seat_num - 1) in booked_seat_numbers
            and (seat_num + 1) in booked_seat_numbers
        ):
            gaps.add(seat_num)
    return gaps


def validate_no_single_seat_gap(
    existing_seat_numbers: set[int],
    requested_seat_numbers: set[int],
    seats_per_row: int,
    row_label: str = "",
) -> None:
    """Reject a booking if it creates a single empty seat between two booked seats in a row."""
    before_gaps = find_single_seat_gaps(existing_seat_numbers, seats_per_row)
    after_gaps = find_single_seat_gaps(existing_seat_numbers | requested_seat_numbers, seats_per_row)
    new_gaps = sorted(after_gaps - before_gaps)

    if new_gaps:
        gap_names = ", ".join(f"{row_label}{num}" if row_label else str(num) for num in new_gaps)
        raise SeatBookingError(
            f"Booking leaves a single empty seat between booked seats ({gap_names})."
        )


class MovieBookingSystem:
    """SQLite-backed movie seat booking manager with constraint-enforced concurrency safety."""

    def __init__(self, db_path: str | Path = "movie_booking.db") -> None:
        self.db_path = str(db_path)
        self.conn = sqlite3.connect(self.db_path, timeout=30.0, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA busy_timeout = 30000;")
        self.conn.execute("PRAGMA foreign_keys = ON;")
        if self.db_path != ":memory:":
            try:
                self.conn.execute("PRAGMA journal_mode = WAL;")
            except sqlite3.OperationalError:
                pass
        self.initialize_schema()

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self.conn.close()

    def __enter__(self) -> MovieBookingSystem:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Cursor]:
        """Run database operations inside an explicit immediate transaction."""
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
        """Create shows, bookings, and booking_seats tables with a UNIQUE(show_id, seat_code) constraint."""
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS shows (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                show_code TEXT NOT NULL UNIQUE,
                movie_title TEXT NOT NULL,
                screen_name TEXT NOT NULL,
                show_time TEXT NOT NULL,
                total_rows INTEGER NOT NULL DEFAULT 8 CHECK (total_rows BETWEEN 1 AND 26),
                seats_per_row INTEGER NOT NULL DEFAULT 10 CHECK (seats_per_row >= 1),
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                show_id INTEGER NOT NULL,
                customer_name TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'CONFIRMED' CHECK (status IN ('CONFIRMED', 'CANCELLED')),
                seat_codes TEXT NOT NULL,
                seat_count INTEGER NOT NULL CHECK (seat_count BETWEEN 1 AND 6),
                total_amount REAL NOT NULL CHECK (total_amount > 0),
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                cancelled_at TEXT,
                FOREIGN KEY (show_id) REFERENCES shows(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS booking_seats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_id INTEGER NOT NULL,
                show_id INTEGER NOT NULL,
                seat_code TEXT NOT NULL,
                row_label TEXT NOT NULL,
                seat_number INTEGER NOT NULL CHECK (seat_number >= 1),
                row_type TEXT NOT NULL CHECK (row_type IN ('SILVER', 'GOLD', 'PLATINUM')),
                price REAL NOT NULL CHECK (price > 0),
                FOREIGN KEY (booking_id) REFERENCES bookings(id) ON DELETE CASCADE,
                FOREIGN KEY (show_id) REFERENCES shows(id) ON DELETE CASCADE,
                UNIQUE (show_id, seat_code)
            );
            """
        )

    @staticmethod
    def _clean_show_code(show_code: str) -> str:
        cleaned = show_code.strip().upper()
        if not cleaned:
            raise ValueError("Show code cannot be empty.")
        return cleaned

    # ------------------------------------------------------------------
    # Show & Seat Map Management
    # ------------------------------------------------------------------

    def add_show(
        self,
        show_code: str,
        movie_title: str,
        screen_name: str,
        show_time: str,
        total_rows: int = DEFAULT_ROWS,
        seats_per_row: int = DEFAULT_SEATS_PER_ROW,
    ) -> dict:
        """Create a new movie show with a configured seat grid."""
        clean_code = self._clean_show_code(show_code)
        clean_title = movie_title.strip()
        clean_screen = screen_name.strip()
        clean_time = show_time.strip()

        if not clean_title:
            raise ValueError("Movie title cannot be empty.")
        if not clean_screen:
            raise ValueError("Screen name cannot be empty.")
        if not clean_time:
            raise ValueError("Show time cannot be empty.")
        if isinstance(total_rows, bool) or not isinstance(total_rows, int) or not (1 <= total_rows <= 26):
            raise ValueError("Total rows must be an integer between 1 and 26.")
        if isinstance(seats_per_row, bool) or not isinstance(seats_per_row, int) or seats_per_row < 1:
            raise ValueError("Seats per row must be a positive integer.")

        try:
            with self.transaction() as cur:
                cur.execute(
                    """
                    INSERT INTO shows (show_code, movie_title, screen_name, show_time, total_rows, seats_per_row)
                    VALUES (?, ?, ?, ?, ?, ?);
                    """,
                    (clean_code, clean_title, clean_screen, clean_time, total_rows, seats_per_row),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"Show '{clean_code}' already exists.") from exc

        return self.get_show(clean_code)

    def get_show(self, show_code: str) -> dict:
        """Fetch show metadata by show_code."""
        clean_code = self._clean_show_code(show_code)
        row = self.conn.execute(
            """
            SELECT id, show_code, movie_title, screen_name, show_time, total_rows, seats_per_row, created_at
            FROM shows
            WHERE show_code = ?;
            """,
            (clean_code,),
        ).fetchone()
        if row is None:
            raise ValueError(f"Show '{clean_code}' not found.")
        return dict(row)

    def list_shows(self) -> list[dict]:
        """Return all configured shows ordered by show_code."""
        rows = self.conn.execute(
            """
            SELECT
                s.id,
                s.show_code,
                s.movie_title,
                s.screen_name,
                s.show_time,
                s.total_rows,
                s.seats_per_row,
                (s.total_rows * s.seats_per_row) AS total_seats,
                COUNT(bs.id) AS booked_seats
            FROM shows s
            LEFT JOIN booking_seats bs ON bs.show_id = s.id
            GROUP BY s.id, s.show_code, s.movie_title, s.screen_name, s.show_time, s.total_rows, s.seats_per_row
            ORDER BY s.show_code ASC;
            """
        ).fetchall()
        return [dict(row) for row in rows]

    def get_seat_map(self, show_code: str) -> dict:
        """Build the current seat map for a show with row types, prices, and booking status."""
        show = self.get_show(show_code)
        booked_rows = self.conn.execute(
            """
            SELECT bs.seat_code, bs.booking_id, b.customer_name
            FROM booking_seats bs
            INNER JOIN bookings b ON b.id = bs.booking_id
            WHERE bs.show_id = ?;
            """,
            (show["id"],),
        ).fetchall()
        booked_lookup = {row["seat_code"]: dict(row) for row in booked_rows}

        rows_data: list[dict] = []
        for r_idx in range(show["total_rows"]):
            row_label = chr(ord("A") + r_idx)
            row_type, price = get_row_price(row_label)
            seats: list[dict] = []
            for seat_num in range(1, show["seats_per_row"] + 1):
                seat_code = f"{row_label}{seat_num}"
                booked_info = booked_lookup.get(seat_code)
                seats.append(
                    {
                        "seat_code": seat_code,
                        "seat_number": seat_num,
                        "booked": booked_info is not None,
                        "booking_id": booked_info["booking_id"] if booked_info else None,
                        "customer_name": booked_info["customer_name"] if booked_info else None,
                    }
                )
            rows_data.append(
                {
                    "row_label": row_label,
                    "row_type": row_type,
                    "price": price,
                    "seats": seats,
                }
            )

        total_seats = show["total_rows"] * show["seats_per_row"]
        booked_count = len(booked_lookup)
        return {
            "show": show,
            "total_seats": total_seats,
            "booked_seats": booked_count,
            "available_seats": total_seats - booked_count,
            "rows": rows_data,
        }

    # ------------------------------------------------------------------
    # Booking & Cancellation (Concurrency-Safe)
    # ------------------------------------------------------------------

    def book_seats(
        self,
        show_code: str,
        customer_name: str,
        seats: Sequence[str],
    ) -> dict:
        """Book 1 to 6 seats atomically for a show, enforcing gap rules and UNIQUE constraints."""
        clean_code = self._clean_show_code(show_code)
        clean_customer = customer_name.strip()
        if not clean_customer:
            raise ValueError("Customer name cannot be empty.")
        if not seats:
            raise ValueError("At least one seat must be selected.")
        if len(seats) > MAX_SEATS_PER_BOOKING:
            raise SeatBookingError(
                f"Cannot book {len(seats)} seats: maximum {MAX_SEATS_PER_BOOKING} seats per booking."
            )

        with self.transaction() as cur:
            show_row = cur.execute(
                """
                SELECT id, show_code, total_rows, seats_per_row
                FROM shows
                WHERE show_code = ?;
                """,
                (clean_code,),
            ).fetchone()
            if show_row is None:
                raise ValueError(f"Show '{clean_code}' not found.")

            parsed_seats: list[tuple[str, str, int, str, float]] = []
            seen_codes: set[str] = set()
            requested_by_row: dict[str, set[int]] = {}

            for raw_seat in seats:
                norm_code, row_label, seat_num = parse_seat_code(
                    raw_seat,
                    show_row["total_rows"],
                    show_row["seats_per_row"],
                )
                if norm_code in seen_codes:
                    raise ValueError(f"Duplicate seat '{norm_code}' in booking request.")
                seen_codes.add(norm_code)

                row_type, price = get_row_price(row_label)
                parsed_seats.append((norm_code, row_label, seat_num, row_type, price))
                requested_by_row.setdefault(row_label, set()).add(seat_num)

            parsed_seats.sort(key=lambda item: (item[1], item[2]))

            # Check single-seat gap rule per affected row
            for row_label, req_nums in requested_by_row.items():
                existing_rows = cur.execute(
                    """
                    SELECT seat_number
                    FROM booking_seats
                    WHERE show_id = ? AND row_label = ?;
                    """,
                    (show_row["id"], row_label),
                ).fetchall()
                existing_nums = {r["seat_number"] for r in existing_rows}
                validate_no_single_seat_gap(
                    existing_nums,
                    req_nums,
                    show_row["seats_per_row"],
                    row_label=row_label,
                )

            seat_codes_csv = ", ".join(item[0] for item in parsed_seats)
            total_amount = round(sum(item[4] for item in parsed_seats), 2)

            cur.execute(
                """
                INSERT INTO bookings (show_id, customer_name, status, seat_codes, seat_count, total_amount)
                VALUES (?, ?, 'CONFIRMED', ?, ?, ?);
                """,
                (show_row["id"], clean_customer, seat_codes_csv, len(parsed_seats), total_amount),
            )
            booking_id = cur.lastrowid

            # Let UNIQUE (show_id, seat_code) enforce seat exclusivity and handle IntegrityError
            for norm_code, row_label, seat_num, row_type, price in parsed_seats:
                try:
                    cur.execute(
                        """
                        INSERT INTO booking_seats (
                            booking_id, show_id, seat_code, row_label, seat_number, row_type, price
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?);
                        """,
                        (booking_id, show_row["id"], norm_code, row_label, seat_num, row_type, price),
                    )
                except sqlite3.IntegrityError as exc:
                    raise SeatConflictError(
                        f"Seat '{norm_code}' is already booked for show '{clean_code}'."
                    ) from exc

        return self.get_booking(booking_id)

    def cancel_booking(self, booking_id: int) -> dict:
        """Cancel a confirmed booking and release its seats for future bookings."""
        if isinstance(booking_id, bool) or not isinstance(booking_id, int) or booking_id <= 0:
            raise ValueError("Booking ID must be a positive integer.")

        with self.transaction() as cur:
            booking_row = cur.execute(
                """
                SELECT id, status
                FROM bookings
                WHERE id = ?;
                """,
                (booking_id,),
            ).fetchone()

            if booking_row is None:
                raise ValueError(f"Booking #{booking_id} not found.")
            if booking_row["status"] != "CONFIRMED":
                raise ValueError(f"Booking #{booking_id} is already cancelled.")

            cur.execute(
                """
                UPDATE bookings
                SET status = 'CANCELLED', cancelled_at = datetime('now')
                WHERE id = ? AND status = 'CONFIRMED';
                """,
                (booking_id,),
            )
            if cur.rowcount != 1:
                raise ValueError(f"Booking #{booking_id} could not be cancelled.")

            cur.execute("DELETE FROM booking_seats WHERE booking_id = ?;", (booking_id,))

        return self.get_booking(booking_id)

    def get_booking(self, booking_id: int) -> dict:
        """Fetch full details for a single booking."""
        if isinstance(booking_id, bool) or not isinstance(booking_id, int) or booking_id <= 0:
            raise ValueError("Booking ID must be a positive integer.")

        row = self.conn.execute(
            """
            SELECT
                b.id,
                s.show_code,
                s.movie_title,
                s.screen_name,
                s.show_time,
                b.customer_name,
                b.status,
                b.seat_codes,
                b.seat_count,
                b.total_amount,
                b.created_at,
                b.cancelled_at
            FROM bookings b
            INNER JOIN shows s ON s.id = b.show_id
            WHERE b.id = ?;
            """,
            (booking_id,),
        ).fetchone()
        if row is None:
            raise ValueError(f"Booking #{booking_id} not found.")

        booking = dict(row)
        seat_rows = self.conn.execute(
            """
            SELECT seat_code, row_label, seat_number, row_type, price
            FROM booking_seats
            WHERE booking_id = ?
            ORDER BY row_label ASC, seat_number ASC;
            """,
            (booking_id,),
        ).fetchall()
        booking["seats"] = [dict(s) for s in seat_rows]
        return booking

    # ------------------------------------------------------------------
    # Booking Summary
    # ------------------------------------------------------------------

    def get_booking_summary(self, show_code: str | None = None) -> dict:
        """Return booking counts, seat utilization, and revenue breakdown by show and row type."""
        filter_clause = ""
        params: tuple[object, ...] = ()
        if show_code is not None:
            clean_code = self._clean_show_code(show_code)
            self.get_show(clean_code)
            filter_clause = "WHERE s.show_code = ?"
            params = (clean_code,)

        show_summaries = self.conn.execute(
            f"""
            SELECT
                s.show_code,
                s.movie_title,
                s.show_time,
                (s.total_rows * s.seats_per_row) AS total_seats,
                COUNT(DISTINCT CASE WHEN b.status = 'CONFIRMED' THEN b.id END) AS confirmed_bookings,
                COUNT(DISTINCT CASE WHEN b.status = 'CANCELLED' THEN b.id END) AS cancelled_bookings,
                COALESCE(SUM(CASE WHEN b.status = 'CONFIRMED' THEN b.seat_count ELSE 0 END), 0) AS seats_booked,
                ROUND(COALESCE(SUM(CASE WHEN b.status = 'CONFIRMED' THEN b.total_amount ELSE 0 END), 0), 2)
                    AS total_revenue
            FROM shows s
            LEFT JOIN bookings b ON b.show_id = s.id
            {filter_clause}
            GROUP BY s.id, s.show_code, s.movie_title, s.show_time, s.total_rows, s.seats_per_row
            ORDER BY s.show_code ASC;
            """,
            params,
        ).fetchall()

        tier_breakdown = self.conn.execute(
            f"""
            SELECT
                bs.row_type,
                COUNT(bs.id) AS seats_sold,
                ROUND(SUM(bs.price), 2) AS revenue
            FROM booking_seats bs
            INNER JOIN shows s ON s.id = bs.show_id
            {filter_clause}
            GROUP BY bs.row_type
            ORDER BY bs.price ASC;
            """,
            params,
        ).fetchall()

        shows_list = [dict(r) for r in show_summaries]
        for s in shows_list:
            s["seats_available"] = s["total_seats"] - s["seats_booked"]

        return {
            "shows": shows_list,
            "by_row_type": [dict(r) for r in tier_breakdown],
            "total_confirmed_bookings": sum(s["confirmed_bookings"] for s in shows_list),
            "total_cancelled_bookings": sum(s["cancelled_bookings"] for s in shows_list),
            "total_seats_booked": sum(s["seats_booked"] for s in shows_list),
            "total_revenue": round(sum(s["total_revenue"] for s in shows_list), 2),
        }


# ----------------------------------------------------------------------
# Concurrency Simulation
# ----------------------------------------------------------------------


def simulate_concurrent_bookings(
    db_path: str | Path,
    show_code: str,
    seat_code: str = "D5",
    num_threads: int = 20,
) -> dict:
    """Launch `num_threads` simultaneous threads racing to book the exact same seat."""
    barrier = threading.Barrier(num_threads)
    lock = threading.Lock()
    successes: list[dict] = []
    conflicts: list[str] = []
    unexpected_errors: list[str] = []

    def worker(idx: int) -> None:
        customer = f"ThreadUser-{idx:02d}"
        with MovieBookingSystem(db_path) as local_system:
            barrier.wait()
            try:
                booking = local_system.book_seats(show_code, customer, [seat_code])
                with lock:
                    successes.append(booking)
            except SeatConflictError as exc:
                with lock:
                    conflicts.append(f"{customer}: {exc}")
            except Exception as exc:  # pragma: no cover - captured for assertion
                with lock:
                    unexpected_errors.append(f"{customer}: {type(exc).__name__}: {exc}")

    threads = [threading.Thread(target=worker, args=(i + 1,)) for i in range(num_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    return {
        "seat_code": seat_code.strip().upper(),
        "num_threads": num_threads,
        "successes": successes,
        "conflicts": conflicts,
        "unexpected_errors": unexpected_errors,
    }


# ----------------------------------------------------------------------
# Formatting Helpers
# ----------------------------------------------------------------------


def print_seat_map(seat_map: dict) -> None:
    """Render an ASCII cinema seat map with row tiers, prices, and availability."""
    show = seat_map["show"]
    print(
        f"\n=== Seat Map: {show['show_code']} | {show['movie_title']} "
        f"({show['screen_name']} @ {show['show_time']}) ==="
    )
    print(
        f"Available: {seat_map['available_seats']}/{seat_map['total_seats']} | "
        "Legend: [XX] Booked | [Seat] Available"
    )
    print(" " * 24 + "[--------- SCREEN ---------]")

    for row in seat_map["rows"]:
        cells = " ".join(
            "[XX]" if seat["booked"] else f"{seat['seat_code']:>4}"
            for seat in row["seats"]
        )
        print(f"Row {row['row_label']} ({row['row_type']:<8} Rs {row['price']:>5.0f}): {cells}")


def print_booking(booking: dict) -> None:
    """Display booking confirmation or cancellation details."""
    print(
        f"\nBooking #{booking['id']} [{booking['status']}] | "
        f"Show: {booking['show_code']} ({booking['movie_title']} @ {booking['show_time']})"
    )
    print(
        f"Customer: {booking['customer_name']} | Seats ({booking['seat_count']}): "
        f"{booking['seat_codes']} | Total: Rs {booking['total_amount']:.2f}"
    )


def print_booking_summary(summary: dict) -> None:
    """Print per-show and per-row-type booking summary."""
    print("\n--- Booking Summary ---")
    if not summary["shows"]:
        print("No shows found.")
        return

    print(
        f"{'Show':<10} {'Movie':<22} {'Booked':>8} {'Avail':>8} "
        f"{'Conf':>6} {'Canc':>6} {'Revenue':>12}"
    )
    print("-" * 76)
    for row in summary["shows"]:
        print(
            f"{row['show_code']:<10} {row['movie_title']:<22} {row['seats_booked']:>8} "
            f"{row['seats_available']:>8} {row['confirmed_bookings']:>6} "
            f"{row['cancelled_bookings']:>6} {row['total_revenue']:>12.2f}"
        )

    print("\nRevenue by Row Type (Active Bookings):")
    if not summary["by_row_type"]:
        print("  No active seat sales yet.")
    else:
        for tier in summary["by_row_type"]:
            print(
                f"  {tier['row_type']:<10} | Seats Sold: {tier['seats_sold']:>3} | "
                f"Revenue: Rs {tier['revenue']:>10.2f}"
            )
    print(
        f"\nGrand Total -> Confirmed: {summary['total_confirmed_bookings']}, "
        f"Cancelled: {summary['total_cancelled_bookings']}, "
        f"Seats Booked: {summary['total_seats_booked']}, "
        f"Revenue: Rs {summary['total_revenue']:.2f}"
    )


# ----------------------------------------------------------------------
# Automated Tests & Demo
# ----------------------------------------------------------------------


def run_tests() -> None:
    """Run unit, logic-rule, constraint, and 20-thread concurrency tests."""
    # 1. Pure gap-rule unit checks
    assert find_single_seat_gaps({1, 3}, 10) == {2}
    assert find_single_seat_gaps({1, 4}, 10) == set()
    try:
        validate_no_single_seat_gap({1}, {3}, 10, row_label="D")
        raise AssertionError("Expected gap rule to reject booking D3 when D1 is booked.")
    except SeatBookingError:
        pass

    # 2. Functional + constraint tests in-memory
    with MovieBookingSystem(":memory:") as cinema:
        cinema.add_show("SH01", "Interstellar", "Screen 1", "19:30", total_rows=8, seats_per_row=10)

        # Price by row type: A (SILVER=150), D (GOLD=250), G (PLATINUM=400)
        b1 = cinema.book_seats("SH01", "Aarav", ["A1", "A2"])
        assert b1["total_amount"] == 300.0
        b2 = cinema.book_seats("SH01", "Priya", ["D4", "D5", "G1"])
        assert b2["total_amount"] == 900.0  # 250*2 + 400

        # Max 6 seats rule
        try:
            cinema.book_seats("SH01", "TooMany", ["B1", "B2", "B3", "B4", "B5", "B6", "B7"])
            raise AssertionError("Expected > 6 seats booking to fail.")
        except SeatBookingError:
            pass

        # Gap rule: D4 & D5 are booked; booking D7 leaves D6 as single empty seat -> must fail
        try:
            cinema.book_seats("SH01", "GapMaker", ["D7"])
            raise AssertionError("Expected booking leaving single empty seat D6 to fail.")
        except SeatBookingError:
            pass

        # Booking D6 & D7 together or D8 (leaving D6, D7 = 2 empty seats) is valid
        b3 = cinema.book_seats("SH01", "Neha", ["D8", "D9"])
        assert b3["seat_count"] == 2

        # Direct IntegrityError test on UNIQUE(show_id, seat_code)
        try:
            cinema.book_seats("SH01", "DoubleBooker", ["A1"])
            raise AssertionError("Expected duplicate seat A1 to raise SeatConflictError.")
        except SeatConflictError:
            pass

        # Cancel booking releases seats and cannot be cancelled twice
        cancelled = cinema.cancel_booking(b1["id"])
        assert cancelled["status"] == "CANCELLED"
        try:
            cinema.cancel_booking(b1["id"])
            raise AssertionError("Expected cancelling an already-cancelled booking to fail.")
        except ValueError:
            pass

        # Freed seats A1, A2 can now be booked by someone else
        b4 = cinema.book_seats("SH01", "Rohan", ["A1", "A2"])
        assert b4["status"] == "CONFIRMED"

        summary = cinema.get_booking_summary("SH01")
        assert summary["total_confirmed_bookings"] == 3
        assert summary["total_cancelled_bookings"] == 1
        assert summary["total_seats_booked"] == 7  # A1,A2 (2) + D4,D5,G1 (3) + D8,D9 (2)
        assert summary["total_revenue"] == 1700.0  # 300 + 900 + 500

    # 3. REQUIRED TEST CASE: 20 threads booking the same seat -> exactly 1 succeeds
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "concurrency_test.db"
        with MovieBookingSystem(db_file) as setup_sys:
            setup_sys.add_show("CONC1", "Inception", "IMAX", "21:00")

        result = simulate_concurrent_bookings(db_file, "CONC1", seat_code="E5", num_threads=20)
        assert result["unexpected_errors"] == [], f"Unexpected errors: {result['unexpected_errors']}"
        assert len(result["successes"]) == 1, f"Expected 1 success, got {len(result['successes'])}"
        assert len(result["conflicts"]) == 19, f"Expected 19 conflicts, got {len(result['conflicts'])}"

        with MovieBookingSystem(db_file) as verify_sys:
            seat_map = verify_sys.get_seat_map("CONC1")
            assert seat_map["booked_seats"] == 1
            summary = verify_sys.get_booking_summary("CONC1")
            assert summary["total_confirmed_bookings"] == 1

    print("All Practical 8 movie seat booking & 20-thread concurrency tests passed!")


def run_demo() -> None:
    """Demonstrate seat map, row pricing, gap rule, cancellation, summary, and 20-thread race."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "demo_cinema.db"
        with MovieBookingSystem(db_file) as cinema:
            cinema.add_show("AVT1", "Avatar: Fire & Ash", "Screen 1", "18:30", total_rows=8, seats_per_row=10)

            b1 = cinema.book_seats("AVT1", "Ananya", ["A1", "A2", "A3"])
            print_booking(b1)

            b2 = cinema.book_seats("AVT1", "Vikram", ["D4", "D5", "G5", "G6"])
            print_booking(b2)

            print("\nTesting gap rule (trying to book D7 when D5 is booked)...")
            try:
                cinema.book_seats("AVT1", "GapTester", ["D7"])
            except SeatBookingError as exc:
                print(f"Blocked by gap rule: {exc}")

            print("\nTesting max 6 seats rule...")
            try:
                cinema.book_seats("AVT1", "Group7", ["B1", "B2", "B3", "B4", "B5", "B6", "B7"])
            except SeatBookingError as exc:
                print(f"Blocked by max-seat rule: {exc}")

            print(f"\nCancelling Booking #{b1['id']}...")
            print_booking(cinema.cancel_booking(b1["id"]))

            print_seat_map(cinema.get_seat_map("AVT1"))

        print("\nSimulating 20 threads racing to book seat H5...")
        race = simulate_concurrent_bookings(db_file, "AVT1", seat_code="H5", num_threads=20)
        winner = race["successes"][0]
        print(
            f"Race result -> Successes: {len(race['successes'])} "
            f"(Winner: {winner['customer_name']}, Booking #{winner['id']}), "
            f"Rejected Conflicts: {len(race['conflicts'])}"
        )

        with MovieBookingSystem(db_file) as cinema:
            print_booking_summary(cinema.get_booking_summary("AVT1"))


def interactive_cli(db_path: str | Path) -> None:
    """Run an interactive terminal menu for Movie Seat Booking."""
    menu = (
        "\n--- Movie Seat Booking System ---\n"
        "1. Add Show\n"
        "2. List Shows\n"
        "3. Show Seat Map\n"
        "4. Book Seats\n"
        "5. Cancel Booking\n"
        "6. View Booking Details\n"
        "7. Booking Summary\n"
        "8. Simulate 20 Concurrent Threads on One Seat\n"
        "9. Run Built-in Tests\n"
        "0. Exit"
    )

    with MovieBookingSystem(db_path) as cinema:
        while True:
            print(menu)
            choice = input("Select an option: ").strip()

            try:
                if choice == "1":
                    show_code = input("Show Code (e.g., SH01): ")
                    title = input("Movie Title: ")
                    screen = input("Screen Name (e.g., Screen 1): ")
                    show_time = input("Show Time (e.g., 19:30): ")
                    rows_raw = input(f"Rows (1-26, default {DEFAULT_ROWS}): ").strip()
                    spr_raw = input(f"Seats per row (default {DEFAULT_SEATS_PER_ROW}): ").strip()
                    total_rows = int(rows_raw) if rows_raw else DEFAULT_ROWS
                    seats_per_row = int(spr_raw) if spr_raw else DEFAULT_SEATS_PER_ROW
                    show = cinema.add_show(
                        show_code, title, screen, show_time, total_rows=total_rows, seats_per_row=seats_per_row
                    )
                    print(f"Added show {show['show_code']}: {show['movie_title']} ({show['show_time']}).")

                elif choice == "2":
                    shows = cinema.list_shows()
                    if not shows:
                        print("No shows found.")
                    else:
                        print(f"\n{'Code':<10} {'Movie':<22} {'Screen':<12} {'Time':<8} {'Booked':>10}")
                        print("-" * 66)
                        for s in shows:
                            print(
                                f"{s['show_code']:<10} {s['movie_title']:<22} {s['screen_name']:<12} "
                                f"{s['show_time']:<8} {s['booked_seats']:>4}/{s['total_seats']:<5}"
                            )

                elif choice == "3":
                    show_code = input("Show Code: ")
                    print_seat_map(cinema.get_seat_map(show_code))

                elif choice == "4":
                    show_code = input("Show Code: ")
                    customer = input("Customer Name: ")
                    seats_raw = input("Seats (comma-separated, max 6, e.g., D4,D5): ")
                    seats = [s.strip() for s in seats_raw.split(",") if s.strip()]
                    booking = cinema.book_seats(show_code, customer, seats)
                    print_booking(booking)

                elif choice == "5":
                    booking_id = int(input("Booking ID to cancel: "))
                    booking = cinema.cancel_booking(booking_id)
                    print_booking(booking)

                elif choice == "6":
                    booking_id = int(input("Booking ID: "))
                    print_booking(cinema.get_booking(booking_id))

                elif choice == "7":
                    show_code = input("Show Code (leave blank for all shows): ").strip() or None
                    print_booking_summary(cinema.get_booking_summary(show_code=show_code))

                elif choice == "8":
                    if Path(db_path) == Path(":memory:"):
                        print("Concurrency simulation requires a file-backed database.")
                    else:
                        show_code = input("Show Code: ").strip().upper()
                        seat_code = input("Seat Code to race on (e.g., E5): ").strip().upper()
                        result = simulate_concurrent_bookings(db_path, show_code, seat_code=seat_code, num_threads=20)
                        print(
                            f"20 threads finished on {result['seat_code']} -> "
                            f"Successes: {len(result['successes'])}, Conflicts: {len(result['conflicts'])}"
                        )
                        if result["successes"]:
                            print_booking(result["successes"][0])

                elif choice == "9":
                    run_tests()

                elif choice == "0":
                    print("Goodbye.")
                    break

                else:
                    print("Invalid choice. Please select a valid option.")

            except ValueError as exc:
                print(f"Error: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Practical 8: Movie Seat Booking")
    parser.add_argument(
        "--db",
        default="movie_booking.db",
        help="Path to SQLite database file (default: movie_booking.db)",
    )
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

    interactive_cli(args.db)


if __name__ == "__main__":
    main()
