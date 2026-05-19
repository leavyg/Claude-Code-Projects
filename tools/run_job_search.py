#!/usr/bin/env python3
"""
Orchestrator: runs the full job search pipeline end-to-end.

Usage:
  python tools/run_job_search.py --query "Senior Product Manager" --location "London"
  python tools/run_job_search.py --query "Data Engineer" --location "Remote" --max_results 20
"""

import argparse
import os
import sys
from datetime import datetime

# Ensure tools/ is on the path when run from project root
sys.path.insert(0, os.path.dirname(__file__))

from scrape_jobs import scrape
from process_jobs import process
from export_excel import export_excel
from generate_pdf import generate_pdf


def run(query: str, location: str, max_results: int = 30):
    ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = f".tmp/{ts}"

    divider = "=" * 55
    print(f"\n{divider}")
    print(f"  Job Search Pipeline")
    print(f"  Role:     {query}")
    print(f"  Location: {location}")
    print(f"  Max:      {max_results} results")
    print(f"{divider}\n")

    print("[1/4] Scraping job listings...")
    raw_path = scrape(query, location, max_results, f"{base}_raw.json")

    print(f"\n[2/4] Processing & filtering...")
    processed_path = process(raw_path, query, f"{base}_processed.json")

    print(f"\n[3/4] Exporting Excel...")
    excel_path = export_excel(processed_path, f"{base}_jobs.xlsx")

    print(f"\n[4/4] Generating PDF report...")
    pdf_path = generate_pdf(processed_path, query, location, f"{base}_jobs.pdf")

    print(f"\n{divider}")
    print("  Pipeline complete. Output files:")
    print(f"  Excel : {excel_path}")
    print(f"  PDF   : {pdf_path}")
    print(f"{divider}\n")


def main():
    parser = argparse.ArgumentParser(description="Run the full job search pipeline")
    parser.add_argument("--query",       required=True,        help="Job title or role")
    parser.add_argument("--location",    required=True,        help="Location or 'Remote'")
    parser.add_argument("--max_results", type=int, default=30, help="Max listings to scrape (default: 30)")
    args = parser.parse_args()
    run(args.query, args.location, args.max_results)


if __name__ == "__main__":
    main()
