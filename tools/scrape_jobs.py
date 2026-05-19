#!/usr/bin/env python3
"""
Scrape job listings from Irish job boards via Firecrawl.

Strategy:
  1. Scrape job board search result pages to discover individual job URLs
  2. Scrape each individual job page for full content
  3. Return rich per-job data for processing

Usage:
  python tools/scrape_jobs.py --query "bartender bar staff" --location "Dublin" --max_results 25
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from urllib.parse import quote

from dotenv import load_dotenv

load_dotenv()


def _search_page_urls(query: str, location: str) -> list:
    """Build direct search result page URLs for Irish job boards."""
    city     = location.lower().split()[0]          # "Dublin Ireland" -> "dublin"
    city_cap = city.capitalize()                    # "Dublin"
    kw_slug  = re.sub(r"\s+", "-", query.lower())   # "bar staff" -> "bar-staff"
    kw_enc   = quote(query)

    return [
        f"https://www.jobs.ie/jobs/{kw_slug}/in-{city}",
        f"https://www.irishjobs.ie/jobs/{kw_slug}/in-{city}",
        f"https://ie.jooble.org/jobs-{kw_slug}/{city_cap}",
    ]


def _extract_job_urls(content: str, base_domain: str) -> list:
    """
    Pull individual job page links out of a scraped search-results page.
    Handles jobs.ie, irishjobs.ie, and jooble URL patterns.
    """
    found = []
    seen  = set()

    patterns = [
        # jobs.ie individual job: /job/<slug>/<company>-job<id>
        r"https://www\.jobs\.ie/job/[^)\s\"']+",
        # irishjobs.ie individual job: /job/<id>
        r"https://www\.irishjobs\.ie/job/[^)\s\"']+",
        # jooble individual job: /jdp/
        r"https://ie\.jooble\.org/jdp/[^)\s\"']+",
    ]

    for pattern in patterns:
        for url in re.findall(pattern, content):
            # Strip markdown artefacts
            url = url.rstrip(")].,'\"")
            if url not in seen:
                seen.add(url)
                found.append(url)

    return found


def scrape(query: str, location: str, max_results: int = 25, output_path: str = None) -> str:
    api_key = os.getenv("FIRECRAWL_API_KEY")
    if not api_key:
        sys.exit("Error: FIRECRAWL_API_KEY not set in .env")

    from firecrawl.v1 import V1FirecrawlApp
    app = V1FirecrawlApp(api_key=api_key)

    # ── Step 1: collect individual job URLs from search result pages ──────────
    search_pages = _search_page_urls(query, location)
    job_urls     = []
    seen_urls    = set()

    for url in search_pages:
        print(f"  Discovering jobs from {url[:70]}...")
        try:
            resp    = app.scrape_url(url, formats=["markdown"], wait_for=2500, timeout=30000)
            content = (resp.markdown or "") if resp else ""
            if len(content.strip()) < 200:
                print(f"    Too little content ({len(content)} chars), skipping")
                continue
            new_urls = _extract_job_urls(content, url)
            for u in new_urls:
                if u not in seen_urls:
                    seen_urls.add(u)
                    job_urls.append(u)
            print(f"    Found {len(new_urls)} job links (total so far: {len(job_urls)})")
            time.sleep(1)
        except Exception as e:
            print(f"    Failed: {e}", file=sys.stderr)

        if len(job_urls) >= max_results:
            break

    job_urls = job_urls[:max_results]
    print(f"\nDiscovered {len(job_urls)} individual job URLs, scraping each...")

    # ── Step 2: scrape each individual job page ───────────────────────────────
    results = []
    for i, url in enumerate(job_urls):
        print(f"  [{i+1}/{len(job_urls)}] {url[:70]}...")
        try:
            resp    = app.scrape_url(url, formats=["markdown"], wait_for=2000, timeout=25000)
            content = (resp.markdown or "") if resp else ""
            if len(content.strip()) > 100:
                results.append({
                    "url":         url,
                    "raw_content": content,
                    "title":       url,
                    "source":      "individual_job",
                })
            else:
                print(f"    Skipped — too little content ({len(content)} chars)")
            time.sleep(0.8)
        except Exception as e:
            print(f"    Failed: {e}", file=sys.stderr)

    if not output_path:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = f".tmp/raw_jobs_{ts}.json"

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    with open(output_path, "w") as f:
        json.dump({
            "query":      query,
            "location":   location,
            "scraped_at": datetime.now().isoformat(),
            "total":      len(results),
            "results":    results,
        }, f, indent=2)

    print(f"\nScraped {len(results)} individual job pages -> {output_path}")
    return output_path


def main():
    parser = argparse.ArgumentParser(description="Scrape Irish job board listings via Firecrawl")
    parser.add_argument("--query",       required=True)
    parser.add_argument("--location",    required=True)
    parser.add_argument("--max_results", type=int, default=25)
    parser.add_argument("--output",      default=None)
    args = parser.parse_args()
    scrape(args.query, args.location, args.max_results, args.output)


if __name__ == "__main__":
    main()
