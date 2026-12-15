import math
import os
from datetime import datetime

import pandas as pd
from openpyxl.chart import BarChart, Reference

DEFAULT_CSV = os.path.join("data", "sales.csv")
OUTPUT_FOLDER = "output"
OUTPUT_FILE = os.path.join(OUTPUT_FOLDER, "monthly_sales_report.xlsx")
REJECTED_FILE = os.path.join(OUTPUT_FOLDER, "rejected_rows.txt")

REQUIRED_COLUMNS = ["order_date", "order_id", "product", "region", "quantity", "unit_price"]


def get_file_path(prompt):
    path = input(prompt).strip()
    if not path:
        return DEFAULT_CSV
    return path


def clean_text(value):
    """Turn any cell value into a stripped string. Missing values become ''."""
    if pd.isna(value):
        return ""
    return str(value).strip()


def validate_row(row):
    """Returns (record, None) if the row is valid, or (None, reason) if not."""
    order_id = clean_text(row["order_id"])
    product = clean_text(row["product"])
    region = clean_text(row["region"])

    if not order_id:
        return None, "Missing order_id"
    if not product:
        return None, "Missing product"
    if not region:
        return None, "Missing region"

    try:
        order_date = datetime.strptime(clean_text(row["order_date"]), "%Y-%m-%d").date()
    except ValueError:
        return None, "Invalid order_date (use YYYY-MM-DD)"

    try:
        quantity = int(clean_text(row["quantity"]))
    except ValueError:
        return None, "Quantity is not a whole number"
    if quantity <= 0:
        return None, "Quantity must be greater than zero"

    try:
        unit_price = float(clean_text(row["unit_price"]))
    except ValueError:
        return None, "Unit price is not a number"
    if not math.isfinite(unit_price) or unit_price <= 0:
        return None, "Unit price must be a positive number"

    record = {
        "order_date": order_date,
        "order_id": order_id,
        "product": product,
        "region": region,
        "quantity": quantity,
        "unit_price": unit_price,
        "line_total": round(quantity * unit_price, 2),
    }
    return record, None


def load_and_clean(file_path):
    """Returns (clean_df, rejected_list, error_message)."""
    try:
        # dtype=str: read everything as text so WE decide what is valid
        raw = pd.read_csv(file_path, dtype=str, keep_default_na=False)
    except FileNotFoundError:
        return None, [], f"File not found: {file_path}"
    except PermissionError:
        return None, [], f"No permission to read: {file_path}"
    except pd.errors.EmptyDataError:
        return None, [], "The file is empty."
    except (pd.errors.ParserError, UnicodeDecodeError):
        return None, [], "Could not read the file as a CSV."

    raw.columns = [str(col).strip().lower() for col in raw.columns]

    missing = [col for col in REQUIRED_COLUMNS if col not in raw.columns]
    if missing:
        return None, [], "Missing required column(s): " + ", ".join(missing)

    valid_rows = []
    rejected = []

    for index, row in raw.iterrows():
        record, reason = validate_row(row)

        if record is None:
            line_number = index + 2  # +1 for the header line, +1 because index starts at 0
            data_text = ", ".join(clean_text(row[col]) for col in REQUIRED_COLUMNS)
            rejected.append(f"Line {line_number}: {reason} | Data: {data_text}")
        else:
            valid_rows.append(record)

    if not valid_rows:
        return None, [], f"No valid rows found. {len(rejected)} row(s) were rejected."

    clean_df = pd.DataFrame(valid_rows)
    return clean_df, rejected, None


def build_summaries(clean_df):
    product_summary = (
        clean_df.groupby("product", as_index=False)
        .agg(total_quantity=("quantity", "sum"), total_sales=("line_total", "sum"))
        .sort_values("total_sales", ascending=False)
        .reset_index(drop=True)
    )
    region_summary = (
        clean_df.groupby("region", as_index=False)
        .agg(total_quantity=("quantity", "sum"), total_sales=("line_total", "sum"))
        .sort_values("total_sales", ascending=False)
        .reset_index(drop=True)
    )

    product_summary["total_sales"] = product_summary["total_sales"].round(2)
    region_summary["total_sales"] = region_summary["total_sales"].round(2)
    return product_summary, region_summary


def check_totals(clean_df, product_summary, region_summary):
    """Returns (grand_total, True/False) - do product and region totals reconcile?"""
    grand_total = round(float(clean_df["line_total"].sum()), 2)
    product_total = round(float(product_summary["total_sales"].sum()), 2)
    region_total = round(float(region_summary["total_sales"].sum()), 2)

    matches = abs(grand_total - product_total) < 0.01 and abs(grand_total - region_total) < 0.01
    return grand_total, matches


def add_grand_total(sheet, summary, grand_total):
    row = len(summary) + 3  # header row + data rows + one blank row
    sheet.cell(row=row, column=1, value="Grand Total")
    sheet.cell(row=row, column=2, value=int(summary["total_quantity"].sum()))
    sheet.cell(row=row, column=3, value=grand_total)


def add_chart(sheet, summary):
    last_row = len(summary) + 1  # row 1 is the header

    chart = BarChart()
    chart.type = "col"
    chart.title = "Sales by Product"
    chart.x_axis.title = "Product"
    chart.y_axis.title = "Total Sales"
    chart.legend = None

    values = Reference(sheet, min_col=3, min_row=1, max_row=last_row)       # total_sales
    categories = Reference(sheet, min_col=1, min_row=2, max_row=last_row)   # product names
    chart.add_data(values, titles_from_data=True)
    chart.set_categories(categories)

    sheet.add_chart(chart, "F2")


def write_excel(clean_df, product_summary, region_summary, grand_total):
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)

    with pd.ExcelWriter(OUTPUT_FILE, engine="openpyxl") as writer:
        clean_df.to_excel(writer, sheet_name="Raw Data", index=False)
        product_summary.to_excel(writer, sheet_name="Product Summary", index=False)
        region_summary.to_excel(writer, sheet_name="Region Summary", index=False)

        add_grand_total(writer.sheets["Product Summary"], product_summary, grand_total)
        add_grand_total(writer.sheets["Region Summary"], region_summary, grand_total)
        add_chart(writer.sheets["Product Summary"], product_summary)


def write_rejected_file(rejected):
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)

    with open(REJECTED_FILE, "w", encoding="utf-8") as file:
        file.write("REJECTED ROWS NOTE\n")
        file.write("=" * 40 + "\n")
        if rejected:
            file.write("\n".join(rejected) + "\n")
        else:
            file.write("No rejected rows.\n")


def load_sales():
    path = get_file_path(f"Enter sales CSV path (Enter for {DEFAULT_CSV}): ")
    clean_df, rejected, error = load_and_clean(path)

    if error:
        print(f"Error: {error}")
        return None, []

    print("Sales data loaded.")
    print(f"Valid rows    : {len(clean_df)}")
    print(f"Rejected rows : {len(rejected)}")
    return clean_df, rejected


def show_summary(clean_df):
    if clean_df is None:
        print("No data yet. Choose option 1 first.")
        return

    product_summary, region_summary = build_summaries(clean_df)
    grand_total, matches = check_totals(clean_df, product_summary, region_summary)

    print("Sales by product:")
    print(product_summary.to_string(index=False, float_format="{:,.2f}".format))
    print()
    print("Sales by region:")
    print(region_summary.to_string(index=False, float_format="{:,.2f}".format))
    print()
    print(f"Grand total: {grand_total:,.2f}")
    print("Product and region totals match grand total:", "Yes" if matches else "NO - check data")


def show_rejected(clean_df, rejected):
    if clean_df is None:
        print("No data yet. Choose option 1 first.")
        return

    print("Rejected rows:")
    if not rejected:
        print("No rejected rows.")
        return

    for item in rejected:
        print(item)


def export_report(clean_df, rejected):
    if clean_df is None:
        print("No data yet. Choose option 1 first.")
        return

    product_summary, region_summary = build_summaries(clean_df)
    grand_total, matches = check_totals(clean_df, product_summary, region_summary)

    if not matches:
        print("Totals do not reconcile. Report not created.")
        return

    try:
        write_excel(clean_df, product_summary, region_summary, grand_total)
        write_rejected_file(rejected)
    except PermissionError:
        print("Cannot write the file. If the Excel report is open, close it and try again.")
        return
    except OSError as err:
        print(f"Could not save the report: {err}")
        return

    print("Report created.")
    print(f"Excel report  : {OUTPUT_FILE}")
    print(f"Rejected note : {REJECTED_FILE}")
    print(f"Grand total   : {grand_total:,.2f}")


def menu_selection():
    clean_df = None
    rejected = []
    menu = (
        "\n1 Load and Clean Sales CSV\n"
        "2 Show Summary\n"
        "3 Show Rejected Rows\n"
        "4 Export Excel Report\n"
        "5 Exit"
    )

    while True:
        print(menu)

        try:
            slt = int(input("Select the option: "))
        except ValueError:
            print("Enter valid option.")
            continue

        if slt == 1:
            new_df, new_rejected = load_sales()
            if new_df is not None:
                clean_df = new_df
                rejected = new_rejected
        elif slt == 2:
            show_summary(clean_df)
        elif slt == 3:
            show_rejected(clean_df, rejected)
        elif slt == 4:
            export_report(clean_df, rejected)
        elif slt == 5:
            print("Goodbye.")
            break
        else:
            print("Enter valid option.")


def main():
    menu_selection()

main()