"""Practical 15: Student Performance Dashboard using Streamlit, Pandas, Matplotlib, and pytest."""

from __future__ import annotations

import argparse
import csv
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Sequence

import matplotlib

matplotlib.use("Agg")
from matplotlib.figure import Figure
import pandas as pd
import pytest

try:
    import streamlit as st
except ImportError:  # pragma: no cover - allows non-Streamlit environments to import core logic
    st = None  # type: ignore[assignment]

# ---------------------------------------------------------------------------
# 1. Configuration & Constants
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_SAMPLE_CSV_PATH = BASE_DIR / "sample_student_marks.csv"
DEFAULT_RESULTS_CSV_PATH = BASE_DIR / "student_performance_results.csv"

IDENTITY_COLUMNS = ["student_id", "student_name", "class"]
MIN_MARK = 0.0
MAX_MARK = 100.0
PASS_MARK = 35.0

SAMPLE_SUBJECTS = ["Math", "Science", "English", "Computer", "History"]
SAMPLE_STUDENT_ROWS: list[list[Any]] = [
    # Two passed students tied at Rank 1 (total = 460) -> next passed rank is 3
    ["STU-101", "Aarav Mehta", "Class 10-A", 95, 92, 88, 96, 89],
    ["STU-102", "Priya Sharma", "Class 10-B", 90, 94, 91, 95, 90],
    # Rank 3 (total = 435)
    ["STU-103", "Rohan Verma", "Class 10-A", 88, 86, 84, 90, 87],
    # Rank 4 (total = 405)
    ["STU-104", "Sneha Iyer", "Class 10-C", 82, 79, 85, 81, 78],
    # Rank 5 tied (total = 370) -> next passed rank is 7
    ["STU-105", "Vikram Rao", "Class 10-B", 74, 72, 76, 75, 73],
    ["STU-106", "Ananya Nair", "Class 10-C", 70, 78, 74, 76, 72],
    # Rank 7 (total = 310)
    ["STU-107", "Kabir Joshi", "Class 10-A", 65, 60, 62, 63, 60],
    # Rank 8 (boundary pass: 35 in History, total = 240)
    ["STU-108", "Meera Kulkarni", "Class 10-B", 52, 50, 53, 50, 35],
    # Failed students (below 35 in at least one subject -> excluded from ranking)
    ["STU-109", "Neha Kapoor", "Class 10-A", 96, 95, 92, 94, 30],  # High total (407) but fails History
    ["STU-110", "Arjun Malhotra", "Class 10-C", 28, 65, 70, 60, 55],  # Fails Math
    ["STU-111", "Devika Menon", "Class 10-B", 45, 34, 60, 58, 50],  # Fails Science (34 < 35)
]


class MarksValidationError(ValueError):
    """Raised when uploaded CSV structure or mark values violate Practical 15 rules."""


@dataclass(frozen=True)
class ComputedPerformance:
    """Validated and computed student performance table plus metadata."""

    results_df: pd.DataFrame
    subject_columns: list[str]
    classes: list[str]


def create_sample_marks_csv(csv_path: Path = DEFAULT_SAMPLE_CSV_PATH) -> Path:
    """Write the built-in sample student marks CSV to disk."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(IDENTITY_COLUMNS + SAMPLE_SUBJECTS)
        writer.writerows(SAMPLE_STUDENT_ROWS)
    return csv_path


def get_sample_csv_bytes() -> bytes:
    """Return the built-in sample student marks CSV as UTF-8 bytes."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(IDENTITY_COLUMNS + SAMPLE_SUBJECTS)
    writer.writerows(SAMPLE_STUDENT_ROWS)
    return buffer.getvalue().encode("utf-8")


# ---------------------------------------------------------------------------
# 2. Step 1: Validate Uploaded CSV Columns & Mark Ranges
# ---------------------------------------------------------------------------


def _canonicalize_columns(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Normalize required identity column names and extract subject columns."""
    df = raw_df.copy()
    cleaned_headers = [str(col).strip() for col in df.columns]
    if len(set(cleaned_headers)) != len(cleaned_headers):
        raise MarksValidationError("Duplicate column names found in CSV header.")
    df.columns = cleaned_headers

    lower_to_actual = {col.lower(): col for col in df.columns}
    missing = [req for req in IDENTITY_COLUMNS if req not in lower_to_actual]
    if missing:
        raise MarksValidationError(
            f"Missing required column(s): {', '.join(missing)}. "
            f"Required columns are: {', '.join(IDENTITY_COLUMNS)} plus at least one subject column."
        )

    rename_map = {lower_to_actual[req]: req for req in IDENTITY_COLUMNS}
    df = df.rename(columns=rename_map)

    subject_columns = [col for col in df.columns if col not in IDENTITY_COLUMNS]
    if not subject_columns:
        raise MarksValidationError("CSV must contain at least one subject mark column.")

    return df, subject_columns


def validate_student_marks_df(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Validate required columns, identity fields, numeric marks, and 0..100 bounds."""
    if raw_df is None or raw_df.empty:
        raise MarksValidationError("Uploaded CSV contains no student rows.")

    df, subject_columns = _canonicalize_columns(raw_df)

    for col in IDENTITY_COLUMNS:
        series = df[col].astype("string").str.strip()
        if series.isna().any() or (series == "").any():
            raise MarksValidationError(f"Column '{col}' contains missing or blank values.")
        df[col] = series.astype(str)

    if df["student_id"].duplicated().any():
        dups = sorted(df.loc[df["student_id"].duplicated(), "student_id"].unique().tolist())
        raise MarksValidationError(f"Duplicate student_id value(s) found: {', '.join(dups)}.")

    invalid_errors: list[str] = []
    for subj in subject_columns:
        raw_vals = df[subj]
        numeric_vals = pd.to_numeric(raw_vals, errors="coerce")

        bad_numeric_mask = numeric_vals.isna()
        if bad_numeric_mask.any():
            bad_ids = df.loc[bad_numeric_mask, "student_id"].tolist()
            invalid_errors.append(
                f"Subject '{subj}' has missing/non-numeric mark(s) for student(s): {', '.join(bad_ids)}"
            )
            continue

        out_of_range_mask = (numeric_vals < MIN_MARK) | (numeric_vals > MAX_MARK)
        if out_of_range_mask.any():
            offenders = [
                f"{sid} ({val})"
                for sid, val in zip(df.loc[out_of_range_mask, "student_id"], numeric_vals.loc[out_of_range_mask])
            ]
            invalid_errors.append(
                f"Subject '{subj}' has marks outside 0 to 100 for: {', '.join(offenders)}"
            )
            continue

        df[subj] = numeric_vals.astype(float)

    if invalid_errors:
        raise MarksValidationError(" | ".join(invalid_errors))

    return df, subject_columns


# ---------------------------------------------------------------------------
# 3. Step 2: Compute Totals, Percentages, Grades, Pass/Fail, and Ranks
# ---------------------------------------------------------------------------


def assign_grade(percentage: float, status: str) -> str:
    """Assign letter grade; failing any subject forces grade 'F'."""
    if status == "Fail":
        return "F"
    if percentage >= 90.0:
        return "A+"
    if percentage >= 80.0:
        return "A"
    if percentage >= 70.0:
        return "B"
    if percentage >= 60.0:
        return "C"
    if percentage >= 50.0:
        return "D"
    return "E"


def compute_student_results(raw_df: pd.DataFrame) -> ComputedPerformance:
    """Validate marks and compute totals, percentages, grades, pass/fail status, and ranks."""
    df, subject_columns = validate_student_marks_df(raw_df)
    marks_df = df[subject_columns]

    df["total"] = marks_df.sum(axis=1).round(2)
    max_possible = MAX_MARK * len(subject_columns)
    df["percentage"] = ((df["total"] / max_possible) * 100.0).round(2)

    failed_lists: list[str] = []
    statuses: list[str] = []
    for _, row in marks_df.iterrows():
        failed_subjs = [subj for subj in subject_columns if float(row[subj]) < PASS_MARK]
        if failed_subjs:
            statuses.append("Fail")
            failed_lists.append(", ".join(failed_subjs))
        else:
            statuses.append("Pass")
            failed_lists.append("None")

    df["status"] = statuses
    df["failed_subjects"] = failed_lists
    df["grade"] = [
        assign_grade(float(pct), status) for pct, status in zip(df["percentage"], df["status"])
    ]

    # Ranks apply ONLY to passed students; equal totals share a rank (competition ranking: 1, 1, 3).
    df["rank"] = pd.Series(pd.NA, index=df.index, dtype="Int64")
    passed_mask = df["status"] == "Pass"
    if passed_mask.any():
        df.loc[passed_mask, "rank"] = (
            df.loc[passed_mask, "total"].rank(method="min", ascending=False).astype("Int64")
        )

    df = df.sort_values(
        by=["rank", "total", "student_name"],
        ascending=[True, False, True],
        na_position="last",
    ).reset_index(drop=True)

    classes = sorted(df["class"].unique().tolist())
    return ComputedPerformance(results_df=df, subject_columns=subject_columns, classes=classes)


# ---------------------------------------------------------------------------
# 4. Step 3: Filter Results by Class, Subject, and Status
# ---------------------------------------------------------------------------


def filter_performance(
    computed: ComputedPerformance,
    selected_classes: Optional[Sequence[str]] = None,
    selected_subjects: Optional[Sequence[str]] = None,
    status_filter: str = "All",
) -> tuple[pd.DataFrame, list[str]]:
    """Filter computed student results by class, selected subjects, and pass/fail status."""
    df = computed.results_df.copy()

    if selected_classes is not None:
        df = df.loc[df["class"].isin(list(selected_classes))].copy()

    if status_filter in {"Pass", "Fail"}:
        df = df.loc[df["status"] == status_filter].copy()

    if selected_subjects is None:
        active_subjects = list(computed.subject_columns)
    else:
        active_subjects = [s for s in computed.subject_columns if s in set(selected_subjects)]

    return df.reset_index(drop=True), active_subjects


def format_download_csv(filtered_df: pd.DataFrame, active_subjects: Sequence[str]) -> bytes:
    """Serialize filtered performance results (with rank '-' for failed students) to UTF-8 CSV."""
    ordered_cols = [
        "rank",
        "student_id",
        "student_name",
        "class",
        *active_subjects,
        "total",
        "percentage",
        "grade",
        "status",
        "failed_subjects",
    ]
    export_df = filtered_df[[col for col in ordered_cols if col in filtered_df.columns]].copy()
    if "rank" in export_df.columns:
        export_df["rank"] = export_df["rank"].astype("string").fillna("-")
    return export_df.to_csv(index=False).encode("utf-8")


# ---------------------------------------------------------------------------
# 5. Step 4: Charts (Matplotlib Figures for Streamlit & Headless Verification)
# ---------------------------------------------------------------------------


def build_performance_charts(
    filtered_df: pd.DataFrame,
    active_subjects: Sequence[str],
) -> tuple[Figure, Figure]:
    """Create subject performance and grade/rank charts for the active filtered slice."""
    # Figure 1: Subject-wise Average Marks & Pass Rate
    fig_subj = Figure(figsize=(11, 4.4), dpi=130)
    ax1, ax2 = fig_subj.subplots(1, 2)
    fig_subj.suptitle("Subject Performance Overview", fontsize=12, fontweight="bold")

    if filtered_df.empty or not active_subjects:
        for ax, title in ((ax1, "Average Marks by Subject"), (ax2, "Pass Rate (%) by Subject")):
            ax.set_title(title)
            ax.text(0.5, 0.5, "No matching data", ha="center", va="center", transform=ax.transAxes)
            ax.set_xticks([])
            ax.set_yticks([])
    else:
        subj_means = [float(filtered_df[s].mean()) for s in active_subjects]
        subj_pass_rates = [float((filtered_df[s] >= PASS_MARK).mean() * 100.0) for s in active_subjects]

        bars1 = ax1.bar(active_subjects, subj_means, color="#2563eb", width=0.55)
        ax1.axhline(PASS_MARK, color="#dc2626", linestyle="--", linewidth=1.2, label="Pass Mark (35)")
        ax1.set_title("Average Marks by Subject")
        ax1.set_ylabel("Average Marks (0-100)")
        ax1.set_ylim(0, 112)
        ax1.tick_params(axis="x", rotation=15)
        ax1.grid(axis="y", linestyle="--", alpha=0.35)
        ax1.legend(loc="upper right", fontsize=8)
        for bar in bars1:
            val = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, val + 1.5, f"{val:.1f}", ha="center", va="bottom", fontsize=8)

        bars2 = ax2.bar(active_subjects, subj_pass_rates, color="#059669", width=0.55)
        ax2.set_title("Subject Pass Rate (%)")
        ax2.set_ylabel("Pass Rate (%)")
        ax2.set_ylim(0, 115)
        ax2.tick_params(axis="x", rotation=15)
        ax2.grid(axis="y", linestyle="--", alpha=0.35)
        for bar in bars2:
            val = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width() / 2, val + 1.5, f"{val:.1f}%", ha="center", va="bottom", fontsize=8)

    fig_subj.tight_layout()

    # Figure 2: Grade Distribution & Top Ranked Students
    fig_dist = Figure(figsize=(11, 4.4), dpi=130)
    ax3, ax4 = fig_dist.subplots(1, 2)
    fig_dist.suptitle("Grades & Ranked Student Totals", fontsize=12, fontweight="bold")

    if filtered_df.empty:
        for ax, title in ((ax3, "Grade Distribution"), (ax4, "Top Ranked Students (Passed Only)")):
            ax.set_title(title)
            ax.text(0.5, 0.5, "No matching data", ha="center", va="center", transform=ax.transAxes)
            ax.set_xticks([])
            ax.set_yticks([])
    else:
        grade_order = ["A+", "A", "B", "C", "D", "E", "F"]
        counts = filtered_df["grade"].value_counts()
        present_grades = [g for g in grade_order if counts.get(g, 0) > 0]
        present_counts = [int(counts[g]) for g in present_grades]
        grade_colors = ["#16a34a" if g != "F" else "#dc2626" for g in present_grades]

        bars3 = ax3.bar(present_grades, present_counts, color=grade_colors, width=0.55)
        ax3.set_title("Grade Distribution")
        ax3.set_xlabel("Grade")
        ax3.set_ylabel("Students")
        ax3.margins(y=0.18)
        ax3.grid(axis="y", linestyle="--", alpha=0.35)
        for bar in bars3:
            val = bar.get_height()
            ax3.text(bar.get_x() + bar.get_width() / 2, val, f"{int(val)}", ha="center", va="bottom", fontsize=9)

        passed_df = filtered_df.loc[filtered_df["status"] == "Pass"].head(8)
        if passed_df.empty:
            ax4.set_title("Top Ranked Students (Passed Only)")
            ax4.text(0.5, 0.5, "No passed students in filter", ha="center", va="center", transform=ax4.transAxes)
            ax4.set_xticks([])
            ax4.set_yticks([])
        else:
            rev_passed = passed_df.iloc[::-1]
            labels = [f"#{int(r)} {n}" for r, n in zip(rev_passed["rank"], rev_passed["student_name"])]
            hbars = ax4.barh(labels, rev_passed["total"], color="#7c3aed")
            ax4.set_title("Top Ranked Students (Passed Only)")
            ax4.set_xlabel("Total Marks")
            ax4.margins(x=0.18)
            ax4.grid(axis="x", linestyle="--", alpha=0.35)
            for bar in hbars:
                val = bar.get_width()
                ax4.text(val, bar.get_y() + bar.get_height() / 2, f" {val:.0f}", va="center", ha="left", fontsize=8)

    fig_dist.tight_layout()
    return fig_subj, fig_dist


# ---------------------------------------------------------------------------
# 6. Streamlit Web Dashboard
# ---------------------------------------------------------------------------


def render_dashboard() -> None:  # pragma: no cover - exercised via streamlit run / AppTest
    """Render the interactive Streamlit Student Performance Dashboard."""
    if st is None:
        raise RuntimeError("Streamlit is required to run the web dashboard. Install with: pip install streamlit")

    st.set_page_config(
        page_title="Practical 15: Student Performance Dashboard",
        page_icon=":bar_chart:",
        layout="wide",
    )
    st.title("Student Performance Dashboard")
    st.caption(
        "Upload a student marks CSV to validate scores (0-100), compute grades and pass/fail status "
        "(fail if any subject < 35), rank passed students with shared ties, filter, visualize, and download results."
    )

    with st.sidebar:
        st.header("1. Upload & Data Source")
        uploaded_file = st.file_uploader("Upload Student Marks CSV", type=["csv"])
        st.download_button(
            label="Download Sample CSV Template",
            data=get_sample_csv_bytes(),
            file_name="sample_student_marks.csv",
            mime="text/csv",
        )

    if uploaded_file is not None:
        try:
            raw_df = pd.read_csv(uploaded_file)
        except Exception as exc:
            st.error(f"Could not read uploaded CSV: {exc}")
            st.stop()
        source_label = f"Uploaded file: `{uploaded_file.name}`"
    else:
        raw_df = pd.read_csv(io.BytesIO(get_sample_csv_bytes()))
        source_label = "Using built-in sample dataset (`sample_student_marks.csv`). Upload a CSV in the sidebar to analyze your own file."

    st.info(source_label)

    # Step 1 & 2: Validate columns/marks and compute results
    try:
        computed = compute_student_results(raw_df)
    except MarksValidationError as exc:
        st.error(f"Validation failed: {exc}")
        st.stop()

    # Step 3: Class, Subject, and Status filters
    with st.sidebar:
        st.header("2. Filters")
        selected_classes = st.multiselect(
            "Filter by Class",
            options=computed.classes,
            default=computed.classes,
        )
        selected_subjects = st.multiselect(
            "Filter by Subject",
            options=computed.subject_columns,
            default=computed.subject_columns,
        )
        status_filter = st.radio(
            "Result Status",
            options=["All", "Pass", "Fail"],
            horizontal=True,
        )

    filtered_df, active_subjects = filter_performance(
        computed,
        selected_classes=selected_classes,
        selected_subjects=selected_subjects,
        status_filter=status_filter,
    )

    # Summary KPIs
    total_students = len(filtered_df)
    passed_count = int((filtered_df["status"] == "Pass").sum()) if total_students else 0
    failed_count = total_students - passed_count
    pass_rate = (passed_count / total_students * 100.0) if total_students else 0.0
    avg_pct = float(filtered_df["percentage"].mean()) if total_students else 0.0

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Students", total_students)
    k2.metric("Passed", passed_count)
    k3.metric("Failed", failed_count)
    k4.metric("Pass Rate", f"{pass_rate:.1f}%")
    k5.metric("Avg Percentage", f"{avg_pct:.1f}%")

    # Step 4: Rank list & complete results table
    display_cols = [
        "rank",
        "student_id",
        "student_name",
        "class",
        *active_subjects,
        "total",
        "percentage",
        "grade",
        "status",
        "failed_subjects",
    ]
    display_df = filtered_df[[c for c in display_cols if c in filtered_df.columns]].copy()
    display_df["rank"] = display_df["rank"].astype("string").fillna("-")

    tab_rank, tab_all = st.tabs(["Rank List (Passed Students)", "All Filtered Students"])
    with tab_rank:
        ranked_only = display_df.loc[display_df["status"] == "Pass"]
        if ranked_only.empty:
            st.warning("No passed students match the current filters.")
        else:
            st.dataframe(ranked_only, width="stretch", hide_index=True)

    with tab_all:
        if display_df.empty:
            st.warning("No students match the current filters.")
        else:
            st.dataframe(display_df, width="stretch", hide_index=True)

    # Charts
    st.subheader("Performance Charts")
    fig_subj, fig_dist = build_performance_charts(filtered_df, active_subjects)
    st.pyplot(fig_subj, width="stretch")
    st.pyplot(fig_dist, width="stretch")

    # Step 5: Download results button
    st.subheader("Export Results")
    st.download_button(
        label="Download Computed Results (CSV)",
        data=format_download_csv(filtered_df, active_subjects),
        file_name="student_performance_results.csv",
        mime="text/csv",
    )


# ---------------------------------------------------------------------------
# 7. Automated Tests (pytest)
# ---------------------------------------------------------------------------


def test_column_and_range_validation() -> None:
    # Valid boundary marks (0, 35, 100)
    valid_df = pd.DataFrame(
        [
            {"student_id": "S1", "student_name": "Ana", "class": "10-A", "Math": 0, "Science": 100},
            {"student_id": "S2", "student_name": "Ben", "class": "10-A", "Math": 35, "Science": 35},
        ]
    )
    computed = compute_student_results(valid_df)
    assert len(computed.results_df) == 2

    # Missing required column -> rejected
    missing_col_df = pd.DataFrame([{"student_id": "S1", "student_name": "Ana", "Math": 80}])
    with pytest.raises(MarksValidationError, match="Missing required column"):
        compute_student_results(missing_col_df)

    # Mark > 100 -> rejected
    over_100_df = pd.DataFrame(
        [{"student_id": "S1", "student_name": "Ana", "class": "10-A", "Math": 101, "Science": 80}]
    )
    with pytest.raises(MarksValidationError, match="outside 0 to 100"):
        compute_student_results(over_100_df)

    # Mark < 0 -> rejected
    under_0_df = pd.DataFrame(
        [{"student_id": "S1", "student_name": "Ana", "class": "10-A", "Math": -1, "Science": 80}]
    )
    with pytest.raises(MarksValidationError, match="outside 0 to 100"):
        compute_student_results(under_0_df)

    # Non-numeric mark -> rejected
    bad_num_df = pd.DataFrame(
        [{"student_id": "S1", "student_name": "Ana", "class": "10-A", "Math": "abc", "Science": 80}]
    )
    with pytest.raises(MarksValidationError, match="non-numeric"):
        compute_student_results(bad_num_df)

    # Duplicate student_id -> rejected
    dup_id_df = pd.DataFrame(
        [
            {"student_id": "S1", "student_name": "Ana", "class": "10-A", "Math": 70, "Science": 70},
            {"student_id": "S1", "student_name": "Bob", "class": "10-A", "Math": 80, "Science": 80},
        ]
    )
    with pytest.raises(MarksValidationError, match="Duplicate student_id"):
        compute_student_results(dup_id_df)


def test_fail_below_35_in_any_subject_and_excluded_from_rank() -> None:
    df = pd.DataFrame(
        [
            # Scores 100, 100, 34 -> total 234, but fails because 34 < 35
            {"student_id": "S1", "student_name": "HighFail", "class": "10-A", "Math": 100, "Science": 100, "English": 34},
            # Scores 35, 35, 35 -> total 105, passes with boundary mark 35
            {"student_id": "S2", "student_name": "BoundaryPass", "class": "10-A", "Math": 35, "Science": 35, "English": 35},
        ]
    )
    res = compute_student_results(df).results_df.set_index("student_id")

    assert res.loc["S1", "status"] == "Fail"
    assert res.loc["S1", "grade"] == "F"
    assert res.loc["S1", "failed_subjects"] == "English"
    assert pd.isna(res.loc["S1", "rank"])

    assert res.loc["S2", "status"] == "Pass"
    assert res.loc["S2", "rank"] == 1


def test_tied_rank_1_next_rank_is_3() -> None:
    """Required Practical 15 test case: two students tied at rank 1 -> next rank is 3."""
    df = pd.DataFrame(
        [
            {"student_id": "S1", "student_name": "Aarav", "class": "10-A", "Math": 95, "Science": 95, "English": 90},
            {"student_id": "S2", "student_name": "Priya", "class": "10-B", "Math": 90, "Science": 92, "English": 98},
            {"student_id": "S3", "student_name": "Rohan", "class": "10-A", "Math": 85, "Science": 85, "English": 80},
            # Higher total (290) than S1/S2 (280), but fails English (20 < 35) -> must NOT get ranked
            {"student_id": "S4", "student_name": "Neha", "class": "10-B", "Math": 100, "Science": 100, "English": 20},
        ]
    )
    res = compute_student_results(df).results_df.set_index("student_id")

    assert res.loc["S1", "total"] == 280.0
    assert res.loc["S2", "total"] == 280.0
    assert res.loc["S1", "rank"] == 1
    assert res.loc["S2", "rank"] == 1
    assert res.loc["S3", "rank"] == 3
    assert res.loc["S4", "status"] == "Fail"
    assert pd.isna(res.loc["S4", "rank"])


def test_filters_charts_and_download_csv(tmp_path: Path) -> None:
    sample_csv = create_sample_marks_csv(tmp_path / "sample.csv")
    raw_df = pd.read_csv(sample_csv)
    computed = compute_student_results(raw_df)

    # Filter to Class 10-A and 2 subjects
    filtered_df, active_subjects = filter_performance(
        computed,
        selected_classes=["Class 10-A"],
        selected_subjects=["Math", "Computer"],
        status_filter="All",
    )
    assert set(filtered_df["class"]) == {"Class 10-A"}
    assert active_subjects == ["Math", "Computer"]

    # Charts build cleanly and can save valid PNGs
    fig_subj, fig_dist = build_performance_charts(filtered_df, active_subjects)
    subj_png = tmp_path / "subj.png"
    dist_png = tmp_path / "dist.png"
    fig_subj.savefig(subj_png)
    fig_dist.savefig(dist_png)
    assert subj_png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert dist_png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

    # Download CSV contains expected columns and '-' for failed student ranks
    csv_bytes = format_download_csv(filtered_df, active_subjects)
    downloaded_df = pd.read_csv(io.BytesIO(csv_bytes))
    assert list(downloaded_df.columns) == [
        "rank",
        "student_id",
        "student_name",
        "class",
        "Math",
        "Computer",
        "total",
        "percentage",
        "grade",
        "status",
        "failed_subjects",
    ]
    assert "-" in set(downloaded_df["rank"].astype(str))


def test_streamlit_dashboard_renders_and_filters() -> None:
    apptest_mod = pytest.importorskip("streamlit.testing.v1")
    at = apptest_mod.AppTest.from_file(str(Path(__file__).resolve())).run(timeout=15)

    assert not at.exception
    metric_values = [m.value for m in at.metric]
    assert metric_values[:3] == ["11", "8", "3"]
    assert len(at.dataframe) == 2

    # Apply Class filter in sidebar and verify KPIs update dynamically
    at.sidebar.multiselect[0].set_value(["Class 10-A"]).run(timeout=15)
    assert not at.exception
    filtered_metrics = [m.value for m in at.metric]
    assert filtered_metrics[:3] == ["4", "3", "1"]


# ---------------------------------------------------------------------------
# 8. CLI Demo & Entrypoint
# ---------------------------------------------------------------------------


def run_demo() -> None:
    """Create sample CSV, compute results, save downloadable CSV, and print rank summary."""
    sample_csv = create_sample_marks_csv(DEFAULT_SAMPLE_CSV_PATH)
    raw_df = pd.read_csv(sample_csv)
    computed = compute_student_results(raw_df)

    results_bytes = format_download_csv(computed.results_df, computed.subject_columns)
    DEFAULT_RESULTS_CSV_PATH.write_bytes(results_bytes)

    display_df = computed.results_df[
        ["rank", "student_id", "student_name", "class", "total", "percentage", "grade", "status", "failed_subjects"]
    ].copy()
    display_df["rank"] = display_df["rank"].astype("string").fillna("-")

    print("PRACTICAL 15: STUDENT PERFORMANCE DASHBOARD SUMMARY")
    print("=" * 72)
    print(display_df.to_string(index=False))
    print("\nSaved files:")
    print(f"  - Sample input CSV : {sample_csv}")
    print(f"  - Results CSV      : {DEFAULT_RESULTS_CSV_PATH}")
    print(f"\nTo launch the interactive Streamlit web app, run:\n  streamlit run \"{Path(__file__).name}\"")


def main() -> None:
    parser = argparse.ArgumentParser(description="Practical 15: Student Performance Dashboard")
    parser.add_argument("--test", action="store_true", help="Run automated pytest suite and exit")
    parser.add_argument("--demo", action="store_true", help="Run sample ranking demo and exit")
    args = parser.parse_args()

    if args.test:
        raise SystemExit(pytest.main([__file__, "-v"]))

    if args.demo:
        run_demo()
        return

    exit_code = pytest.main([__file__, "-v"])
    if exit_code != 0:
        raise SystemExit(exit_code)
    print()
    run_demo()


def _running_inside_streamlit() -> bool:
    """Return True when executed via `streamlit run` or Streamlit AppTest."""
    if st is None:
        return False
    try:
        from streamlit.runtime.scriptrunner_utils.script_run_context import get_script_run_ctx

        return get_script_run_ctx(suppress_warning=True) is not None
    except Exception:
        return bool(getattr(st, "runtime", None) and st.runtime.exists())


if __name__ == "__main__":
    if _running_inside_streamlit():
        render_dashboard()
    else:
        main()
