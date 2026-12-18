"""Practical 14: Sales Data Analysis Report using Pandas, Matplotlib, and pytest."""

from __future__ import annotations

import argparse
import csv
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import pytest

# ---------------------------------------------------------------------------
# 1. Configuration & Default Paths
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_RAW_CSV_PATH = BASE_DIR / "raw_sales_data.csv"
DEFAULT_CLEAN_CSV_PATH = BASE_DIR / "cleaned_sales_data.csv"
DEFAULT_REPORT_PATH = BASE_DIR / "sales_analysis_report.txt"
DEFAULT_REVENUE_CHART_PATH = BASE_DIR / "monthly_category_revenue.png"
DEFAULT_TOP_CHART_PATH = BASE_DIR / "top_products_customers.png"

REQUIRED_COLUMNS = [
    "order_id",
    "order_date",
    "product",
    "category",
    "customer",
    "quantity",
    "unit_price",
    "status",
]
CANCELLED_STATUSES = {"cancelled", "canceled"}


# ---------------------------------------------------------------------------
# 2. Step 1: Create Messy Sample CSV
# ---------------------------------------------------------------------------

MESSY_SALES_ROWS: list[list[str]] = [
    # Valid & fixable-format completed orders across Jan-Apr 2026
    ["ORD-1001", "2026-01-05", "Laptop Pro 14", "Electronics", "Aarav Mehta", "1", "1200.00", "Completed"],
    ["ORD-1001", "2026-01-05", "Wireless Mouse", "Electronics", "Aarav Mehta", "2", "25.00", "Completed"],
    ["ord-1002 ", "2026/01/12", " ergonomic chair ", "furniture", "priya sharma", "2", "$250.00", " completed "],
    ["ORD-1003", "2026-01-19", "Standing Desk", "Furniture", "Rohan Verma", "1", "450.00", "Completed"],
    ["ORD-1004", "2026-01-24", "Notebook Pack", "Office Supplies", "Sneha Iyer", "5", "12.00", "Completed"],
    ["ORD-1005", "2026-02-03", "Laptop Pro 14", "Electronics", "Priya Sharma", "1", "1,200.00", "Completed"],
    ["ORD-1006", "2026-02-11", "USB-C Hub", "Accessories", "Vikram Rao", "3", "40.00", "Completed"],
    ["ORD-1007", "2026-02-18", "Monitor 27-inch", "Electronics", "Aarav Mehta", "2", "300.00", "Completed"],
    ["ORD-1008", "2026-02-22", "Desk Lamp", "Furniture", "Neha Kapoor", "4", "45.00", "Completed"],
    ["ORD-1009", "2026-03-04", "Mechanical Keyboard", "Accessories", "Rohan Verma", "2", "110.00", "Completed"],
    ["ORD-1010", "2026-03-10", "Printer Paper Box", "Office Supplies", "Priya Sharma", "6", "30.00", "Completed"],
    ["ORD-1011", "2026-03-17", "Laptop Pro 14", "Electronics", "Vikram Rao", "1", "1200.00", "Completed"],
    ["ORD-1012", "2026-03-25", "Ergonomic Chair", "Furniture", "Sneha Iyer", "1", "250.00", "Completed"],
    ["ORD-1013", "2026-04-02", "Monitor 27-inch", "Electronics", "Aarav Mehta", "1", "300.00", "Completed"],
    ["ORD-1014", "2026-04-09", "USB-C Hub", "Accessories", "Neha Kapoor", "5", "40.00", "Completed"],
    ["ORD-1015", "2026-04-14", "Standing Desk", "Furniture", "Priya Sharma", "1", "450.00", "Completed"],
    # Missing required fields (3 rows)
    ["ORD-1016", "2026-02-15", "Desk Lamp", "Furniture", "", "2", "45.00", "Completed"],
    ["ORD-1017", "", "Notebook Pack", "Office Supplies", "Rohan Verma", "3", "12.00", "Completed"],
    ["ORD-1018", "2026-03-12", "USB-C Hub", "Accessories", "Vikram Rao", "", "40.00", "Completed"],
    # Invalid date / non-positive or non-numeric quantity/price (3 rows)
    ["ORD-1019", "not-a-date", "Wireless Mouse", "Electronics", "Sneha Iyer", "2", "25.00", "Completed"],
    ["ORD-1020", "2026-03-20", "Printer Paper Box", "Office Supplies", "Neha Kapoor", "-2", "30.00", "Completed"],
    ["ORD-1021", "2026-04-05", "Desk Lamp", "Furniture", "Vikram Rao", "1", "free", "Completed"],
    # Repeated (order_id, product) duplicate rows (2 rows)
    ["ORD-1002", "2026-01-12", "Ergonomic Chair", "Furniture", "Priya Sharma", "2", "250.00", "Completed"],
    ["ORD-1007", "2026-02-18", "monitor 27-inch ", "Electronics", "Aarav Mehta", "2", "300.00", "Completed"],
    # Cancelled orders (2 rows - must be excluded from revenue)
    ["ORD-1022", "2026-02-26", "Laptop Pro 14", "Electronics", "Neha Kapoor", "1", "1200.00", "Cancelled"],
    ["ORD-1023", "2026-04-16", "Standing Desk", "Furniture", "Rohan Verma", "2", "450.00", " cancelled "],
]


def create_messy_sales_csv(csv_path: Path = DEFAULT_RAW_CSV_PATH) -> Path:
    """Create a realistic messy sample sales CSV for inspection and cleaning."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(REQUIRED_COLUMNS)
        writer.writerows(MESSY_SALES_ROWS)
    return csv_path


# ---------------------------------------------------------------------------
# 3. Step 2: Inspect Raw CSV Data
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class InspectionSummary:
    """Snapshot of raw CSV shape and data quality issues before cleaning."""

    raw_rows: int
    columns: list[str]
    missing_by_column: dict[str, int]
    status_counts: dict[str, int]
    duplicate_order_product_rows: int


def inspect_raw_sales(raw_df: pd.DataFrame) -> InspectionSummary:
    """Inspect missing values, status distribution, and potential duplicate rows."""
    missing_cols = [col for col in REQUIRED_COLUMNS if col not in raw_df.columns]
    if missing_cols:
        raise ValueError(f"CSV is missing required columns: {missing_cols}")

    missing_by_column: dict[str, int] = {}
    for col in REQUIRED_COLUMNS:
        series = raw_df[col]
        blank_mask = series.isna() | (series.astype("string").str.strip() == "")
        missing_by_column[col] = int(blank_mask.sum())

    normalized_status = raw_df["status"].fillna("Missing").astype("string").str.strip().str.title()
    status_counts = {str(k): int(v) for k, v in normalized_status.value_counts().items()}

    norm_keys = pd.DataFrame(
        {
            "order_id": raw_df["order_id"].astype("string").str.strip().str.upper(),
            "product": raw_df["product"].astype("string").str.strip().str.title(),
        }
    )
    non_empty_keys = norm_keys.dropna()
    dup_count = int(non_empty_keys.duplicated(subset=["order_id", "product"], keep="first").sum())

    return InspectionSummary(
        raw_rows=int(len(raw_df)),
        columns=[str(c) for c in raw_df.columns],
        missing_by_column=missing_by_column,
        status_counts=status_counts,
        duplicate_order_product_rows=dup_count,
    )


# ---------------------------------------------------------------------------
# 4. Step 3: Clean with Pandas & Track Removal Reasons
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CleaningReport:
    """Audit log of rows cleaned, removed, and the reasons why."""

    raw_rows: int
    clean_rows: int
    total_removed: int
    removed_missing: int
    removed_invalid: int
    removed_duplicates: int
    removed_cancelled: int
    fixed_formatting_count: int
    reasons: list[str]


def _normalize_text_column(series: pd.Series, case: str) -> tuple[pd.Series, int]:
    """Strip whitespace, normalize casing, and count how many cells were repaired."""
    as_str = series.astype("string")
    non_null = as_str.notna()
    stripped = as_str.str.strip()
    stripped = stripped.mask(stripped == "", pd.NA)

    if case == "upper":
        normalized = stripped.str.upper()
    elif case == "title":
        normalized = stripped.str.title()
    else:
        normalized = stripped

    changed = int((non_null & normalized.notna() & (as_str != normalized)).sum())
    return normalized, changed


def clean_sales_data(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, CleaningReport]:
    """Clean raw sales data, remove bad/duplicate/cancelled rows, and audit removals."""
    missing_cols = [col for col in REQUIRED_COLUMNS if col not in raw_df.columns]
    if missing_cols:
        raise ValueError(f"CSV is missing required columns: {missing_cols}")

    df = raw_df[REQUIRED_COLUMNS].copy()
    raw_rows = int(len(df))
    fixed_formatting_count = 0

    # Fix salvageable string formatting (leading/trailing spaces, casing, currency markers)
    df["order_id"], c1 = _normalize_text_column(df["order_id"], "upper")
    df["product"], c2 = _normalize_text_column(df["product"], "title")
    df["category"], c3 = _normalize_text_column(df["category"], "title")
    df["customer"], c4 = _normalize_text_column(df["customer"], "title")
    df["status"], c5 = _normalize_text_column(df["status"], "title")
    df["order_date"], c6 = _normalize_text_column(df["order_date"], "strip")

    raw_price = df["unit_price"].astype("string").str.strip()
    cleaned_price = raw_price.str.replace("$", "", regex=False).str.replace(",", "", regex=False)
    price_fixed = int((raw_price.notna() & cleaned_price.notna() & (raw_price != cleaned_price)).sum())
    df["unit_price"] = cleaned_price

    raw_qty = df["quantity"].astype("string").str.strip()
    qty_fixed = int((raw_qty.notna() & (raw_qty != df["quantity"].astype("string"))).sum())
    df["quantity"] = raw_qty.mask(raw_qty == "", pd.NA)

    fixed_formatting_count += c1 + c2 + c3 + c4 + c5 + c6 + price_fixed + qty_fixed

    # 1) Remove rows with missing required fields
    before = len(df)
    df = df.dropna(subset=REQUIRED_COLUMNS).copy()
    removed_missing = before - len(df)

    # 2) Parse dates & numerics and remove rows with invalid or non-positive values
    before = len(df)
    df["order_date"] = pd.to_datetime(df["order_date"], format="mixed", errors="coerce")
    df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce")
    df["unit_price"] = pd.to_numeric(df["unit_price"], errors="coerce")

    valid_mask = (
        df["order_date"].notna()
        & df["quantity"].notna()
        & df["unit_price"].notna()
        & (df["quantity"] > 0)
        & (df["unit_price"] > 0)
        & (df["quantity"] % 1 == 0)
    )
    df = df.loc[valid_mask].copy()
    removed_invalid = before - len(df)

    df["quantity"] = df["quantity"].astype(int)
    df["unit_price"] = df["unit_price"].astype(float).round(2)

    # 3) Treat repeated (order_id, product) rows as duplicates
    before = len(df)
    df = df.drop_duplicates(subset=["order_id", "product"], keep="first").copy()
    removed_duplicates = before - len(df)

    # 4) Exclude cancelled orders from revenue
    before = len(df)
    is_cancelled = df["status"].str.lower().isin(CANCELLED_STATUSES)
    df = df.loc[~is_cancelled].copy()
    removed_cancelled = before - len(df)

    # Derive revenue (rounded to cents) and chronological month column
    df["revenue"] = (df["quantity"] * df["unit_price"]).round(2)
    df["month"] = df["order_date"].dt.strftime("%Y-%m")
    df = df.sort_values(["order_date", "order_id", "product"]).reset_index(drop=True)

    clean_rows = int(len(df))
    total_removed = raw_rows - clean_rows

    reasons = [
        f"{removed_missing} row(s) removed due to missing required values.",
        f"{removed_invalid} row(s) removed due to invalid dates, non-numeric values, or non-positive quantity/price.",
        f"{removed_duplicates} row(s) removed as duplicate (order_id, product) entries.",
        f"{removed_cancelled} row(s) excluded because the order status was Cancelled.",
    ]

    report = CleaningReport(
        raw_rows=raw_rows,
        clean_rows=clean_rows,
        total_removed=total_removed,
        removed_missing=removed_missing,
        removed_invalid=removed_invalid,
        removed_duplicates=removed_duplicates,
        removed_cancelled=removed_cancelled,
        fixed_formatting_count=fixed_formatting_count,
        reasons=reasons,
    )
    return df, report


# ---------------------------------------------------------------------------
# 5. Step 4: Group, Aggregate, and Reconcile Totals
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SalesAnalysis:
    """Aggregated business metrics computed from cleaned, non-cancelled sales."""

    overall_total_revenue: float
    category_total_revenue: float
    monthly_total_revenue: float
    total_orders: int
    total_units_sold: int
    monthly_revenue: pd.DataFrame
    category_revenue: pd.DataFrame
    top_products: pd.DataFrame
    top_customers: pd.DataFrame


def _sum_cents_safe(series: pd.Series) -> float:
    """Sum currency values in integer cents to prevent floating-point drift."""
    total_cents = int((series * 100).round().sum())
    return total_cents / 100.0


def analyze_sales(clean_df: pd.DataFrame, top_n: int = 5) -> SalesAnalysis:
    """Compute monthly revenue, category revenue, and top products/customers."""
    if clean_df.empty:
        empty_monthly = pd.DataFrame(columns=["month", "revenue", "orders", "units"])
        empty_category = pd.DataFrame(columns=["category", "revenue", "orders", "units", "share_pct"])
        empty_products = pd.DataFrame(columns=["product", "category", "revenue", "units", "orders"])
        empty_customers = pd.DataFrame(columns=["customer", "revenue", "orders", "units"])
        return SalesAnalysis(
            overall_total_revenue=0.0,
            category_total_revenue=0.0,
            monthly_total_revenue=0.0,
            total_orders=0,
            total_units_sold=0,
            monthly_revenue=empty_monthly,
            category_revenue=empty_category,
            top_products=empty_products,
            top_customers=empty_customers,
        )

    work = clean_df.copy()
    work["_revenue_cents"] = (work["revenue"] * 100).round().astype("int64")

    overall_cents = int(work["_revenue_cents"].sum())
    overall_total_revenue = overall_cents / 100.0
    total_orders = int(work["order_id"].nunique())
    total_units_sold = int(work["quantity"].sum())

    monthly = (
        work.groupby("month", as_index=False)
        .agg(
            _revenue_cents=("_revenue_cents", "sum"),
            orders=("order_id", "nunique"),
            units=("quantity", "sum"),
        )
        .sort_values("month")
        .reset_index(drop=True)
    )
    monthly["revenue"] = monthly.pop("_revenue_cents") / 100.0
    monthly = monthly[["month", "revenue", "orders", "units"]]

    category = (
        work.groupby("category", as_index=False)
        .agg(
            _revenue_cents=("_revenue_cents", "sum"),
            orders=("order_id", "nunique"),
            units=("quantity", "sum"),
        )
        .sort_values(["_revenue_cents", "category"], ascending=[False, True])
        .reset_index(drop=True)
    )
    category["revenue"] = category.pop("_revenue_cents") / 100.0
    category["share_pct"] = (category["revenue"] / overall_total_revenue * 100.0).round(2)
    category = category[["category", "revenue", "orders", "units", "share_pct"]]

    top_products = (
        work.groupby(["product", "category"], as_index=False)
        .agg(
            _revenue_cents=("_revenue_cents", "sum"),
            units=("quantity", "sum"),
            orders=("order_id", "nunique"),
        )
        .sort_values(["_revenue_cents", "units", "product"], ascending=[False, False, True])
        .head(top_n)
        .reset_index(drop=True)
    )
    top_products["revenue"] = top_products.pop("_revenue_cents") / 100.0
    top_products = top_products[["product", "category", "revenue", "units", "orders"]]

    top_customers = (
        work.groupby("customer", as_index=False)
        .agg(
            _revenue_cents=("_revenue_cents", "sum"),
            orders=("order_id", "nunique"),
            units=("quantity", "sum"),
        )
        .sort_values(["_revenue_cents", "orders", "customer"], ascending=[False, False, True])
        .head(top_n)
        .reset_index(drop=True)
    )
    top_customers["revenue"] = top_customers.pop("_revenue_cents") / 100.0
    top_customers = top_customers[["customer", "revenue", "orders", "units"]]

    category_total_revenue = _sum_cents_safe(category["revenue"])
    monthly_total_revenue = _sum_cents_safe(monthly["revenue"])

    return SalesAnalysis(
        overall_total_revenue=overall_total_revenue,
        category_total_revenue=category_total_revenue,
        monthly_total_revenue=monthly_total_revenue,
        total_orders=total_orders,
        total_units_sold=total_units_sold,
        monthly_revenue=monthly,
        category_revenue=category,
        top_products=top_products,
        top_customers=top_customers,
    )


# ---------------------------------------------------------------------------
# 6. Step 5: Plain-English Findings, Charts, and Report Persistence
# ---------------------------------------------------------------------------


def generate_plain_insights(
    inspection: InspectionSummary,
    cleaning: CleaningReport,
    analysis: SalesAnalysis,
) -> list[str]:
    """Generate plain-sentence business insights from the cleaned sales analysis."""
    insights: list[str] = [
        (
            f"We loaded {inspection.raw_rows} raw sales rows, repaired {cleaning.fixed_formatting_count} "
            f"formatting issues, and removed {cleaning.total_removed} rows ({cleaning.removed_missing} missing "
            f"required fields, {cleaning.removed_invalid} invalid values, {cleaning.removed_duplicates} duplicate "
            f"order-product rows, and {cleaning.removed_cancelled} cancelled orders), leaving {cleaning.clean_rows} "
            f"valid line items."
        )
    ]

    if analysis.overall_total_revenue <= 0:
        insights.append("No completed revenue-generating sales remained after data cleaning.")
        return insights

    insights.append(
        f"Completed sales generated ${analysis.overall_total_revenue:,.2f} in total revenue across "
        f"{analysis.total_orders} unique orders and {analysis.total_units_sold} units sold."
    )

    if not analysis.monthly_revenue.empty:
        best_month = analysis.monthly_revenue.loc[analysis.monthly_revenue["revenue"].idxmax()]
        low_month = analysis.monthly_revenue.loc[analysis.monthly_revenue["revenue"].idxmin()]
        insights.append(
            f"Monthly revenue peaked in {best_month['month']} at ${best_month['revenue']:,.2f}, while "
            f"{low_month['month']} was the lowest month at ${low_month['revenue']:,.2f}."
        )

    if not analysis.category_revenue.empty:
        top_cat = analysis.category_revenue.iloc[0]
        insights.append(
            f"The top-performing category is {top_cat['category']}, contributing ${top_cat['revenue']:,.2f} "
            f"({top_cat['share_pct']:.2f}% of total revenue), and the sum across all categories matches the "
            f"overall total of ${analysis.overall_total_revenue:,.2f}."
        )

    if not analysis.top_products.empty:
        top_prod = analysis.top_products.iloc[0]
        insights.append(
            f"{top_prod['product']} ({top_prod['category']}) is the highest-grossing product, bringing in "
            f"${top_prod['revenue']:,.2f} from {int(top_prod['units'])} unit(s) sold."
        )

    if not analysis.top_customers.empty:
        top_cust = analysis.top_customers.iloc[0]
        insights.append(
            f"{top_cust['customer']} is the top customer by spend with ${top_cust['revenue']:,.2f} across "
            f"{int(top_cust['orders'])} order(s)."
        )

    return insights


def save_charts(
    analysis: SalesAnalysis,
    revenue_chart_path: Path = DEFAULT_REVENUE_CHART_PATH,
    top_chart_path: Path = DEFAULT_TOP_CHART_PATH,
) -> tuple[Path, Path]:
    """Render and save Matplotlib charts for monthly/category revenue and top rankings."""
    revenue_chart_path.parent.mkdir(parents=True, exist_ok=True)
    top_chart_path.parent.mkdir(parents=True, exist_ok=True)

    # Chart 1: Monthly Revenue & Category Revenue
    fig1, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    fig1.suptitle("Sales Revenue Overview (Completed Orders Only)", fontsize=13, fontweight="bold")

    monthly = analysis.monthly_revenue
    bars1 = ax1.bar(monthly["month"], monthly["revenue"], color="#2563eb", width=0.55)
    ax1.set_title("Monthly Revenue")
    ax1.set_xlabel("Month")
    ax1.set_ylabel("Revenue ($)")
    ax1.margins(y=0.14)
    ax1.grid(axis="y", linestyle="--", alpha=0.4)
    for bar in bars1:
        val = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width() / 2, val, f"${val:,.0f}", ha="center", va="bottom", fontsize=9)

    category = analysis.category_revenue
    bars2 = ax2.bar(category["category"], category["revenue"], color="#059669", width=0.55)
    ax2.set_title("Revenue by Category")
    ax2.set_xlabel("Category")
    ax2.set_ylabel("Revenue ($)")
    ax2.margins(y=0.14)
    ax2.tick_params(axis="x", rotation=15)
    ax2.grid(axis="y", linestyle="--", alpha=0.4)
    for bar in bars2:
        val = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2, val, f"${val:,.0f}", ha="center", va="bottom", fontsize=9)

    fig1.tight_layout()
    fig1.savefig(revenue_chart_path, dpi=150)
    plt.close(fig1)

    # Chart 2: Top Products & Top Customers
    fig2, (ax3, ax4) = plt.subplots(1, 2, figsize=(13, 5))
    fig2.suptitle("Top Products & Customers by Revenue", fontsize=13, fontweight="bold")

    prods = analysis.top_products.iloc[::-1]
    hbars1 = ax3.barh(prods["product"], prods["revenue"], color="#7c3aed")
    ax3.set_title("Top Products")
    ax3.set_xlabel("Revenue ($)")
    ax3.margins(x=0.18)
    ax3.grid(axis="x", linestyle="--", alpha=0.4)
    for bar in hbars1:
        val = bar.get_width()
        ax3.text(val, bar.get_y() + bar.get_height() / 2, f" ${val:,.0f}", va="center", ha="left", fontsize=9)

    custs = analysis.top_customers.iloc[::-1]
    hbars2 = ax4.barh(custs["customer"], custs["revenue"], color="#ea580c")
    ax4.set_title("Top Customers")
    ax4.set_xlabel("Revenue ($)")
    ax4.margins(x=0.18)
    ax4.grid(axis="x", linestyle="--", alpha=0.4)
    for bar in hbars2:
        val = bar.get_width()
        ax4.text(val, bar.get_y() + bar.get_height() / 2, f" ${val:,.0f}", va="center", ha="left", fontsize=9)

    fig2.tight_layout()
    fig2.savefig(top_chart_path, dpi=150)
    plt.close(fig2)

    return revenue_chart_path, top_chart_path


def format_report_text(
    inspection: InspectionSummary,
    cleaning: CleaningReport,
    analysis: SalesAnalysis,
    insights: list[str],
) -> str:
    """Build a structured text report with cleaning audit, tables, reconciliation, and insights."""
    reconciled = math.isclose(analysis.category_total_revenue, analysis.overall_total_revenue, abs_tol=1e-6)
    lines = [
        "=" * 72,
        "PRACTICAL 14: SALES DATA ANALYSIS REPORT",
        "=" * 72,
        "",
        "1. RAW DATA INSPECTION",
        f"   Raw rows loaded : {inspection.raw_rows}",
        f"   Columns         : {', '.join(inspection.columns)}",
        f"   Missing fields  : {inspection.missing_by_column}",
        f"   Status counts   : {inspection.status_counts}",
        "",
        "2. DATA CLEANING AUDIT",
        f"   Formatting fixes: {cleaning.fixed_formatting_count} cell(s) standardized",
        f"   Rows removed    : {cleaning.total_removed} of {cleaning.raw_rows}",
        *[f"     - {reason}" for reason in cleaning.reasons],
        f"   Clean rows kept : {cleaning.clean_rows}",
        "",
        "3. REVENUE SUMMARY & VALIDATION",
        f"   Overall Total Revenue : ${analysis.overall_total_revenue:,.2f}",
        f"   Sum by Category       : ${analysis.category_total_revenue:,.2f}",
        f"   Sum by Month          : ${analysis.monthly_total_revenue:,.2f}",
        f"   Category == Overall?  : {'PASS' if reconciled else 'FAIL'}",
        "",
        "4. MONTHLY REVENUE",
        analysis.monthly_revenue.to_string(index=False),
        "",
        "5. CATEGORY REVENUE",
        analysis.category_revenue.to_string(index=False),
        "",
        "6. TOP PRODUCTS",
        analysis.top_products.to_string(index=False),
        "",
        "7. TOP CUSTOMERS",
        analysis.top_customers.to_string(index=False),
        "",
        "8. KEY BUSINESS INSIGHTS",
        *[f"   {idx}. {sentence}" for idx, sentence in enumerate(insights, start=1)],
        "",
    ]
    return "\n".join(lines)


def run_sales_pipeline(
    raw_csv_path: Path = DEFAULT_RAW_CSV_PATH,
    clean_csv_path: Path = DEFAULT_CLEAN_CSV_PATH,
    report_path: Path = DEFAULT_REPORT_PATH,
    revenue_chart_path: Path = DEFAULT_REVENUE_CHART_PATH,
    top_chart_path: Path = DEFAULT_TOP_CHART_PATH,
    generate_sample_if_missing: bool = True,
) -> dict[str, Any]:
    """Execute Steps 1-5 end-to-end and return artifacts and computed results."""
    if generate_sample_if_missing or not raw_csv_path.exists():
        create_messy_sales_csv(raw_csv_path)

    raw_df = pd.read_csv(raw_csv_path, dtype="string", keep_default_na=True)
    inspection = inspect_raw_sales(raw_df)
    clean_df, cleaning_report = clean_sales_data(raw_df)

    clean_csv_path.parent.mkdir(parents=True, exist_ok=True)
    clean_df.to_csv(clean_csv_path, index=False)

    analysis = analyze_sales(clean_df)
    insights = generate_plain_insights(inspection, cleaning_report, analysis)
    save_charts(analysis, revenue_chart_path=revenue_chart_path, top_chart_path=top_chart_path)

    report_text = format_report_text(inspection, cleaning_report, analysis, insights)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report_text, encoding="utf-8")

    return {
        "inspection": inspection,
        "cleaning": cleaning_report,
        "clean_df": clean_df,
        "analysis": analysis,
        "insights": insights,
        "report_text": report_text,
        "paths": {
            "raw_csv": raw_csv_path,
            "clean_csv": clean_csv_path,
            "report": report_path,
            "revenue_chart": revenue_chart_path,
            "top_chart": top_chart_path,
        },
    }


# ---------------------------------------------------------------------------
# 7. Automated Tests (pytest)
# ---------------------------------------------------------------------------


def test_messy_csv_inspection_and_cleaning_audit(tmp_path: Path) -> None:
    raw_csv = create_messy_sales_csv(tmp_path / "raw_sales.csv")
    raw_df = pd.read_csv(raw_csv, dtype="string", keep_default_na=True)

    inspection = inspect_raw_sales(raw_df)
    assert inspection.raw_rows == len(MESSY_SALES_ROWS)
    assert sum(inspection.missing_by_column.values()) >= 3

    clean_df, report = clean_sales_data(raw_df)
    assert report.raw_rows == len(MESSY_SALES_ROWS)
    assert report.removed_missing == 3
    assert report.removed_invalid == 3
    assert report.removed_duplicates == 2
    assert report.removed_cancelled == 2
    assert report.total_removed == 10
    assert report.clean_rows == len(clean_df) == report.raw_rows - report.total_removed
    assert report.fixed_formatting_count > 0
    assert len(report.reasons) == 4


def test_duplicate_order_product_and_cancelled_rules(tmp_path: Path) -> None:
    custom_csv = tmp_path / "custom_sales.csv"
    rows = [
        # Same order_id with two DIFFERENT products -> both must be preserved
        ["ORD-2001", "2026-05-01", "Mouse", "Electronics", "Alice", "1", "25.00", "Completed"],
        ["ORD-2001", "2026-05-01", "Keyboard", "Electronics", "Alice", "1", "75.00", "Completed"],
        # Repeated (order_id, product) with whitespace/case difference -> duplicate removed
        ["ord-2001 ", "2026-05-01", " mouse ", "electronics", "alice", "1", "25.00", "completed"],
        # Cancelled order -> excluded from revenue
        ["ORD-2002", "2026-05-02", "Monitor", "Electronics", "Bob", "2", "300.00", "  cancelled "],
    ]
    with custom_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(REQUIRED_COLUMNS)
        writer.writerows(rows)

    raw_df = pd.read_csv(custom_csv, dtype="string", keep_default_na=True)
    clean_df, report = clean_sales_data(raw_df)

    assert report.removed_duplicates == 1
    assert report.removed_cancelled == 1
    assert len(clean_df) == 2

    analysis = analyze_sales(clean_df)
    assert analysis.overall_total_revenue == 100.0
    assert analysis.total_orders == 1


def test_category_total_equals_overall_total_and_rankings(tmp_path: Path) -> None:
    result = run_sales_pipeline(
        raw_csv_path=tmp_path / "raw.csv",
        clean_csv_path=tmp_path / "clean.csv",
        report_path=tmp_path / "report.txt",
        revenue_chart_path=tmp_path / "rev.png",
        top_chart_path=tmp_path / "top.png",
    )
    analysis: SalesAnalysis = result["analysis"]

    # Required Practical 14 test case: total by category equals the overall total
    category_sum = round(float(analysis.category_revenue["revenue"].sum()), 2)
    monthly_sum = round(float(analysis.monthly_revenue["revenue"].sum()), 2)
    assert math.isclose(category_sum, analysis.overall_total_revenue, abs_tol=1e-6)
    assert math.isclose(analysis.category_total_revenue, analysis.overall_total_revenue, abs_tol=1e-6)
    assert math.isclose(monthly_sum, analysis.overall_total_revenue, abs_tol=1e-6)

    # Top category, product, and customer sanity checks on the sample dataset
    assert analysis.category_revenue.iloc[0]["category"] == "Electronics"
    assert analysis.top_products.iloc[0]["product"] == "Laptop Pro 14"
    assert analysis.top_customers.iloc[0]["customer"] == "Priya Sharma"
    assert analysis.top_customers.iloc[0]["revenue"] == 2330.0


def test_charts_report_and_plain_insights_saved(tmp_path: Path) -> None:
    result = run_sales_pipeline(
        raw_csv_path=tmp_path / "raw.csv",
        clean_csv_path=tmp_path / "clean.csv",
        report_path=tmp_path / "report.txt",
        revenue_chart_path=tmp_path / "rev.png",
        top_chart_path=tmp_path / "top.png",
    )

    paths = result["paths"]
    for key in ("raw_csv", "clean_csv", "report", "revenue_chart", "top_chart"):
        path = paths[key]
        assert path.exists(), f"Missing output file: {key}"
        assert path.stat().st_size > 0, f"Empty output file: {key}"

    # Verify PNG signatures on both chart files
    assert paths["revenue_chart"].read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert paths["top_chart"].read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

    insights: list[str] = result["insights"]
    assert len(insights) >= 5
    assert "removed 10 rows" in insights[0]
    assert "Category == Overall?  : PASS" in result["report_text"]


# ---------------------------------------------------------------------------
# 8. CLI Entrypoint (Test Runner and Demo Report Generator)
# ---------------------------------------------------------------------------


def run_demo(
    output_dir: Optional[Path] = None,
    raw_csv_path: Optional[Path] = None,
) -> None:
    """Run the 5-step sales analysis pipeline and print the report and saved paths."""
    base = output_dir or BASE_DIR
    raw_csv = raw_csv_path or (base / DEFAULT_RAW_CSV_PATH.name)
    generate_sample = raw_csv_path is None

    result = run_sales_pipeline(
        raw_csv_path=raw_csv,
        clean_csv_path=base / DEFAULT_CLEAN_CSV_PATH.name,
        report_path=base / DEFAULT_REPORT_PATH.name,
        revenue_chart_path=base / DEFAULT_REVENUE_CHART_PATH.name,
        top_chart_path=base / DEFAULT_TOP_CHART_PATH.name,
        generate_sample_if_missing=generate_sample,
    )

    print(result["report_text"])
    print("Saved output files:")
    for label, path in result["paths"].items():
        print(f"  - {label}: {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Practical 14: Sales Data Analysis Report")
    parser.add_argument("--test", action="store_true", help="Run automated pytest suite and exit")
    parser.add_argument("--demo", action="store_true", help="Generate sample CSV, charts, and report")
    parser.add_argument("--csv", type=Path, default=None, help="Optional path to an existing raw sales CSV")
    parser.add_argument("--output-dir", type=Path, default=None, help="Directory for generated charts and report")
    args = parser.parse_args()

    if args.test:
        raise SystemExit(pytest.main([__file__, "-v"]))

    if args.demo:
        run_demo(output_dir=args.output_dir, raw_csv_path=args.csv)
        return

    exit_code = pytest.main([__file__, "-v"])
    if exit_code != 0:
        raise SystemExit(exit_code)
    print()
    run_demo(output_dir=args.output_dir, raw_csv_path=args.csv)


if __name__ == "__main__":
    main()
