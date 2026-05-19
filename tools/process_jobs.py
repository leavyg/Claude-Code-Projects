#!/usr/bin/env python3
"""
Process raw scraped job data: extract structured fields, filter by quality, deduplicate.

Usage:
  python tools/process_jobs.py --input .tmp/raw_jobs.json --query "bartender"
"""

import argparse
import json
import os
import sys
from datetime import datetime

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

EXTRACTION_PROMPT = """\
Extract job listing information from the following individual job page content.

Return ONLY a valid JSON object (no markdown fences, no explanation) with exactly these fields:
- "title": job title (string or null)
- "company": company / employer name (string or null)
- "location": city or area (string or null)
- "remote": true if remote or hybrid is explicitly stated, false otherwise (boolean)
- "description": full job description text (string or null)
- "requirements_summary": concise 2-3 sentence summary of key requirements (string or null)
- "experience_needed": years or level e.g. "2+ years", "Entry level", "No experience required" (string or null)
- "apply_url": direct link to apply -- use the source URL if no specific link found (string or null)
- "posted_date": posting date if stated (string or null)
- "salary": only if explicitly stated (string or null)
- "quality_score": integer 1-10 for how much useful detail this listing has

If the content does not appear to contain a job listing, return {{"not_a_job": true}}.

Source URL: {url}

Content:
{content}"""


def extract_job(client: OpenAI, item: dict):
    content = (item.get("raw_content") or "")[:6000]
    url     = item.get("url", "")

    if len(content.strip()) < 50:
        return None

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": EXTRACTION_PROMPT.format(url=url, content=content)}],
        response_format={"type": "json_object"},
        temperature=0,
    )
    raw  = response.choices[0].message.content
    data = json.loads(raw)

    if data.get("not_a_job"):
        return None
    data["source_url"] = url
    return data


def passes_quality_filter(job: dict) -> bool:
    if not (job.get("title") or "").strip():
        return False
    if not (job.get("company") or "").strip():
        return False
    desc = job.get("description") or ""
    if len(desc.split()) < 10:
        return False
    if not (job.get("location") or "").strip() and not job.get("remote"):
        return False
    return True


def process(input_path: str, query: str = "", output_path: str = None) -> str:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        sys.exit("Error: OPENAI_API_KEY not set in .env")

    client = OpenAI(api_key=api_key)

    with open(input_path) as f:
        raw_data = json.load(f)

    raw_results = raw_data.get("results", [])
    print(f"Processing {len(raw_results)} job pages...")

    extracted = []
    for i, item in enumerate(raw_results):
        url = item.get("url", "")
        print(f"  [{i+1}/{len(raw_results)}] {url[:70]}...")
        try:
            job = extract_job(client, item)
            if job:
                extracted.append(job)
                print(f"    -> {job.get('title')} @ {job.get('company')} (score {job.get('quality_score')})")
            else:
                print(f"    -> skipped (not a job / missing fields)")
        except Exception as e:
            print(f"    -> error: {e}", file=sys.stderr)

    print(f"\nExtracted {len(extracted)}, applying quality filter...")

    filtered = [j for j in extracted if passes_quality_filter(j)]
    print(f"After quality filter: {len(filtered)}")

    # Deduplicate on (normalised title + company) — keep highest score
    seen = {}
    for job in filtered:
        key = (
            (job.get("title")   or "").lower().strip(),
            (job.get("company") or "").lower().strip(),
        )
        existing = seen.get(key)
        if not existing or (job.get("quality_score") or 0) > (existing.get("quality_score") or 0):
            seen[key] = job

    deduped = sorted(seen.values(), key=lambda j: j.get("quality_score") or 0, reverse=True)
    print(f"After dedup: {len(deduped)} unique listings")

    if not output_path:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = f".tmp/processed_jobs_{ts}.json"

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    with open(output_path, "w") as f:
        json.dump({
            "query":        raw_data.get("query", query),
            "location":     raw_data.get("location", ""),
            "processed_at": datetime.now().isoformat(),
            "stats": {
                "scraped":      len(raw_results),
                "extracted":    len(extracted),
                "after_filter": len(filtered),
                "final":        len(deduped),
            },
            "jobs": deduped,
        }, f, indent=2)

    print(f"Processed {len(deduped)} jobs -> {output_path}")
    return output_path


def main():
    parser = argparse.ArgumentParser(description="Process raw scraped job data")
    parser.add_argument("--input",  required=True)
    parser.add_argument("--query",  default="")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    process(args.input, args.query, args.output)


if __name__ == "__main__":
    main()
