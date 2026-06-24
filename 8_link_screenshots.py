"""
7_link_screenshots.py

Links existing screenshots to flagged discrepancies in discrepancy_report.json.

IMPORTANT — how script 3 names screenshots:
  Script 3 iterates over a hardcoded PAGES list where each page has a "name"
  field (e.g. "landing", "my_applications", "tickets_new_ticket_panel").
  Screenshots are saved as: <name>.png  (e.g. landing.png, my_applications.png)
  The pseudo-page for the New Ticket panel is saved as: tickets_new_ticket_panel.png

  We maintain an explicit URL→filename mapping below that mirrors script 3's
  PAGES list exactly. This is safer than guessing from URL slugs because script
  3's names don't follow a mechanical URL-to-slug rule (e.g. "/" → "landing",
  not "_" or "root").
"""
import json
import os
import shutil
from datetime import datetime

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE              = r"D:\STUDIES\Internship\Vikas Anna\Assignment\Testing"
REPORT_PATH       = os.path.join(BASE, "4_reports", "discrepancy_report.json")
SCREENSHOTS_DIR   = os.path.join(BASE, "2_extraction", "screenshots")
FLAGGED_DIR       = os.path.join(BASE, "4_reports", "screenshots_flagged")
LOG_PATH          = os.path.join(BASE, "logs", "link_screenshots.log")

# ── URL → screenshot filename mapping (mirrors script 3's PAGES list exactly) ─
URL_TO_SCREENSHOT = {
    "/":                                    "landing.png",
    "/login":                               "login.png",
    "/dashboard/my-applications":           "my_applications.png",
    "/dashboard/facilities":                "facilities.png",
    "/dashboard/action-items":              "action_items.png",
    "/dashboard/user-management":           "user_management.png",
    "/dashboard/announcements":             "announcements.png",
    "/dashboard/settings":                  "settings.png",
    "/dashboard/faqs":                      "faqs.png",
    "/dashboard/tickets":                   "tickets.png",
    "/dashboard/contact":                   "contact.png",
    "/privacy":                             "privacy.png",
    "/terms":                               "terms.png",
    # Pseudo-page captured via clicking "+ New Ticket" button
    "/dashboard/tickets#new-ticket-panel":  "tickets_new_ticket_panel.png",
}

# ── Logger ─────────────────────────────────────────────────────────────────────
def log(msg):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {msg}"
    print(line)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")

log("=" * 60)
log("Starting screenshot linking")
log("=" * 60)

# ── Load report ────────────────────────────────────────────────────────────────
log(f"Loading: {REPORT_PATH}")
with open(REPORT_PATH, "r", encoding="utf-8") as f:
    report = json.load(f)

results = report.get("results", [])
flagged = [r for r in results if r.get("discrepancy_flag")]
log(f"Total results: {len(results)} | Flagged: {len(flagged)}")

# ── Ensure output folder exists ───────────────────────────────────────────────
os.makedirs(FLAGGED_DIR, exist_ok=True)

# ── Link screenshots for each flagged result ──────────────────────────────────
linked   = 0
missing  = 0

for result in results:
    if not result.get("discrepancy_flag"):
        continue  # only process flagged discrepancies

    rule_id  = result.get("rule_id", "UNKNOWN")
    page_url = result.get("page_url", "")

    # Look up the expected screenshot filename for this URL
    screenshot_file = URL_TO_SCREENSHOT.get(page_url)

    if not screenshot_file:
        # URL not in our mapping at all (unexpected/new route)
        result["screenshot_path"] = None
        result["screenshot_missing_reason"] = (
            f"No screenshot filename mapping found for page_url '{page_url}'. "
            "Add it to URL_TO_SCREENSHOT in 7_link_screenshots.py."
        )
        log(f"  {rule_id}: ⚠️ No URL mapping for '{page_url}'")
        missing += 1
        continue

    src_path = os.path.join(SCREENSHOTS_DIR, screenshot_file)

    if not os.path.isfile(src_path):
        # Mapping exists but file wasn't captured (page failed all retries in script 3)
        result["screenshot_path"] = None
        result["screenshot_missing_reason"] = (
            f"No screenshot captured for this page during extraction "
            f"(expected file: 2_extraction/screenshots/{screenshot_file})."
        )
        log(f"  {rule_id}: ❌ Screenshot file not found: {screenshot_file}")
        missing += 1
        continue

    # Build a clear destination filename: RULE-004_landing.png
    base_name = os.path.splitext(screenshot_file)[0]   # "landing"
    dest_name = f"{rule_id}_{base_name}.png"
    dest_path = os.path.join(FLAGGED_DIR, dest_name)

    shutil.copy2(src_path, dest_path)

    # Store relative path (consistent with how report paths are expressed elsewhere)
    rel_path = os.path.join("4_reports", "screenshots_flagged", dest_name)
    result["screenshot_path"] = rel_path
    # Clear any stale missing-reason from a prior run
    result.pop("screenshot_missing_reason", None)

    log(f"  {rule_id}: ✅ Linked → {dest_name}")
    linked += 1

# ── Save updated report ───────────────────────────────────────────────────────
with open(REPORT_PATH, "w", encoding="utf-8") as f:
    json.dump(report, f, indent=2, ensure_ascii=False)

log(f"\n✅ Done.")
log(f"   Flagged rules with screenshot linked : {linked}")
log(f"   Flagged rules missing screenshot     : {missing}")
log(f"   Updated report saved to              : {REPORT_PATH}")
log(f"   Screenshots copied to                : {FLAGGED_DIR}")
log("")
log("Pipeline reminder: run this script (step 4c) BEFORE 5_view_report.py")
log("so the CSV/HTML pick up the real screenshot_path values.")