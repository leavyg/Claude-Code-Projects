# Job Search Scraper Workflow

## Objective
Scrape job listings matching specified criteria via Firecrawl, filter for quality using OpenAI, and produce a formatted Excel sheet and executive summary PDF.

---

## Required Inputs
Collect from user before running:

| Input | Example | Required |
|-------|---------|----------|
| Job title / role | "Senior Product Manager", "Data Engineer" | Yes |
| Location | "London", "New York", "Remote" | Yes |
| Max results | 30 (default) | No — reduce to 10 for a quick test |

---

## Prerequisites

Ensure `.env` contains:
```
OPENAI_API_KEY=sk-...
FIRECRAWL_API_KEY=fc-...
```

---

## Run the Full Pipeline

```bash
python tools/run_job_search.py --query "ROLE" --location "LOCATION" --max_results 30
```

This runs all 4 steps and outputs two files to `.tmp/`:
- `{timestamp}_jobs.xlsx` — formatted Excel sheet
- `{timestamp}_jobs.pdf` — executive summary PDF

---

## Run Individual Steps

**Step 1 — Scrape only:**
```bash
python tools/scrape_jobs.py --query "Software Engineer" --location "London" --output .tmp/raw.json
```

**Step 2 — Process only (on existing raw data):**
```bash
python tools/process_jobs.py --input .tmp/raw.json --query "Software Engineer" --output .tmp/processed.json
```

**Step 3 — Excel only (on existing processed data):**
```bash
python tools/export_excel.py --input .tmp/processed.json --output .tmp/jobs.xlsx
```

**Step 4 — PDF only (on existing processed data):**
```bash
python tools/generate_pdf.py --input .tmp/processed.json --query "Software Engineer" --location "London"
```

---

## Quality Filter Rules

A listing is **dropped** if any of the following are true:
- Job title is missing or empty
- Company name is missing or empty
- Description is fewer than 10 words
- Location is missing AND the listing is not marked as remote

---

## Edge Cases

### No results returned from scrape
- Verify `FIRECRAWL_API_KEY` is set and correct in `.env`
- Simplify the query (e.g. "Engineer" instead of "Senior Full-Stack Engineer")
- Reduce `--max_results` to 10 and retry

### All listings filtered out after processing
- Check `.tmp/*_raw.json` — if `raw_content` fields are empty, Firecrawl returned no content
- Try running `scrape_jobs.py` alone to debug
- Loosen the quality filter temporarily: edit `passes_quality_filter()` in `tools/process_jobs.py`

### Firecrawl rate limit (HTTP 429 error)
- Increase the `time.sleep(1)` delay in `scrape_jobs.py` to `3` seconds
- Reduce `--max_results` to 10–15

### PDF text looks cut off
- The `content[:4000]` truncation in `process_jobs.py` limits extraction input — increase if needed
- Check reportlab logs for layout warnings

### OpenAI JSON parse error
- The extraction prompt uses `response_format: json_object` which forces valid JSON
- If it still fails, the raw API response is logged to stderr — check for model error messages

---

## How Scraping Works

1. **Firecrawl search** — runs 3 targeted queries against job board sites (Greenhouse, Lever, Workday, LinkedIn)
2. **Google Jobs scrape** — scrapes the Google Jobs search results page as a supplement
3. Each result returns markdown content, which is passed to OpenAI for structured extraction

## How Processing Works

1. OpenAI GPT-4o reads each scraped page and extracts: title, company, location, remote status, description, requirements summary, experience needed, apply URL, salary, quality score
2. Quality filter drops incomplete listings (see rules above)
3. Deduplication keeps the highest-scored version of any (title + company) pair
4. Output sorted by quality score, highest first

## Output Details

**Excel columns:** Job Title · Company · Location · Key Requirements · Experience Needed · Apply (hyperlink) · Score · Salary (only if ≥50% of listings have it)

**PDF structure:** Executive summary page (overview stats + AI themes paragraph + top picks table) followed by one detail section per top job (score ≥7, max 10 jobs)

---

## Notes
- All outputs go to `.tmp/` with a timestamp prefix — they are disposable and regeneratable
- The `.tmp/` directory is gitignored
- Firecrawl credits are consumed per search call and per scrape — a 30-result run uses roughly 4 search calls + 1 scrape call
- OpenAI costs: ~30 GPT-4o calls for extraction + 1 call for PDF themes summary
