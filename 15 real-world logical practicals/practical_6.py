"""Practical 6: Employee Payroll System using SQLite and CSV."""

from __future__ import annotations

import argparse
import csv
import sqlite3
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterator

DAYS_IN_MONTH = 30
PAID_ABSENCE_LIMIT = 2
PF_RATE = 0.12
VALID_ATTENDANCE_STATUSES = {"PRESENT", "ABSENT"}


@dataclass(frozen=True)
class SalaryBreakdown:
    """Calculated monthly salary components for a single employee."""

    basic_salary: float
    per_day_pay: float
    total_absences: int
    paid_absences: int
    unpaid_absences: int
    absence_deduction: float
    pf_deduction: float
    net_salary: float


def validate_month(month: str) -> str:
    """Validate and return a YYYY-MM month string."""
    cleaned = month.strip()
    try:
        parsed = datetime.strptime(cleaned, "%Y-%m")
    except ValueError as exc:
        raise ValueError(f"Invalid month '{month}'. Expected format YYYY-MM.") from exc
    return parsed.strftime("%Y-%m")


def validate_date(date_str: str) -> str:
    """Validate and return a YYYY-MM-DD date string."""
    cleaned = date_str.strip()
    try:
        parsed = datetime.strptime(cleaned, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError(f"Invalid date '{date_str}'. Expected format YYYY-MM-DD.") from exc
    return parsed.strftime("%Y-%m-%d")


def calculate_salary_breakdown(monthly_salary: float, total_absences: int) -> SalaryBreakdown:
    """Apply payroll rules: 30-day rate, first 2 absences paid, 12% PF on basic pay."""
    if monthly_salary <= 0:
        raise ValueError("Monthly salary must be greater than 0.")
    if total_absences < 0:
        raise ValueError("Total absences cannot be negative.")

    exact_per_day = monthly_salary / DAYS_IN_MONTH
    paid_absences = min(total_absences, PAID_ABSENCE_LIMIT)
    unpaid_absences = max(0, total_absences - PAID_ABSENCE_LIMIT)

    absence_deduction = round(unpaid_absences * exact_per_day, 2)
    pf_deduction = round(monthly_salary * PF_RATE, 2)
    net_salary = round(monthly_salary - absence_deduction - pf_deduction, 2)

    return SalaryBreakdown(
        basic_salary=round(monthly_salary, 2),
        per_day_pay=round(exact_per_day, 2),
        total_absences=total_absences,
        paid_absences=paid_absences,
        unpaid_absences=unpaid_absences,
        absence_deduction=absence_deduction,
        pf_deduction=pf_deduction,
        net_salary=net_salary,
    )


class PayrollSystem:
    """SQLite-backed employee attendance and monthly payroll manager."""

    def __init__(self, db_path: str | Path = "payroll.db") -> None:
        self.db_path = str(db_path)
        self.conn = sqlite3.connect(self.db_path, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.initialize_schema()

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self.conn.close()

    def __enter__(self) -> PayrollSystem:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Cursor]:
        """Run database operations inside an explicit SQLite transaction."""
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
        """Create the three normalized tables with foreign keys and unique constraints."""
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS employees (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                emp_code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                department TEXT NOT NULL,
                monthly_salary REAL NOT NULL CHECK (monthly_salary > 0),
                is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                attendance_date TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('PRESENT', 'ABSENT')),
                marked_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE RESTRICT,
                UNIQUE (employee_id, attendance_date)
            );

            CREATE TABLE IF NOT EXISTS payroll (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                month TEXT NOT NULL,
                basic_salary REAL NOT NULL CHECK (basic_salary > 0),
                per_day_pay REAL NOT NULL CHECK (per_day_pay > 0),
                total_absences INTEGER NOT NULL CHECK (total_absences >= 0),
                paid_absences INTEGER NOT NULL CHECK (paid_absences >= 0),
                unpaid_absences INTEGER NOT NULL CHECK (unpaid_absences >= 0),
                absence_deduction REAL NOT NULL CHECK (absence_deduction >= 0),
                pf_deduction REAL NOT NULL CHECK (pf_deduction >= 0),
                net_salary REAL NOT NULL,
                generated_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE RESTRICT,
                UNIQUE (employee_id, month)
            );
            """
        )

    def add_employee(
        self,
        emp_code: str,
        name: str,
        department: str,
        monthly_salary: float,
    ) -> dict:
        """Add a new active employee."""
        code = emp_code.strip().upper()
        clean_name = name.strip()
        clean_dept = department.strip()

        if not code:
            raise ValueError("Employee code cannot be empty.")
        if not clean_name:
            raise ValueError("Employee name cannot be empty.")
        if not clean_dept:
            raise ValueError("Department cannot be empty.")
        if monthly_salary <= 0:
            raise ValueError("Monthly salary must be greater than 0.")

        try:
            with self.transaction() as cur:
                cur.execute(
                    """
                    INSERT INTO employees (emp_code, name, department, monthly_salary)
                    VALUES (?, ?, ?, ?);
                    """,
                    (code, clean_name, clean_dept, round(float(monthly_salary), 2)),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"Employee with code '{code}' already exists.") from exc

        return self.get_employee(code)

    def get_employee(self, emp_code: str) -> dict:
        """Fetch a single employee record by employee code."""
        code = emp_code.strip().upper()
        row = self.conn.execute(
            """
            SELECT id, emp_code, name, department, monthly_salary, is_active, created_at, updated_at
            FROM employees
            WHERE emp_code = ?;
            """,
            (code,),
        ).fetchone()
        if row is None:
            raise ValueError(f"Employee '{code}' not found.")
        return dict(row)

    def edit_employee(
        self,
        emp_code: str,
        name: str | None = None,
        department: str | None = None,
        monthly_salary: float | None = None,
    ) -> dict:
        """Edit an existing employee's name, department, or monthly salary."""
        employee = self.get_employee(emp_code)
        updates: list[str] = []
        params: list[object] = []

        if name is not None:
            clean_name = name.strip()
            if not clean_name:
                raise ValueError("Employee name cannot be empty.")
            updates.append("name = ?")
            params.append(clean_name)

        if department is not None:
            clean_dept = department.strip()
            if not clean_dept:
                raise ValueError("Department cannot be empty.")
            updates.append("department = ?")
            params.append(clean_dept)

        if monthly_salary is not None:
            if monthly_salary <= 0:
                raise ValueError("Monthly salary must be greater than 0.")
            updates.append("monthly_salary = ?")
            params.append(round(float(monthly_salary), 2))

        if not updates:
            raise ValueError("At least one field must be provided to update.")

        updates.append("updated_at = datetime('now')")
        params.append(employee["id"])

        with self.transaction() as cur:
            cur.execute(
                f"UPDATE employees SET {', '.join(updates)} WHERE id = ?;",
                tuple(params),
            )

        return self.get_employee(employee["emp_code"])

    def deactivate_employee(self, emp_code: str) -> dict:
        """Mark an employee as inactive so they are excluded from future payroll runs."""
        employee = self.get_employee(emp_code)
        if employee["is_active"] == 0:
            raise ValueError(f"Employee '{employee['emp_code']}' is already inactive.")

        with self.transaction() as cur:
            cur.execute(
                """
                UPDATE employees
                SET is_active = 0, updated_at = datetime('now')
                WHERE id = ?;
                """,
                (employee["id"],),
            )

        return self.get_employee(employee["emp_code"])

    def list_employees(self, active_only: bool = False) -> list[dict]:
        """List employees ordered by department and employee code."""
        query = (
            "SELECT id, emp_code, name, department, monthly_salary, is_active "
            "FROM employees "
        )
        if active_only:
            query += "WHERE is_active = 1 "
        query += "ORDER BY department, emp_code;"
        rows = self.conn.execute(query).fetchall()
        return [dict(row) for row in rows]

    def mark_attendance(self, emp_code: str, attendance_date: str, status: str) -> dict:
        """Record PRESENT or ABSENT attendance for an active employee on a given date."""
        employee = self.get_employee(emp_code)
        if employee["is_active"] == 0:
            raise ValueError(f"Cannot mark attendance for inactive employee '{employee['emp_code']}'.")

        valid_date = validate_date(attendance_date)
        normalized_status = status.strip().upper()
        if normalized_status not in VALID_ATTENDANCE_STATUSES:
            raise ValueError("Status must be 'PRESENT' or 'ABSENT'.")

        try:
            with self.transaction() as cur:
                cur.execute(
                    """
                    INSERT INTO attendance (employee_id, attendance_date, status)
                    VALUES (?, ?, ?);
                    """,
                    (employee["id"], valid_date, normalized_status),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError(
                f"Attendance for '{employee['emp_code']}' on {valid_date} is already marked."
            ) from exc

        return {
            "emp_code": employee["emp_code"],
            "attendance_date": valid_date,
            "status": normalized_status,
        }

    def generate_monthly_payroll(self, month: str) -> list[dict]:
        """Generate and store payroll for all active employees in a single transaction."""
        valid_month = validate_month(month)

        with self.transaction() as cur:
            existing = cur.execute(
                "SELECT 1 FROM payroll WHERE month = ? LIMIT 1;",
                (valid_month,),
            ).fetchone()
            if existing is not None:
                raise ValueError(f"Payroll has already been generated for month '{valid_month}'.")

            rows = cur.execute(
                """
                SELECT
                    e.id AS employee_id,
                    e.emp_code,
                    e.name,
                    e.department,
                    e.monthly_salary,
                    COALESCE(
                        SUM(
                            CASE
                                WHEN a.status = 'ABSENT' AND substr(a.attendance_date, 1, 7) = ?
                                THEN 1
                                ELSE 0
                            END
                        ),
                        0
                    ) AS total_absences
                FROM employees e
                LEFT JOIN attendance a ON a.employee_id = e.id
                WHERE e.is_active = 1
                GROUP BY e.id, e.emp_code, e.name, e.department, e.monthly_salary
                ORDER BY e.department, e.emp_code;
                """,
                (valid_month,),
            ).fetchall()

            if not rows:
                raise ValueError("No active employees found to generate payroll.")

            for row in rows:
                breakdown = calculate_salary_breakdown(
                    monthly_salary=float(row["monthly_salary"]),
                    total_absences=int(row["total_absences"]),
                )
                cur.execute(
                    """
                    INSERT INTO payroll (
                        employee_id,
                        month,
                        basic_salary,
                        per_day_pay,
                        total_absences,
                        paid_absences,
                        unpaid_absences,
                        absence_deduction,
                        pf_deduction,
                        net_salary
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        row["employee_id"],
                        valid_month,
                        breakdown.basic_salary,
                        breakdown.per_day_pay,
                        breakdown.total_absences,
                        breakdown.paid_absences,
                        breakdown.unpaid_absences,
                        breakdown.absence_deduction,
                        breakdown.pf_deduction,
                        breakdown.net_salary,
                    ),
                )

        return self.get_salary_slips(valid_month)

    def get_salary_slips(self, month: str) -> list[dict]:
        """Return all salary slips for a month joined with employee details."""
        valid_month = validate_month(month)
        rows = self.conn.execute(
            """
            SELECT
                p.month,
                e.emp_code,
                e.name,
                e.department,
                p.basic_salary,
                p.per_day_pay,
                p.total_absences,
                p.paid_absences,
                p.unpaid_absences,
                p.absence_deduction,
                p.pf_deduction,
                p.net_salary,
                p.generated_at
            FROM payroll p
            INNER JOIN employees e ON e.id = p.employee_id
            WHERE p.month = ?
            ORDER BY e.department, e.emp_code;
            """,
            (valid_month,),
        ).fetchall()
        return [dict(row) for row in rows]

    def get_department_totals(self, month: str) -> list[dict]:
        """Aggregate monthly payroll totals per department using a SQL JOIN."""
        valid_month = validate_month(month)
        rows = self.conn.execute(
            """
            SELECT
                e.department,
                COUNT(p.id) AS employee_count,
                ROUND(SUM(p.basic_salary), 2) AS total_basic_salary,
                ROUND(SUM(p.absence_deduction), 2) AS total_absence_deduction,
                ROUND(SUM(p.pf_deduction), 2) AS total_pf_deduction,
                ROUND(SUM(p.net_salary), 2) AS total_net_salary
            FROM payroll p
            INNER JOIN employees e ON e.id = p.employee_id
            WHERE p.month = ?
            GROUP BY e.department
            ORDER BY e.department;
            """,
            (valid_month,),
        ).fetchall()
        return [dict(row) for row in rows]

    def export_salary_slips_csv(self, month: str, output_path: str | Path | None = None) -> Path:
        """Export monthly salary slips to a CSV file and return its path."""
        valid_month = validate_month(month)
        slips = self.get_salary_slips(valid_month)
        if not slips:
            raise ValueError(f"No payroll records found for month '{valid_month}'.")

        target = Path(output_path) if output_path else Path(f"salary_slips_{valid_month}.csv")
        target.parent.mkdir(parents=True, exist_ok=True)

        fieldnames = [
            "month",
            "emp_code",
            "name",
            "department",
            "basic_salary",
            "per_day_pay",
            "total_absences",
            "paid_absences",
            "unpaid_absences",
            "absence_deduction",
            "pf_deduction",
            "net_salary",
            "generated_at",
        ]

        with target.open("w", newline="", encoding="utf-8") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(slips)

        return target


def print_salary_slips(slips: list[dict]) -> None:
    """Display formatted salary slips in the terminal."""
    if not slips:
        print("No salary slips found for the specified month.")
        return

    for slip in slips:
        print("\n" + "=" * 48)
        print(f"SALARY SLIP ({slip['month']})")
        print("=" * 48)
        print(f"Employee      : {slip['name']} ({slip['emp_code']})")
        print(f"Department    : {slip['department']}")
        print(f"Basic Salary  : Rs {slip['basic_salary']:,.2f}")
        print(f"Per Day Pay   : Rs {slip['per_day_pay']:,.2f}")
        print(
            f"Absences      : {slip['total_absences']} "
            f"(Paid: {slip['paid_absences']}, Unpaid: {slip['unpaid_absences']})"
        )
        print(f"Deduction     : Rs {slip['absence_deduction']:,.2f} (before PF)")
        print(f"PF (12%)      : Rs {slip['pf_deduction']:,.2f}")
        print("-" * 48)
        print(f"Net Salary    : Rs {slip['net_salary']:,.2f}")
        print("=" * 48)


def print_department_totals(totals: list[dict], month: str) -> None:
    """Display department-wise payroll summary."""
    if not totals:
        print(f"No department payroll totals found for {month}.")
        return

    print(f"\nDepartment-wise Payroll Summary ({month})")
    print("-" * 82)
    print(
        f"{'Department':<18} {'Count':>5} {'Basic':>14} {'Absence Ded.':>14} "
        f"{'PF (12%)':>12} {'Net Pay':>14}"
    )
    print("-" * 82)
    for row in totals:
        print(
            f"{row['department']:<18} "
            f"{row['employee_count']:>5} "
            f"{row['total_basic_salary']:>14,.2f} "
            f"{row['total_absence_deduction']:>14,.2f} "
            f"{row['total_pf_deduction']:>12,.2f} "
            f"{row['total_net_salary']:>14,.2f}"
        )
    print("-" * 82)


def run_tests() -> None:
    """Run automated verification covering rules, constraints, joins, transactions, and CSV export."""
    # 1. Pure calculation check for the required test case
    breakdown = calculate_salary_breakdown(30000, 4)
    assert breakdown.per_day_pay == 1000.0
    assert breakdown.paid_absences == 2
    assert breakdown.unpaid_absences == 2
    assert breakdown.absence_deduction == 2000.0
    assert breakdown.pf_deduction == 3600.0
    assert breakdown.net_salary == 24400.0

    # First 2 absences are paid (0 deduction for 0, 1, or 2 absences)
    for absences in (0, 1, 2):
        paid_only = calculate_salary_breakdown(30000, absences)
        assert paid_only.absence_deduction == 0.0
        assert paid_only.pf_deduction == 3600.0
        assert paid_only.net_salary == 26400.0

    with PayrollSystem(":memory:") as system:
        # 2. Employee add, edit, deactivate & unique emp_code constraint
        system.add_employee("E001", "Aarav Sharma", "Engineering", 28000)
        system.edit_employee("E001", monthly_salary=30000)
        edited = system.get_employee("E001")
        assert edited["monthly_salary"] == 30000.0

        system.add_employee("E002", "Neha Verma", "Engineering", 45000)
        system.add_employee("E003", "Rohan Mehta", "HR", 24000)
        system.add_employee("E004", "Old Staff", "HR", 20000)
        system.deactivate_employee("E004")

        try:
            system.add_employee("E001", "Duplicate", "HR", 10000)
            raise AssertionError("Expected duplicate emp_code to fail.")
        except ValueError:
            pass

        # 3. Mark attendance (4 absences for E001 -> Rs 2,000 deduction before PF)
        for day in (3, 7, 12, 19):
            system.mark_attendance("E001", f"2026-11-{day:02d}", "ABSENT")
        system.mark_attendance("E001", "2026-11-04", "PRESENT")

        # Duplicate attendance on same date must fail (UNIQUE constraint)
        try:
            system.mark_attendance("E001", "2026-11-03", "PRESENT")
            raise AssertionError("Expected duplicate attendance date to fail.")
        except ValueError:
            pass

        # E002 has 1 absence (paid -> 0 deduction)
        system.mark_attendance("E002", "2026-11-10", "ABSENT")
        # E003 has 5 absences -> 3 unpaid * (24000 / 30 = 800) = 2400 deduction
        for day in (1, 2, 5, 8, 9):
            system.mark_attendance("E003", f"2026-11-{day:02d}", "ABSENT")

        # Inactive employee cannot have attendance marked
        try:
            system.mark_attendance("E004", "2026-11-01", "ABSENT")
            raise AssertionError("Expected attendance for inactive employee to fail.")
        except ValueError:
            pass

        # 4. Generate monthly payroll inside a transaction (inactive E004 excluded)
        slips = system.generate_monthly_payroll("2026-11")
        assert len(slips) == 3
        slip_by_code = {s["emp_code"]: s for s in slips}
        assert "E004" not in slip_by_code

        e1 = slip_by_code["E001"]
        assert e1["absence_deduction"] == 2000.0
        assert e1["pf_deduction"] == 3600.0
        assert e1["net_salary"] == 24400.0

        e2 = slip_by_code["E002"]
        assert e2["absence_deduction"] == 0.0
        assert e2["pf_deduction"] == 5400.0
        assert e2["net_salary"] == 39600.0

        e3 = slip_by_code["E003"]
        assert e3["absence_deduction"] == 2400.0
        assert e3["pf_deduction"] == 2880.0
        assert e3["net_salary"] == 18720.0

        # Cannot generate payroll twice for the same month
        try:
            system.generate_monthly_payroll("2026-11")
            raise AssertionError("Expected duplicate monthly payroll run to fail.")
        except ValueError:
            pass

        # 5. Department-wise totals via SQL JOIN
        dept_totals = {d["department"]: d for d in system.get_department_totals("2026-11")}
        assert dept_totals["Engineering"]["employee_count"] == 2
        assert dept_totals["Engineering"]["total_basic_salary"] == 75000.0
        assert dept_totals["Engineering"]["total_absence_deduction"] == 2000.0
        assert dept_totals["Engineering"]["total_pf_deduction"] == 9000.0
        assert dept_totals["Engineering"]["total_net_salary"] == 64000.0

        assert dept_totals["HR"]["employee_count"] == 1
        assert dept_totals["HR"]["total_net_salary"] == 18720.0

        # 6. Export slips to CSV
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = system.export_salary_slips_csv("2026-11", Path(tmpdir) / "slips.csv")
            with csv_path.open("r", encoding="utf-8") as f:
                exported = list(csv.DictReader(f))
            assert len(exported) == 3
            exported_e1 = next(row for row in exported if row["emp_code"] == "E001")
            assert float(exported_e1["absence_deduction"]) == 2000.0
            assert float(exported_e1["net_salary"]) == 24400.0

    print("All Practical 6 payroll tests passed!")


def run_demo(db_path: str | Path = ":memory:", export_dir: Path | None = None) -> None:
    """Demonstrate employee management, attendance, payroll generation, totals, and CSV export."""
    with PayrollSystem(db_path) as system:
        system.add_employee("E101", "Aarav Sharma", "Engineering", 30000)
        system.add_employee("E102", "Priya Nair", "Engineering", 45000)
        system.add_employee("E103", "Kabir Patel", "Finance", 24000)
        system.add_employee("E104", "Former Employee", "Finance", 20000)
        system.deactivate_employee("E104")

        for day in (2, 8, 15, 22):
            system.mark_attendance("E101", f"2026-12-{day:02d}", "ABSENT")
        system.mark_attendance("E102", "2026-12-05", "ABSENT")
        for day in (4, 11, 18):
            system.mark_attendance("E103", f"2026-12-{day:02d}", "ABSENT")

        slips = system.generate_monthly_payroll("2026-12")
        print_salary_slips(slips)
        print_department_totals(system.get_department_totals("2026-12"), "2026-12")

        if export_dir is not None:
            csv_path = system.export_salary_slips_csv("2026-12", export_dir / "salary_slips_2026-12.csv")
            print(f"\nExported salary slips CSV to: {csv_path}")


def interactive_cli(db_path: str | Path) -> None:
    """Run an interactive terminal menu for the Employee Payroll System."""
    menu = (
        "\n--- Employee Payroll System ---\n"
        "1. Add Employee\n"
        "2. Edit Employee\n"
        "3. Deactivate Employee\n"
        "4. List Employees\n"
        "5. Mark Attendance\n"
        "6. Generate Monthly Payroll\n"
        "7. View Salary Slips\n"
        "8. Department-wise Totals\n"
        "9. Export Salary Slips to CSV\n"
        "10. Run Built-in Tests\n"
        "0. Exit"
    )

    with PayrollSystem(db_path) as system:
        while True:
            print(menu)
            choice = input("Select an option: ").strip()

            try:
                if choice == "1":
                    emp_code = input("Employee Code (e.g., E001): ")
                    name = input("Full Name: ")
                    department = input("Department: ")
                    salary = float(input("Monthly Salary (Rs): "))
                    emp = system.add_employee(emp_code, name, department, salary)
                    print(f"Added employee {emp['emp_code']} ({emp['name']}).")

                elif choice == "2":
                    emp_code = input("Employee Code to edit: ")
                    name = input("New Name (leave blank to keep): ").strip() or None
                    department = input("New Department (leave blank to keep): ").strip() or None
                    salary_raw = input("New Monthly Salary (leave blank to keep): ").strip()
                    salary = float(salary_raw) if salary_raw else None
                    emp = system.edit_employee(emp_code, name=name, department=department, monthly_salary=salary)
                    print(f"Updated {emp['emp_code']}: {emp['name']}, {emp['department']}, Rs {emp['monthly_salary']:,.2f}")

                elif choice == "3":
                    emp_code = input("Employee Code to deactivate: ")
                    emp = system.deactivate_employee(emp_code)
                    print(f"Deactivated employee {emp['emp_code']}.")

                elif choice == "4":
                    active_only = input("Show active only? (y/N): ").strip().lower() == "y"
                    employees = system.list_employees(active_only=active_only)
                    if not employees:
                        print("No employees found.")
                    else:
                        print(f"\n{'Code':<8} {'Name':<20} {'Department':<15} {'Salary':>12} {'Status':<10}")
                        print("-" * 70)
                        for emp in employees:
                            status = "Active" if emp["is_active"] else "Inactive"
                            print(
                                f"{emp['emp_code']:<8} {emp['name']:<20} {emp['department']:<15} "
                                f"{emp['monthly_salary']:>12,.2f} {status:<10}"
                            )

                elif choice == "5":
                    emp_code = input("Employee Code: ")
                    attendance_date = input("Date (YYYY-MM-DD): ")
                    status = input("Status (PRESENT/ABSENT): ")
                    record = system.mark_attendance(emp_code, attendance_date, status)
                    print(f"Marked {record['status']} for {record['emp_code']} on {record['attendance_date']}.")

                elif choice == "6":
                    month = input("Payroll Month (YYYY-MM): ")
                    slips = system.generate_monthly_payroll(month)
                    print(f"Generated payroll for {len(slips)} active employee(s) for {month}.")
                    print_salary_slips(slips)

                elif choice == "7":
                    month = input("Month (YYYY-MM): ")
                    print_salary_slips(system.get_salary_slips(month))

                elif choice == "8":
                    month = input("Month (YYYY-MM): ")
                    print_department_totals(system.get_department_totals(month), month)

                elif choice == "9":
                    month = input("Month (YYYY-MM): ")
                    out = input("Output CSV path (leave blank for default): ").strip() or None
                    csv_path = system.export_salary_slips_csv(month, out)
                    print(f"Salary slips exported to: {csv_path}")

                elif choice == "10":
                    run_tests()

                elif choice == "0":
                    print("Goodbye.")
                    break

                else:
                    print("Invalid choice. Please select a valid option.")

            except ValueError as exc:
                print(f"Error: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Practical 6: Employee Payroll System")
    parser.add_argument("--db", default="payroll.db", help="Path to SQLite database file (default: payroll.db)")
    parser.add_argument("--test", action="store_true", help="Run built-in automated tests and exit")
    parser.add_argument("--demo", action="store_true", help="Run an in-memory demonstration and exit")
    args = parser.parse_args()

    if args.test:
        run_tests()
        return

    if args.demo:
        run_tests()
        with tempfile.TemporaryDirectory() as tmpdir:
            run_demo(":memory:", export_dir=Path(tmpdir))
        return

    interactive_cli(args.db)


if __name__ == "__main__":
    main()
