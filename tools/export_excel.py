#!/usr/bin/env python3
"""
Export processed job data to a formatted Excel file.

Usage:
  python tools/export_excel.py --input .tmp/processed_jobs.json
"""

import argparse
import json
import os
import sys
from datetime import datetime

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

load_dotenv_done = False
try:
    from dotenv import load_dotenv
    load_dotenv()
    load_dotenv_done = True
except ImportError:
    pass


HEADER_BG = "1F4E79"
HEADER_FG = "FFFFFF"
GREEN_FILL = "C6EFCE"
AMBER_FILL = "FFEB9C"
RED_FILL   = "FFC7CE"
ALT_ROW_BG = "EBF3FB"


def export_excel(input_path: str, output_path: str = None) -> str:
    with open(input_path) as f:
        data = json.load(f)

    jobs = data.get("jobs", [])
    if not jobs:
        sys.exit("No jobs to export — check process_jobs output.")

    # Only include salary column if ≥50% of jobs have it
    salary_count = sum(1 for j in jobs if (j.get("salary") or "").strip())
    include_salary = salary_count >= len(jobs) * 0.5

    # Column definitions: (header label, data key)
    columns = [
        ("Job Title",         "title"),
        ("Company",           "company"),
        ("Location",          "location_display"),
        ("Key Requirements",  "requirements_summary"),
        ("Experience Needed", "experience_needed"),
        ("Apply",             "apply_url"),
        ("Score",             "quality_score"),
    ]
    if include_salary:
        columns.append(("Salary", "salary"))

    col_widths = {
        "Job Title":         32,
        "Company":           22,
        "Location":          20,
        "Key Requirements":  58,
        "Experience Needed": 20,
        "Apply":             10,
        "Score":             8,
        "Salary":            20,
    }

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Job Listings"

    header_font      = Font(bold=True, size=11, color=HEADER_FG)
    header_fill      = PatternFill("solid", fgColor=HEADER_BG)
    header_align     = Alignment(horizontal="center", vertical="center", wrap_text=True)

    title_font       = Font(bold=True, size=10)
    wrap_align       = Alignment(wrap_text=True, vertical="top")
    center_top_align = Alignment(horizontal="center", vertical="top")
    top_align        = Alignment(vertical="top")

    green_fill = PatternFill("solid", fgColor=GREEN_FILL)
    amber_fill = PatternFill("solid", fgColor=AMBER_FILL)
    red_fill   = PatternFill("solid", fgColor=RED_FILL)
    alt_fill   = PatternFill("solid", fgColor=ALT_ROW_BG)

    # Write headers
    for col_idx, (label, _) in enumerate(columns, start=1):
        cell = ws.cell(row=1, column=col_idx, value=label)
        cell.font      = header_font
        cell.fill      = header_fill
        cell.alignment = header_align

    ws.row_dimensions[1].height = 28
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(columns))}1"

    # Write data rows
    for row_idx, job in enumerate(jobs, start=2):
        loc = (job.get("location") or "").strip()
        if job.get("remote") and "remote" not in loc.lower():
            loc = f"{loc} (Remote)" if loc else "Remote"
        job["location_display"] = loc

        is_alt = (row_idx % 2 == 0)

        for col_idx, (label, field) in enumerate(columns, start=1):
            value = job.get(field)
            cell  = ws.cell(row=row_idx, column=col_idx)

            if is_alt and field not in ("quality_score",):
                cell.fill = alt_fill

            if field == "apply_url" and value:
                cell.value     = "Apply →"
                cell.hyperlink = value
                cell.font      = Font(color="0563C1", underline="single", size=10)
                cell.alignment = center_top_align

            elif field == "quality_score" and value is not None:
                cell.value     = value
                cell.alignment = center_top_align
                cell.font      = Font(bold=True, size=10)
                if value >= 7:
                    cell.fill = green_fill
                elif value >= 5:
                    cell.fill = amber_fill
                else:
                    cell.fill = red_fill

            elif field == "title":
                cell.value     = value or ""
                cell.font      = title_font
                cell.alignment = wrap_align

            elif field in ("requirements_summary", "location_display"):
                cell.value     = value or ""
                cell.alignment = wrap_align

            else:
                cell.value     = value or ""
                cell.alignment = top_align

    # Column widths and row heights
    for col_idx, (label, _) in enumerate(columns, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = col_widths.get(label, 18)

    for row_idx in range(2, len(jobs) + 2):
        ws.row_dimensions[row_idx].height = 65

    if not output_path:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = f".tmp/jobs_{ts}.xlsx"

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    wb.save(output_path)
    print(f"Excel saved → {output_path}")
    return output_path


def main():
    parser = argparse.ArgumentParser(description="Export processed jobs to Excel")
    parser.add_argument("--input",  required=True, help="Processed JSON file path")
    parser.add_argument("--output", default=None,  help="Output .xlsx path")
    args = parser.parse_args()
    export_excel(args.input, args.output)


if __name__ == "__main__":
    main()
