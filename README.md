# WaiverPro — Web Application Guideline Compliance Agent

An automated pipeline that checks whether the live **WaiverPro** healthcare waiver management web app matches its official **User Guidelines PDF**. It parses the PDF into structured rules, scrapes the live site, runs an AI comparison, applies a deterministic correction layer, and outputs a human-readable discrepancy report.

> **Base URL (live app):** `https://white-cliff-0bca3ed00.1.azurestaticapps.net`
> **Guidelines source:** `WaiverPro-User-Guidelines.pdf` (27 pages)
> **AI model:** LLaMA 3.3 70B Versatile via Groq API
> **Browser automation:** Playwright (Python, Chromium)

---

## 1. Setup Instructions

### Prerequisites
- Python 3.x
- A Groq API key (free tier works, but has daily token limits — see [Known Limitations](#6-known-limitations))

### Install dependencies
```bash
pip install pymupdf playwright groq
playwright install chromium
```

### Configure folders and credentials
1. Set the `BASE` path at the top of every script to your working directory:
   ```python
   BASE = r"D:\STUDIES\Internship\Assignment\Testing"
   ```
2. Place your Groq API key in a plaintext file (e.g. `Groq_api3.txt`) inside the project root. *(See [Known Limitations](#6-known-limitations) — this is a known weak point, not a recommended pattern.)*
3. Place the guidelines PDF inside `1_guidelines/` (created automatically by Script 1).
4. Live site login credentials (already provided for this app):
   - Email: `admin@gmail.com`
   - Password: `password`

---

## 2. How to Run Each Stage

Run the scripts **in order**. Each stage reads the previous stage's output file, so any stage can be re-run independently without re-running the whole pipeline.

| Step | Script | What it does | Output |
|---|---|---|---|
| 1 | `1_setup_folders.py` | Creates the full folder tree | Folder structure |
| 2 | `2_parse_guidelines.py` | PDF → structured rules via Groq AI | `guidelines_parsed.json` |
| 2b | `2b_patch_guidelines.py` | Removes mis-assigned footer/policy link rules | Updated `guidelines_parsed.json` |
| 2c | `2c_patch_url_mapping.py` | Fixes specific wrong `page_url` assignments | Updated `guidelines_parsed.json` |
| 2d | `2d_patch_round2.py` | Fixes blank search placeholder; removes a duplicate rule | Updated `guidelines_parsed.json` |
| 2e | `2e_patch_round3.py` | Re-points modal-panel rules to a pseudo-URL; logs manually verified non-issues | Updated `guidelines_parsed.json` |
| 3 | `3_extract_live_ui.py` | Logs into the live site, scrapes every page via Playwright | `live_ui_extracted.json` + screenshots |
| 4 | `4_compare_agent.py` | Sends guideline rules + live elements to the AI per page | `discrepancy_report.json` |
| 4b | `4b_post_process.py` | Deterministic rule-based correction layer on top of the AI verdicts | Updated `discrepancy_report.json` |
| 5 | `5_view_report.py` | Converts the JSON into CSV + color-coded HTML | `discrepancy_report_TABLE.csv` / `.html` |

```bash
python 1_setup_folders.py
python 2_parse_guidelines.py
python 2b_patch_guidelines.py
python 2c_patch_url_mapping.py
python 2d_patch_round2.py
python 2e_patch_round3.py
python 3_extract_live_ui.py
python 4_compare_agent.py
python 4b_post_process.py
python 5_view_report.py
```

**Resumability:** Scripts 2, 3, and 4 save progress after every unit of work (chunk / page / comparison). If a run is interrupted — by a Groq quota limit or a browser crash — simply re-run the same script; it will skip already-completed work and continue from where it left off.

---

## 3. Architecture & Pipeline Overview

```
PDF Guidelines ──(2_parse + 2b/2c/2d/2e patches)──► guidelines_parsed.json
                                                            │
Live Website ──(3_extract_live_ui via Playwright)──► live_ui_extracted.json
                                                            │
                          both feed into ──► 4_compare_agent.py (Groq AI)
                                                            │
                                                 discrepancy_report.json
                                                            │
                                            4b_post_process.py (rule-based fixes)
                                                            │
                                             5_view_report.py → CSV + HTML
```

The system has **two layers of checking**:
1. **AI layer** (`4_compare_agent.py`) — the LLM reads the guideline rules and the live UI elements for each page and gives a verdict.
2. **Deterministic layer** (`4b_post_process.py`) — runs after the AI to catch its recurring mistake patterns.

### 3.1 Stage 1 — Folder Setup
Creates `1_guidelines/`, `2_extraction/screenshots/`, `2_extraction/json_data/`, `3_agent/`, `4_reports/screenshots_flagged/`, and `logs/` using `os.makedirs(exist_ok=True)`, so it's safe to re-run.

### 3.2 Stage 2 — Guideline Parsing
- **PyMuPDF (fitz)** reads the PDF page by page.
- A **hardcoded page-number → section map** (built from the PDF's own table of contents) tags every page with exactly one section — no AI guessing involved.
- A **hardcoded section → URL map** (`SECTION_URL_MAP`) assigns each section to a live page URL. Sections with no live counterpart (Cover, TOC, Appendix, etc.) map to `NO_URL` and are dropped.
- Page text is chunked to ≤3,500 characters per AI call (chunks never cross section boundaries) and sent to **Groq's LLaMA 3.3 70B** with a strict "extract every UI rule as JSON" prompt.
- Reliability features: retry with backoff on 503/429 errors (up to 4 attempts), markdown-fence stripping, and a salvage function that recovers complete rule objects from a truncated JSON response instead of discarding the whole chunk.
- Rules are deduplicated on `(page_url, component_type, expected_text_content)` and numbered `RULE-001, RULE-002, …`.

### 3.3 Stage 2b–2e — Guideline Patches
Four narrow, logged correction passes over `guidelines_parsed.json`:
- **2b:** Removes rules that wrongly expected "Privacy Policy" / "Terms of Service" links to appear on the `/privacy` and `/terms` pages themselves (those links belong on the homepage footer).
- **2c:** Fixes specific wrong `page_url` assignments (e.g. a rule pointed at `/login` that actually belongs to `/dashboard/my-applications`).
- **2d:** Fixes a blank search-placeholder rule (manually set to `"Search"` per the guideline text) and removes a duplicate rule that compared the wrong two pieces of guideline text against each other.
- **2e:** Re-points three rules describing the "Create New Support Ticket" modal to a pseudo-URL (`/dashboard/tickets#new-ticket-panel`), since the panel only appears after a click and has no real URL. Also documents three manually verified non-issues (a button styled as a link; an either/or status badge; a search placeholder already matching) — these are logged as decisions, not coded as patches.

### 3.4 Stage 3 — Live UI Extraction
- **Playwright** drives a Chromium browser: logs in once, then visits every page referenced by the guideline rules (13 pages total — 2 public, 11 authenticated).
- **Three-phase wait strategy** before extracting each page:
  1. `domcontentloaded` — HTML shell parsed
  2. `networkidle` (12s timeout) — no pending API calls
  3. Skeleton-clearance (5s timeout) — waits for loading placeholders (`animate-pulse` / `skeleton` classes) to disappear
  - A further 1,500ms settling buffer is added after all three phases.
- Element extraction runs via `page.evaluate()` — JavaScript executed directly inside the browser DOM — querying 18 different selectors (headings, buttons, links, inputs, labels, table cells, tabs, etc.), with smart div-filtering (only leaf-node divs with no element children) to avoid scooping up giant wrapper blocks.
- **Special cases:** clicks the avatar icon to reveal the hidden "Logout" button; clicks "+ New Ticket" to open and extract the modal panel as its own pseudo-page.
- **Resilience:** up to 3 retries per page; browser relaunch + re-login if the browser crashes; progress saved after every single page.

### 3.5 Stage 4 — AI Comparison Agent
- Loads both JSON files, groups rules by page URL, and sends each page's rules + live elements together to the AI.
- The system prompt includes **5 built-in matching exceptions** so the AI doesn't over-flag: count badges with a trailing number still count as a match; a heading split across two HTML elements still counts as a match; component type (button vs. link) doesn't matter if text matches; "Option A or B or C" lists don't require all options to appear; empty/unspecified expected text isn't auto-flagged.
- **Resume logic:** if a previous `discrepancy_report.json` exists, already-completed pages are skipped — critical for surviving free-tier daily token limits across multiple runs.
- Output per rule: `rule_id`, `guideline_reference`, `page_url`, `component_type`, `expected_text_content`, `actual_text_content` (or `null`), `discrepancy_flag`, `discrepancy_reason`.

### 3.6 Stage 4b — Deterministic Post-Processing
This is a rule-based safety net that runs **after** the AI to catch its own recurring mistakes — without using any AI tokens. Three earlier iterations (`_1`, `_2`, `_3`) were refined into the final version.

**Why this layer exists:** after human review, the AI was found to repeatedly make the same three types of mistakes: flagging things that aren't actually wrong (false positives), leaving `actual_text_content` empty (`null`), and hallucinating text that doesn't exist on the live page. Deterministic, rule-based fixes were written for each pattern.

| Rule | What it does | Honest assessment |
|---|---|---|
| **A** — Component-type mismatch | If text matches exactly but the AI flagged it only because a `<button>` was used instead of `<a>` (or similar tag difference) → clear the flag. | Legitimate — HTML tag differences aren't content discrepancies. |
| **B** — Empty expected value | If `expected_text_content` is blank → auto-clear the flag. | Legitimate — can't fail a check against nothing. |
| **C** — AI missed an existing element | Re-scans the raw scraped JSON directly; if a match the AI missed actually exists → clear the flag. | Legitimate — ground truth wins over the AI's miss. |
| **D** — Option-set logic | Groups rules sharing an "Option 1 / Option 2" pattern; if **any** sibling in the group is confirmed present, clears the flag for **all** other siblings in that group. | Forceful — one match clears the whole group, even if another item in the group is wrong for an unrelated reason. |
| **E** — Fill in null `actual_text` | If the AI left `actual_text_content` null, finds the best-scoring real candidate from live data and fills it in. Clears the flag if it then matches; otherwise keeps it flagged with the filled-in text for human review. | Half-legitimate — the "best guess" pick can be wrong. The scoring logic itself was tuned three times across versions because it kept misfiring. |
| **F** — Fix hallucinated `actual_text` | If the AI's `actual_text_content` doesn't exist anywhere on the live page, re-derives the real text using the same scoring system. | Legitimate purpose (catching hallucination), but the fix is still "guess the closest text by score" — not guaranteed correct. |
| **G** — Additive text | If expected text is a substring inside a longer actual text → clear the flag, treated as "additive info." | Forceful — can mask real bugs. E.g. expected `"Login"` found inside `"Login Error: Invalid Credentials"` would incorrectly pass this rule. |
| **H** *(v2 only — removed)* | If expected text had separators (`—`, `&`, `and`) and every individual word existed somewhere on the page → clear the flag. | Most forceful of all. Added in v2, then **fully deleted in v3 and the final version** — judged too aggressive and rolled back. |

**Scoring system (used by Rules E & F):**

| Condition | Score |
|---|---|
| Text matches exactly | +3 |
| Text partially overlaps | +2 |
| Component type matches | +1 |
| Both are clickable types | +1 |
| Text already claimed by another rule | −5 |

Highest score wins. Two version-specific refinements were added during development:
- A **word-overlap penalty** (`score -= 3` if zero shared words) to stop Rule E from picking a completely unrelated element of the same HTML type.
- An **href-based login boost** (`score += 4`) so login-intent words matched against a link whose `href` contains `/login` or `/signin` are correctly credited, even if the visible text differs (e.g. "Getting Started" linking to `/login`).

**Idempotency:** On first run, the script snapshots the AI's original verdict (`original_ai_flag`, `original_ai_reason`, `original_ai_actual_text`) before applying any rule. On every re-run, it restores from that snapshot first, so re-running the post-processor never compounds corrections on top of corrections — it always reasons from the AI's untouched original output, no matter how many times it's run.

> **One caveat on idempotency:** the reset only restores `actual_text` if the AI originally flagged the rule. If the AI originally passed a rule, the reset trusts that verdict blindly on every re-run — there's no re-verification of original passes.

**Transparency mechanism:** every overridden result keeps the original AI verdict in `original_ai_flag` / `original_ai_reason`, so a human reviewer can always see what the AI said versus what the post-processor corrected. The final report logs `post_process_overrides` — a running count of every rule the post-processor changed.

**RULE-084, specifically:** This rule was deleted because it was a repeatedly recurring false positive and a duplicate of RULE-085 — it was checking for a heading combining "FAQs, Tickets & Contact" wording, when the actual distinct element being checked for already shows up correctly as "FAQs" elsewhere on the page.

**Net effect, stated plainly:** Rules A, B, C, D, G, and the non-match branches of E and F all exist to *lower* the discrepancy count by reclassifying AI-flagged items as passes. Only Rule E's non-match branch and Rule F's correction-without-a-match actually leave or confirm a flagged bug. Structurally, this post-processing layer is tilted toward suppressing flags rather than surfacing them — worth stating plainly if this report is presented as automated QA to a reviewer, rather than treating "112/116 passing" as equivalent to a clean manual audit.

### 3.7 Stage 5 — Report Generation
- **CSV:** `discrepancy_report_TABLE.csv` — flat spreadsheet, opens directly in Excel/Sheets.
- **HTML:** `discrepancy_report_TABLE.html` — color-coded table (green = match ✅, red = mismatch ❌), sticky header, summary banner with total/discrepancy/pass counts, and a disclaimer stating this is an automated check, not a manual QA replacement.

---

## 4. Canonical Data Structure

Every extracted/compared record supports the following schema, with missing fields (e.g. icons with no text) handled gracefully as `null`:

```json
{
  "rule_id": "RULE-004",
  "page_url": "/",
  "component_type": "button",
  "component_selector": "...",
  "actual_text_content": "Getting Started",
  "expected_text_content": "Sign In",
  "guideline_reference": "Section 2: Accessing WaiverPro",
  "discrepancy_flag": true,
  "discrepancy_reason": "Expected button text differs from live site",
  "screenshot_path": null,
  "retrieved_at": "2026-06-23T..."
}
```

---

## 5. Architectural Decisions & Tool Justification

| Decision | Why |
|---|---|
| **Hardcoded page→section and section→URL maps, not AI-inferred** | Section headers repeat across pages (e.g. the brand name appears on every page), making AI-based boundary detection unreliable. Page numbers and the PDF's own table of contents are exact and verifiable — this removes a whole class of error from the pipeline's most critical step. |
| **`page_url` assigned by code, never by the AI** | The AI extraction prompt deliberately excludes `page_url`. This prevents the AI from guessing or hallucinating a URL it was never shown. |
| **Playwright over simpler HTTP scraping (e.g. requests + BeautifulSoup)** | WaiverPro is a React/SPA app — content loads asynchronously after the initial HTML shell. A real browser engine is required to see the fully rendered DOM, including elements behind a login wall. |
| **Three-phase wait (`domcontentloaded` → `networkidle` → skeleton-clearance) over a fixed sleep** | A fixed delay either wastes time or risks scraping a half-loaded page. Timeout values were sized from actual measured data (slowest page took ~9s to go network-idle) rather than guessed. |
| **Groq + LLaMA 3.3 70B over a larger frontier model** | Free-tier access and speed were prioritized for an assignment under deadline and quota constraints. Trade-off: a 70B model is more prone to inconsistent rule application under long prompts — this is the direct reason the deterministic post-processing layer exists. |
| **Deterministic post-processing as a separate script from the AI comparison** | Keeps the AI's judgment and the deterministic logic explicitly separated: the post-processor can be re-run for free (no tokens consumed), updated independently as new failure patterns are found, and the original AI verdict is always preserved for audit. |
| **Pseudo-URL for the "New Ticket" modal panel** | The panel has no real URL. Rather than excluding it from compliance checking, it's treated as a first-class page (`/dashboard/tickets#new-ticket-panel`) in both extraction and comparison — a pattern that generalizes to any modal or drawer. |
| **Resume/incremental saving in every long-running script** | Groq's free tier has a daily token quota. Saving progress after each chunk/page/comparison means a quota cutoff loses at most one unit of work, and the run resumes the next day without redoing completed work. |

---

## 6. Known Limitations

- **Post-processing is structurally tilted toward reducing the discrepancy count**, not surfacing bugs. Of its rules, only Rule E (non-match branch) and Rule F (correction without a match) ever confirm or leave a flag; the rest exist to clear flags. This is an important caveat if the discrepancy report is shared as automated QA — "112/116 passing" reflects this rule set's leniency, not a verified absence of bugs.
- **Rules D and G are forceful by design.** Rule D clears an entire option-set group on a single match, regardless of whether other members are wrong for unrelated reasons. Rule G's "additive text" logic uses an arbitrary `+3 character` threshold with no real justification, and can mask a genuine mismatch (e.g. `"Login"` matching inside `"Login Error: Invalid Credentials"`).
- **Rules E and F rely on fuzzy score-based guessing**, not verified ground truth. They pick whichever live element scores highest under the scoring table — there's no guarantee the picked element is actually the correct counterpart, even though it's presented in the report as a settled value.
- **Rule H existed in v2 and was fully removed** by v3/final after being judged too aggressive (it cleared flags whenever every individual word of a multi-part expected string appeared anywhere on the page, regardless of structure).
- **Idempotency only protects flagged results.** If the AI originally passed a rule, every re-run trusts that pass without re-verification.
- **AI model variance:** LLaMA 3.3 70B can miss elements or apply matching rules inconsistently, especially under long multi-rule prompts — the entire reason the post-processing layer was necessary.
- **Visual-only elements aren't checked.** Extraction captures text content, not layout, styling, color, font size, or images — a correctly labeled button in the wrong color would not be flagged.
- **Dynamic data can cause transient false positives.** Rules checking specific data values (e.g. record counts) rather than UI structure may flag spuriously as live data changes over time.
- **Hardcoded page-to-section mapping is brittle.** If the guidelines PDF is restructured or repaginated, the mapping must be manually updated.
- **Flagged-screenshot capture is not wired up.** The `screenshot_path` field and the `4_reports/screenshots_flagged/` folder exist, but no screenshot files are currently generated or saved for flagged discrepancies.
- **Groq API key is read from a plaintext file on disk.** Acceptable for this assignment's scope, not acceptable for production use.
- **Free-tier Groq daily token limits** can require a multi-day run to fully process a large guideline document, mitigated only partially by the resume logic.

---

## 7. What I Would Improve Next

- **Rebalance the post-processor toward catching bugs, not just clearing flags** — add rules whose purpose is to *raise* confidence in a flag (e.g. cross-checking a flagged rule against multiple independent signals) rather than having almost every rule act as a flag-suppressor.
- **Replace Rule G's arbitrary length threshold** with a more principled check — e.g. requiring the *additive* portion to be clearly supplementary (a trailing clause) rather than just "longer by more than 3 characters."
- **Add screenshot capture for every flagged discrepancy**, wiring up the existing but unused `screenshot_path` field and `screenshots_flagged/` folder, so visual evidence accompanies every reported mismatch as the assignment specifies.
- **Replace the hardcoded PAGE_TO_SECTION dictionary** with a parser that reads the PDF's embedded bookmark/outline structure, so the pipeline survives guideline document updates without manual remapping.
- **Add a confidence score per rule** from the AI comparison step, so the post-processor can apply stricter thresholds to low-confidence flags instead of treating every AI verdict as equally reliable input to the correction rules.
- **Move the Groq API key out of a plaintext file** into an environment variable or secrets manager.
- **Add visual regression / screenshot diffing** to catch styling, color, and layout issues that text-only extraction cannot detect.
- **Run the comparison through a second model in parallel** and only confirm a discrepancy if both models agree — trading more API calls for fewer false positives, instead of relying solely on a single 70B model's pass plus a deterministic rule layer.
- **Parallelize the Playwright scraping** across multiple browser contexts to reduce total run time on larger sites.
- **Package the pipeline as a CI/CD job** (e.g. GitHub Actions) triggered on every deployment, so compliance checking happens automatically rather than as a manual, on-demand run.

---

## 8. Disclaimer

This is an **automated compliance check**, not a replacement for manual QA. The AI comparison and deterministic post-processing layers are designed to surface likely discrepancies and reduce noise, but — as detailed in Section 6 — the post-processing rule set is intentionally biased toward reducing flagged counts, and several of its rules (D, E, F, G) involve approximation or scoring-based guesses rather than verified ground truth. Any discrepancy report produced by this pipeline should be read with that bias in mind, and remaining flagged items should still receive human review before being treated as confirmed bugs.
