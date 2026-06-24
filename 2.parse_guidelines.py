import fitz  # PyMuPDF
import json
import os
import time
from datetime import datetime
from groq import Groq

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE         = r"D:\STUDIES\Internship\Vikas Anna\Assignment\Testing"
API_KEY_FILE = os.path.join(BASE, "Groq_api3.txt")
PDF_PATH     = r"D:\STUDIES\Internship\Vikas Anna\Assignment\Testing\WaiverPro-User-Guidelines-WITH-DISCREPANCIES.pdf"
OUTPUT_PATH  = os.path.join(BASE, "2_extraction", "json_data", "guidelines_parsed.json")
LOG_PATH     = os.path.join(BASE, "logs", "parse_guidelines.log")

MODEL_NAME = "llama-3.3-70b-versatile"

# ── Section -> URL mapping (hardcoded from the guideline's own "URL" labels) ──
# This removes any AI guessing for page_url. The AI only extracts TEXT;
# WE assign the correct URL based on which section/page the text came from.
# "NO_URL" = content with no dedicated route (e.g. the New Application panel),
# excluded from live comparison since there's nothing to fetch.
SECTION_URL_MAP = {
    "Cover":      "NO_URL",
    "TOC":        "NO_URL",
    "Section 1":  "NO_URL",                          # About This Guide - no UI page
    "Section 2":  "/",                                # Landing page
    "Section 3":  "/login",
    "Section 4":  "/dashboard/my-applications",        # Sidebar/header shared layout -> visible on this page
    "Section 5":  "/dashboard/my-applications",
    "Section 6":  "NO_URL",                           # New Application panel - no dedicated URL
    "Section 7":  "/dashboard/facilities",
    "Section 8":  "/dashboard/action-items",
    "Section 9":  "/dashboard/user-management",
    "Section 10": "/dashboard/announcements",
    "Section 11 FAQs":    "/dashboard/faqs",
    "Section 11 Tickets": "/dashboard/tickets",
    "Section 11 Contact": "/dashboard/contact",
    "Section 12": "/dashboard/settings",
    "Section 13 Privacy": "/privacy",
    "Section 13 Terms":   "/terms",
    "Section 14": "NO_URL",                            # Appendix - reference table, not a page
}

VALID_URLS = [
    "/", "/login", "/dashboard/my-applications", "/dashboard/facilities",
    "/dashboard/action-items", "/dashboard/user-management",
    "/dashboard/announcements", "/dashboard/settings", "/dashboard/faqs",
    "/dashboard/tickets", "/dashboard/contact", "/privacy", "/terms",
]

# ── Logger ─────────────────────────────────────────────────────────────────────
def log(msg):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {msg}"
    print(line)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")

# ── Step 1: Read API Key ───────────────────────────────────────────────────────
log("Reading Groq API key...")
with open(API_KEY_FILE, "r") as f:
    api_key = f.read().strip()
client = Groq(api_key=api_key)
log("API key loaded ✅")

# ── Step 2: Extract text from PDF, PAGE BY PAGE, tagged with section ─────────
# Instead of one giant blob, we split per-page and detect which "SECTION X"
# heading each page belongs to, carrying forward the last seen section.
# This lets us correctly assign page_url per chunk instead of per whole-PDF.
log(f"Reading PDF: {PDF_PATH}")
doc = fitz.open(PDF_PATH)

import re

page_sections = []  # list of (page_number, section_label, raw_text)

# Page-number-based section boundaries (most reliable — based on the PDF's
# actual table of contents / structure, which we already know precisely):
#   Page 1: Cover | Page 2: Table of Contents | Page 3: Section 1 (About)
#   Page 4-5: Section 2 (Landing) | Page 6: Section 3 (Sign In)
#   Page 7-8: Section 4 (Workspace/Nav) | Page 9-10: Section 5 (My Applications)
#   Page 11-12: Section 6 (New Application) | Page 13-14: Section 7 (Facilities)
#   Page 15-16: Section 8 (Action Items) | Page 17: Section 9 (User Mgmt)
#   Page 18: Section 10 (Announcements) | Page 19-22: Section 11 (Support)
#   Page 23-24: Section 12 (Settings) | Page 25-26: Section 13 (Legal)
#   Page 27: Section 14 (Appendix)
PAGE_TO_SECTION = {
    1: "Cover", 2: "TOC", 3: "Section 1",
    4: "Section 2", 5: "Section 2",
    6: "Section 3",
    7: "Section 4", 8: "Section 4",
    9: "Section 5", 10: "Section 5",
    11: "Section 6", 12: "Section 6",
    13: "Section 7", 14: "Section 7",
    15: "Section 8", 16: "Section 8",
    17: "Section 9",
    18: "Section 10",
    # Section 11 split by sub-page: 19=FAQs, 20-21=Tickets, 22=Contact
    19: "Section 11 FAQs",
    20: "Section 11 Tickets", 21: "Section 11 Tickets",
    22: "Section 11 Contact",
    23: "Section 12", 24: "Section 12",
    # Section 13 split by sub-page: 25=Privacy, 26=Terms
    25: "Section 13 Privacy",
    26: "Section 13 Terms",
    27: "Section 14",
}

for i, page in enumerate(doc):
    text = page.get_text()
    page_num = i + 1
    section = PAGE_TO_SECTION.get(page_num, "Section 1")
    page_sections.append((page_num, section, text.strip()))
    log(f"  Extracted page {page_num}/{len(doc)} -> {section}")

log(f"PDF extraction complete. Total pages: {len(doc)} ✅")

# ── Step 3: Build chunks PER SECTION (never mix two sections in one chunk) ───
# This guarantees every chunk has ONE correct page_url, no ambiguity for the AI.
from collections import defaultdict
text_by_section = defaultdict(list)
for page_num, section, text in page_sections:
    if section in ("Cover", "TOC"):
        continue
    text_by_section[section].append(text)

def chunk_text(text, max_chars=3500):
    chunks = []
    while len(text) > max_chars:
        split_at = text.rfind("\n", 0, max_chars)
        if split_at == -1:
            split_at = max_chars
        chunks.append(text[:split_at])
        text = text[split_at:]
    if text:
        chunks.append(text)
    return chunks

work_items = []  # (section_label, chunk_text)
for section, texts in text_by_section.items():
    full = "\n\n".join(texts)
    for c in chunk_text(full):
        work_items.append((section, c))

log(f"Split into {len(work_items)} section-tagged chunks for processing ✅")

# ── Helper: salvage truncated JSON array ──────────────────────────────────────
def salvage_json_array(raw):
    last_close = raw.rfind("}")
    if last_close == -1:
        return None
    trimmed = raw[:last_close + 1]
    if not trimmed.startswith("["):
        trimmed = "[" + trimmed
    trimmed = trimmed.rstrip()
    if not trimmed.endswith("]"):
        trimmed += "]"
    try:
        return json.loads(trimmed)
    except json.JSONDecodeError:
        return None

# ── Step 4: Send each section-chunk to Groq AI (page_url decided by US, not AI) ─
SYSTEM_PROMPT = """You are a UI compliance rule extractor.
Given raw text from ONE section of a user guidelines PDF for a web application
called WaiverPro, extract every UI rule, label, button text, heading, placeholder,
navigation item, table column, or expected text content mentioned.

Do NOT include a "page_url" field - that will be assigned separately.

Return ONLY a valid JSON array. No explanation, no markdown, no code blocks, no backticks.
Each item must have these exact fields:
{
  "section_title": "title of the section (e.g. 'Signing In', 'Facilities')",
  "component_type": "button|heading|nav_item|table_column|placeholder|footer|tab|link|contact_info|toggle_label|chart_label|status_chip|page_subheading|card_heading|last_updated|tagline|waiver_tab|search_placeholder|sidebar_brand|sidebar_label|nav_section_label|input_placeholder|page_heading",
  "expected_text_content": "exact text that should appear on the UI",
  "notes": "brief explanation"
}

Only include items that have a clear expected_text_content from the UI.
Skip generic descriptions. Focus on verifiable UI text."""

all_rules = []
for idx, (section, chunk) in enumerate(work_items):
    log(f"Sending chunk {idx+1}/{len(work_items)} [{section}] to Groq AI...")

    max_retries = 4
    for attempt in range(max_retries):
        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": f"Extract UI rules from this {section} text:\n\n{chunk}"}
                ],
                temperature=0.1,
                max_tokens=6000,
            )
            raw = response.choices[0].message.content.strip()

            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            raw = raw.strip()

            try:
                rules = json.loads(raw)
            except json.JSONDecodeError:
                rules = salvage_json_array(raw)
                if rules is not None:
                    log(f"  Chunk {idx+1}: response was truncated, salvaged {len(rules)} complete rules ⚠️")

            if isinstance(rules, list):
                for r in rules:
                    r["section"] = section  # WE assign this, not the AI
                all_rules.extend(rules)
                log(f"  Chunk {idx+1}: extracted {len(rules)} rules ✅")
            else:
                log(f"  Chunk {idx+1}: unexpected format, skipping ⚠️")
            break

        except Exception as e:
            err_str = str(e)
            is_retryable = "503" in err_str or "rate_limit" in err_str.lower() or "429" in err_str
            if is_retryable and attempt < max_retries - 1:
                wait = 10 * (attempt + 1)
                log(f"  Chunk {idx+1}: server busy ({e}), retrying in {wait}s... ⚠️")
                time.sleep(wait)
            else:
                log(f"  Chunk {idx+1}: Error — {e} ❌")
                break

    time.sleep(1)

# ── Step 5: Assign page_url deterministically from SECTION_URL_MAP ───────────
# Sections are now pre-split by exact sub-page (e.g. "Section 11 FAQs" vs
# "Section 11 Tickets"), so this is now a simple, reliable direct lookup —
# no keyword guessing needed.
def assign_url(rule):
    section = rule.get("section", "")
    return SECTION_URL_MAP.get(section, "NO_URL")

for rule in all_rules:
    rule["page_url"] = assign_url(rule)

# Drop rules with NO_URL (no live page to compare against) or invalid URLs
before = len(all_rules)
all_rules = [r for r in all_rules if r["page_url"] in VALID_URLS]
dropped = before - len(all_rules)
if dropped:
    log(f"Dropped {dropped} rules with no dedicated live page (NO_URL sections) ⚠️")

# ── Step 6: Deduplicate ────────────────────────────────────────────────────────
seen = set()
unique_rules = []
for rule in all_rules:
    key = (rule.get("page_url"), rule.get("component_type"), rule.get("expected_text_content"))
    if key not in seen:
        seen.add(key)
        unique_rules.append(rule)

log(f"Deduplication: {len(all_rules)} → {len(unique_rules)} unique rules ✅")

# ── Step 7: Add rule IDs and metadata ─────────────────────────────────────────
for i, rule in enumerate(unique_rules):
    rule["rule_id"] = f"RULE-{str(i+1).zfill(3)}"
    rule["extracted_at"] = datetime.now().isoformat()

# ── Step 8: Save output ────────────────────────────────────────────────────────
output = {
    "document": "WaiverPro User Guidelines & Reference Manual",
    "version": "1.0",
    "effective_date": "June 2026",
    "total_rules": len(unique_rules),
    "extracted_at": datetime.now().isoformat(),
    "rules": unique_rules
}

with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
    json.dump(output, f, indent=2, ensure_ascii=False)

log(f"\n✅ Done! {len(unique_rules)} rules saved to: {OUTPUT_PATH}")

# ── Summary by URL ──────────────────────────────────────────────────────────────
from collections import Counter
url_counts = Counter(r["page_url"] for r in unique_rules)
log("\n📊 Rules per URL:")
for url, count in sorted(url_counts.items()):
    log(f"   {url}: {count} rules")