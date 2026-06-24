import json
import os
import time
from datetime import datetime
from groq import Groq

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE              = r"D:\STUDIES\Internship\Vikas Anna\Assignment\Testing"
API_KEY_FILE      = os.path.join(BASE, "Groq_api6.txt")
GUIDELINES_PATH   = os.path.join(BASE, "2_extraction", "json_data", "guidelines_parsed.json")
LIVE_UI_PATH      = r"D:\STUDIES\Internship\Vikas Anna\Assignment\2_extraction\json_data\live_ui_extracted.json"
OUTPUT_PATH       = os.path.join(BASE, "4_reports", "discrepancy_report.json")
LOG_PATH          = os.path.join(BASE, "logs", "compare_agent.log")

MODEL_NAME = "llama-3.3-70b-versatile"

# ── Logger ─────────────────────────────────────────────────────────────────────
def log(msg):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {msg}"
    print(line)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")

# ── Step 1: Load API key ───────────────────────────────────────────────────────
log("Reading Groq API key...")
with open(API_KEY_FILE, "r") as f:
    api_key = f.read().strip()
client = Groq(api_key=api_key)
log("API key loaded ✅")

# ── Step 2: Load both JSON files ──────────────────────────────────────────────
log(f"Loading guidelines: {GUIDELINES_PATH}")
with open(GUIDELINES_PATH, "r", encoding="utf-8") as f:
    guidelines_data = json.load(f)
rules = guidelines_data.get("rules", [])
log(f"Loaded {len(rules)} guideline rules ✅")

log(f"Loading live UI data: {LIVE_UI_PATH}")
with open(LIVE_UI_PATH, "r", encoding="utf-8") as f:
    live_data = json.load(f)
pages = live_data.get("pages", [])
log(f"Loaded {len(pages)} live pages ✅")

# ── Step 2b: Load EXISTING report if present, so we can RESUME ───────────────
# This means: if a previous run got cut off (e.g. quota limit), re-running this
# script will SKIP pages already compared and only process what's missing.
all_results = []
already_done_urls = set()
if os.path.exists(OUTPUT_PATH):
    try:
        with open(OUTPUT_PATH, "r", encoding="utf-8") as f:
            existing = json.load(f)
        all_results = existing.get("results", [])
        already_done_urls = set(r.get("page_url") for r in all_results)
        log(f"Found existing report with {len(all_results)} results across {len(already_done_urls)} pages — will RESUME, skipping those ✅")
    except Exception as e:
        log(f"⚠️ Could not load existing report ({e}), starting fresh")

# ── Step 3: Map URL path -> page data ─────────────────────────────────────────
live_by_url = {}
for pg in pages:
    url = pg["page_url"]
    live_by_url[url] = pg

def page_elements_structured(pg):
    """Return a deduplicated structured list of elements for the LLM prompt.
    Using a list (not a flat text blob) lets the model match per-element
    reliably without free-associating across a wall of unstructured text."""
    seen = set()
    items = []
    for el in pg["elements"]:
        t = (el.get("actual_text_content") or el.get("placeholder") or "").strip()
        ctype = el.get("component_type", "")
        key = (ctype, t)
        if key in seen or not t:
            continue
        seen.add(key)
        items.append({"component_type": ctype, "text": t})
    return items

# ── Step 4: Group guideline rules by page_url, drop rules with no real URL ───
rules_by_url = {}
dropped_invalid = 0
for r in rules:
    url = r.get("page_url", "")
    if not url or url not in live_by_url:
        dropped_invalid += 1
        continue
    rules_by_url.setdefault(url, []).append(r)

if dropped_invalid:
    log(f"⚠️ Dropped {dropped_invalid} rules with invalid/unmatched page_url (not in live data)")

log(f"Guideline rules span {len(rules_by_url)} unique URLs")
log(f"Live UI data spans {len(live_by_url)} unique URLs")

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

# ── Helper: save current progress to disk ─────────────────────────────────────
def save_progress(results):
    total = len(results)
    flagged_total = sum(1 for r in results if r.get("discrepancy_flag"))
    output = {
        "report_generated_at": datetime.now().isoformat(),
        "total_rules_checked": total,
        "total_discrepancies": flagged_total,
        "pass_count": total - flagged_total,
        "disclaimer": "This is an automated compliance check, not a manual QA replacement. AI-generated discrepancy reasons should be reviewed by a human before action.",
        "results": results
    }
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

# ── Step 5: AI comparison per page ────────────────────────────────────────────
SYSTEM_PROMPT = """You are a strict UI compliance auditor for a healthcare web app called WaiverPro.

You will be given:
1. A list of EXPECTED rules from the official guidelines PDF for one page (with section references).
2. The ACTUAL extracted live UI elements from that same page (real HTML elements with their text).

Your job: For EACH expected rule, determine if it is satisfied by the actual UI elements.
Match loosely on meaning (case-insensitive, ignore minor whitespace/punctuation differences),
but flag genuine mismatches (different wording, missing element, wrong text, wrong date, etc.)

IMPORTANT EXCEPTION - count badges: Status chips, tabs, and filter labels (e.g.
"Draft", "Submitted", "All") are expected to show a live item count appended to
them (e.g. "Draft 112", "Submitted 0", "All 347"). This is confirmed by the
guideline document's own example screenshot, which shows these exact labels
with numbers attached. If the actual text is the expected label PLUS a trailing
number (with or without a space), this is a MATCH, not a mismatch - do NOT flag
it. Only flag it if the label text itself is wrong, missing, or the number is
clearly not a count (e.g. random text instead of a number).

IMPORTANT EXCEPTION - combined heading+subheading: Some expected text combines
a heading and its subheading/description into one string (e.g. "Support
Tickets — Track and manage your support tickets."). On the live site, these
often render as TWO separate elements (e.g. an h1 "Support Tickets" and a
separate p "Track and manage your support tickets."). If you can find BOTH
parts somewhere in the actual UI elements (even as separate lines), this is a
MATCH - do NOT flag it as missing just because they're not combined into one
element.

GENERAL RULE - component type is not the content: The "component_type" field
(e.g. "link", "button", "nav_item", "heading") describes how the guideline
AUTHOR described the element, not a strict technical requirement. HTML tag
choice (e.g. <button> vs <a>) is an implementation detail that doesn't change
what the user sees or does. If the expected TEXT matches, never flag a
mismatch solely because the live element's tag/component_type differs from
what was expected (e.g. a clickable button styled as a link still satisfies
text described as a "link"). Only flag a component_type issue if the actual
element's ROLE is fundamentally different from what's expected (e.g. expected
a clickable action but found plain static text with no interactivity at all).

GENERAL RULE - "or" option lists describe a set of possible values, not a
checklist: When the guideline describes a field as one of several named
options joined by "or" (e.g. "a status badge — Active, Upcoming, or Expired"),
this means each individual item on the live page shows ONE of these values,
not that ALL listed options must appear simultaneously somewhere on the page.
Do NOT flag a discrepancy just because only a subset of the listed option
values happens to be visible in the current data - that reflects the live
data state, not a content or implementation defect. Only flag it if the
actual values shown are NOT among the documented set of valid options at all.

GENERAL RULE - empty/placeholder expected values: If expected_text_content is
an empty string or clearly unspecified, do not flag a discrepancy based on
that empty value alone. Use the component_type and notes fields to find ANY
plausible corresponding live element; if one exists in a sensible location,
treat it as a match. Only flag if no corresponding element of that type exists
anywhere in the page at all.

Return ONLY a valid JSON array, no markdown, no explanation outside JSON, no backticks.
Each item must have these exact fields:
{
  "rule_id": "the rule_id from input",
  "guideline_reference": "Section X: section_title",
  "page_url": "the page url",
  "component_type": "component type",
  "expected_text_content": "what guideline says",
  "actual_text_content": "the actual text found on the live site for this component, even if it does not match the expected text (e.g. 'Getting Started' when 'Sign In' was expected). Only use null if truly NO element of this type exists anywhere on the page at all.",
  "discrepancy_flag": true or false,
  "discrepancy_reason": "clear explanation of why it matches or doesn't match"
}

Be precise. If the actual UI clearly contains the expected text (even if styled differently), discrepancy_flag = false.
If text differs, is missing, or contradicts the guideline, discrepancy_flag = true with a clear reason."""

quota_exhausted = False

for url, page_rules in rules_by_url.items():
    if url in already_done_urls:
        log(f"\nSkipping page: {url} (already in existing report) ⏭️")
        continue

    if quota_exhausted:
        log(f"\nSkipping page: {url} (quota exhausted this run, will resume next time) ⏭️")
        continue

    log(f"\nComparing page: {url} ({len(page_rules)} rules)")

    live_page = live_by_url.get(url)
    structured_elements = page_elements_structured(live_page)

    expected_compact = [
        {
            "rule_id": r.get("rule_id"),
            "section": r.get("section"),
            "section_title": r.get("section_title"),
            "component_type": r.get("component_type"),
            "expected_text_content": r.get("expected_text_content"),
            "notes": r.get("notes", ""),
        }
        for r in page_rules
    ]

    user_prompt = f"""PAGE URL: {url}

EXPECTED RULES (from guidelines PDF):
{json.dumps(expected_compact, indent=2)}

ACTUAL LIVE UI ELEMENTS (extracted from real website — each entry is one unique element):
{json.dumps(structured_elements, indent=2)}

IMPORTANT: For each rule, look through the element list above for the best matching element.
If you cannot find any element matching the expected text, set actual_text_content to null.
NEVER invent or copy text from a different rule's element as the actual_text_content.
"""

    max_retries = 3
    comparisons = None
    for attempt in range(max_retries):
        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt}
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
                comparisons = json.loads(raw)
            except json.JSONDecodeError:
                comparisons = salvage_json_array(raw)
                if comparisons is not None:
                    log(f"  ⚠️ Response truncated, salvaged {len(comparisons)} comparisons")
            break

        except Exception as e:
            err_str = str(e)
            is_daily_quota = "tokens per day" in err_str or "TPD" in err_str
            is_retryable = ("503" in err_str or "rate_limit" in err_str.lower() or "429" in err_str) and not is_daily_quota

            if is_daily_quota:
                log(f"  ❌ DAILY TOKEN QUOTA EXHAUSTED. Stopping for now — progress is saved. Run again later to resume. ({e})")
                quota_exhausted = True
                break
            elif is_retryable and attempt < max_retries - 1:
                wait = 10 * (attempt + 1)
                log(f"  ⚠️ Server busy ({e}), retrying in {wait}s...")
                time.sleep(wait)
            else:
                log(f"  ❌ Error comparing page: {e}")
                break

    if isinstance(comparisons, list):
        # Build a lookup so we can stamp notes onto each result deterministically
        notes_by_rule_id = {r.get("rule_id"): r.get("notes", "") for r in page_rules}
        for c in comparisons:
            c["screenshot_path"] = live_page.get("screenshot_path")
            c["retrieved_at"] = live_page.get("extracted_at")
            # Carry notes from guideline (deterministic — not LLM-generated)
            if "notes" not in c or not c.get("notes"):
                c["notes"] = notes_by_rule_id.get(c.get("rule_id"), "")
        all_results.extend(comparisons)
        flagged = sum(1 for c in comparisons if c.get("discrepancy_flag"))
        log(f"  ✅ {len(comparisons)} rules compared — {flagged} discrepancies found")
        save_progress(all_results)  # save after EVERY successful page
    elif not quota_exhausted:
        log(f"  ⚠️ No comparisons obtained for {url}, skipping")

    if quota_exhausted:
        break

    time.sleep(1)

# ── Step 6: Final save + summary ──────────────────────────────────────────────
save_progress(all_results)

total = len(all_results)
flagged_total = sum(1 for r in all_results if r.get("discrepancy_flag"))
all_urls = set(rules_by_url.keys())
done_urls = set(r.get("page_url") for r in all_results)
remaining = all_urls - done_urls

log(f"\n{'✅ Comparison complete!' if not remaining else '⏸️  Comparison paused (quota limit) — resume by running again later.'}")
log(f"   Total rules checked : {total}")
log(f"   Discrepancies found : {flagged_total}")
log(f"   Passed              : {total - flagged_total}")
log(f"   Pages done          : {len(done_urls)} / {len(all_urls)}")
if remaining:
    log(f"   Pages remaining     : {sorted(remaining)}")
log(f"   Saved to            : {OUTPUT_PATH}")