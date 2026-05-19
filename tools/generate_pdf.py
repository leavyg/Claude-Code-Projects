#!/usr/bin/env python3
"""
Generate an executive summary PDF from processed job data.

Layout:
  Page 1 — Overview stats + key themes paragraph + top picks table
  Pages 2+ — One detail section per top job (score ≥7, max 10)

Usage:
  python tools/generate_pdf.py --input .tmp/processed_jobs.json --query "PM" --location "London"
"""

import argparse
import json
import os
import sys
from datetime import datetime

from dotenv import load_dotenv
from openai import OpenAI
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

load_dotenv()

NAVY   = colors.HexColor("#1F4E79")
BLUE   = colors.HexColor("#2E75B6")
LIGHT  = colors.HexColor("#EBF3FB")
GREY   = colors.HexColor("#666666")
LGREY  = colors.HexColor("#CCCCCC")
WHITE  = colors.white


def _styles():
    base = getSampleStyleSheet()
    return {
        "title":  ParagraphStyle("title",  parent=base["Normal"],  fontSize=20, leading=24, textColor=NAVY,  spaceBefore=0,  spaceAfter=6,  fontName="Helvetica-Bold"),
        "h2":     ParagraphStyle("h2",     parent=base["Normal"],  fontSize=13, leading=16, textColor=BLUE,  spaceBefore=14, spaceAfter=4,  fontName="Helvetica-Bold"),
        "h3":     ParagraphStyle("h3",     parent=base["Normal"],  fontSize=11, leading=14, textColor=NAVY,  spaceBefore=8,  spaceAfter=2,  fontName="Helvetica-Bold"),
        "body":   ParagraphStyle("body",   parent=base["Normal"],  fontSize=10, leading=14, textColor=colors.black, spaceBefore=2, spaceAfter=4),
        "meta":   ParagraphStyle("meta",   parent=base["Normal"],  fontSize=9,  leading=12, textColor=GREY,  spaceBefore=0,  spaceAfter=6),
        "bullet": ParagraphStyle("bullet", parent=base["Normal"],  fontSize=10, leading=13, textColor=colors.black, leftIndent=14, spaceBefore=1, spaceAfter=2),
        "url":    ParagraphStyle("url",    parent=base["Normal"],  fontSize=9,  leading=12, textColor=colors.HexColor("#0563C1")),
    }


def _ai_themes(client: OpenAI, jobs: list, query: str, location: str) -> str:
    top = jobs[:10]
    summaries = "\n".join(
        f"- {j.get('title')} at {j.get('company')}: {j.get('requirements_summary', '')}"
        for j in top
    )
    try:
        resp = client.chat.completions.create(
            model="gpt-4o",
            messages=[{
                "role": "user",
                "content": (
                    f"Based on these {query} job listings"
                    f"{' in ' + location if location else ''}:\n{summaries}\n\n"
                    "Write a concise 2-3 sentence executive summary paragraph describing "
                    "key themes, common requirements, and market insights. "
                    "Be direct and professional. No bullet points."
                ),
            }],
            max_tokens=160,
            temperature=0.3,
        )
        return resp.choices[0].message.content.strip()
    except Exception:
        return (
            f"Analysis of the available {query} listings"
            f"{' in ' + location if location else ''} reveals a range of roles "
            "with varying requirements. Review the top picks below for the strongest matches."
        )


def generate_pdf(
    input_path: str,
    query: str = "",
    location: str = "",
    output_path: str = None,
) -> str:
    with open(input_path) as f:
        data = json.load(f)

    jobs     = data.get("jobs", [])
    stats    = data.get("stats", {})
    query    = query    or data.get("query",    "Job Search")
    location = location or data.get("location", "")

    if not jobs:
        sys.exit("No jobs to generate PDF from — check process_jobs output.")

    api_key = os.getenv("OPENAI_API_KEY")
    client  = OpenAI(api_key=api_key) if api_key else None

    top_jobs = [j for j in jobs if (j.get("quality_score") or 0) >= 7][:10]
    if not top_jobs:
        top_jobs = jobs[:10]

    if not output_path:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = f".tmp/jobs_{ts}.pdf"

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        leftMargin=inch,
        rightMargin=inch,
        topMargin=inch,
        bottomMargin=inch,
    )

    S = _styles()
    story = []

    # ── Page 1: Executive Summary ─────────────────────────────────────────────

    story.append(Paragraph("Job Search Report", S["title"]))

    meta_parts = [f"<b>Role:</b> {query}"]
    if location:
        meta_parts.append(f"<b>Location:</b> {location}")
    meta_parts.append(f"<b>Date:</b> {datetime.now().strftime('%d %B %Y')}")
    story.append(Paragraph("&nbsp;&nbsp;|&nbsp;&nbsp;".join(meta_parts), S["meta"]))
    story.append(HRFlowable(width="100%", thickness=1.5, color=NAVY, spaceAfter=10))

    # Overview stats
    story.append(Paragraph("Overview", S["h2"]))
    for label, val in [
        ("Total listings scraped",   stats.get("scraped",      "—")),
        ("After quality filtering",  stats.get("final",        len(jobs))),
        ("Top picks (score ≥ 7)",    len(top_jobs)),
    ]:
        story.append(Paragraph(f"•&nbsp;&nbsp;<b>{label}:</b>&nbsp;{val}", S["bullet"]))

    story.append(Spacer(1, 10))

    # Key themes
    story.append(Paragraph("Key Themes", S["h2"]))
    if client:
        print("Generating AI themes summary...")
        themes = _ai_themes(client, jobs, query, location)
    else:
        themes = f"Found {len(jobs)} quality listings for {query} roles."
    story.append(Paragraph(themes, S["body"]))
    story.append(Spacer(1, 10))

    # Top picks table
    story.append(Paragraph("Top Picks", S["h2"]))

    usable_width = doc.width
    col_w = [0.35 * inch, 2.3 * inch, 1.75 * inch, 1.55 * inch, 0.65 * inch]

    table_data = [["#", "Job Title", "Company", "Location", "Score"]]
    for i, job in enumerate(top_jobs, 1):
        loc = (job.get("location") or "").strip()
        if job.get("remote") and "remote" not in loc.lower():
            loc = f"{loc} (Remote)" if loc else "Remote"
        table_data.append([
            str(i),
            (job.get("title")   or "")[:45],
            (job.get("company") or "")[:28],
            loc[:28],
            str(job.get("quality_score") or ""),
        ])

    tbl = Table(table_data, colWidths=col_w, repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, 0),  NAVY),
        ("TEXTCOLOR",     (0, 0), (-1, 0),  WHITE),
        ("FONTNAME",      (0, 0), (-1, 0),  "Helvetica-Bold"),
        ("FONTSIZE",      (0, 0), (-1, -1), 9),
        ("FONTNAME",      (0, 1), (-1, -1), "Helvetica"),
        ("ROWBACKGROUNDS",(0, 1), (-1, -1), [WHITE, LIGHT]),
        ("ALIGN",         (0, 0), (0, -1),  "CENTER"),
        ("ALIGN",         (-1, 0),(-1, -1), "CENTER"),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
        ("GRID",          (0, 0), (-1, -1), 0.4, LGREY),
        ("TOPPADDING",    (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING",   (0, 0), (-1, -1), 6),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 6),
    ]))
    story.append(tbl)

    # ── Pages 2+: Job Details ─────────────────────────────────────────────────

    for job in top_jobs:
        story.append(PageBreak())

        title   = (job.get("title")   or "Untitled Role")
        company = (job.get("company") or "Unknown Company")
        loc     = (job.get("location") or "").strip()
        if job.get("remote") and "remote" not in loc.lower():
            loc = f"{loc} (Remote)" if loc else "Remote"

        section = []
        section.append(Paragraph(title,   S["h2"]))
        section.append(Paragraph(company, S["h3"]))

        meta = []
        if loc:
            meta.append(f"<b>Location:</b> {loc}")
        if job.get("quality_score"):
            meta.append(f"<b>Score:</b> {job['quality_score']}/10")
        if job.get("salary"):
            meta.append(f"<b>Salary:</b> {job['salary']}")
        if job.get("experience_needed"):
            meta.append(f"<b>Experience:</b> {job['experience_needed']}")
        if meta:
            section.append(Paragraph("&nbsp;&nbsp;|&nbsp;&nbsp;".join(meta), S["meta"]))

        section.append(HRFlowable(width="100%", thickness=0.5, color=LGREY, spaceAfter=8))

        if job.get("requirements_summary"):
            section.append(Paragraph("<b>Key Requirements</b>", S["body"]))
            for sentence in job["requirements_summary"].replace(". ", ".\n").split("\n"):
                s = sentence.strip()
                if s:
                    section.append(Paragraph(f"•&nbsp;&nbsp;{s}", S["bullet"]))
            section.append(Spacer(1, 6))

        apply_url = job.get("apply_url") or job.get("source_url", "")
        if apply_url:
            display = apply_url[:90] + ("…" if len(apply_url) > 90 else "")
            section.append(Paragraph(
                f'<b>Apply:</b> <a href="{apply_url}"><font color="#0563C1"><u>{display}</u></font></a>',
                S["body"],
            ))

        # Keep title + company + meta together; rest flows freely
        story.append(KeepTogether(section[:4]))
        for item in section[4:]:
            story.append(item)

    doc.build(story)
    print(f"PDF saved → {output_path}")
    return output_path


def main():
    parser = argparse.ArgumentParser(description="Generate executive summary PDF")
    parser.add_argument("--input",    required=True)
    parser.add_argument("--query",    default="")
    parser.add_argument("--location", default="")
    parser.add_argument("--output",   default=None)
    args = parser.parse_args()
    generate_pdf(args.input, args.query, args.location, args.output)


if __name__ == "__main__":
    main()
