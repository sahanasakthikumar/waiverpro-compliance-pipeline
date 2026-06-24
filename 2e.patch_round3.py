import json
import os
from datetime import datetime

BASE      = r"D:\STUDIES\Internship\Vikas Anna\Assignment\Testing"
JSON_PATH = os.path.join(BASE, "2_extraction", "json_data", "guidelines_parsed.json")
LOG_PATH  = os.path.join(BASE, "logs", "patch_round3.log")

def log(msg):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {msg}"
    print(line)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")

log("Loading guidelines_parsed.json for round 3 fixes...")
with open(JSON_PATH, "r", encoding="utf-8") as f:
    data = json.load(f)

rules = data.get("rules", [])
fixed_count = 0

for rule in rules:
    rid = rule.get("rule_id")

    # Fix RULE-090/091/092: these describe the "Create New Support Ticket"
    # panel, which only appears after clicking "+ New Ticket" on the Tickets
    # page. It has no dedicated URL. Manually verified by the user (screenshot
    # of the live panel) that ALL THREE fields match the guideline exactly:
    # heading "Create New Support Ticket", field "Title", button "Create
    # Ticket". Re-point these rules to the new pseudo-URL that script 3 now
    # captures by clicking the button, so the automated comparison will also
    # confirm the match going forward.
    if rid in ("RULE-090", "RULE-091", "RULE-092"):
        old_url = rule["page_url"]
        rule["page_url"] = "/dashboard/tickets#new-ticket-panel"
        rule["notes"] = (rule.get("notes", "") +
            " | Manually verified by user against live site screenshot on "
            "2026-06-21: heading, Title field, and Create Ticket button all "
            "present and correct. Previously flagged only because the "
            "automated scraper did not click '+ New Ticket' to open this panel.")
        log(f"  Fixed {rid}: page_url '{old_url}' -> '/dashboard/tickets#new-ticket-panel' (manually verified match)")
        fixed_count += 1

log(f"Total rules fixed: {fixed_count}")

data["rules"] = rules
data["patched_at"] = datetime.now().isoformat()
data["patch_notes"] = data.get("patch_notes", "") + (
    " | Round 3: Re-pointed RULE-090/091/092 to the new "
    "'/dashboard/tickets#new-ticket-panel' pseudo-page, now captured by "
    "script 3 via an explicit click on '+ New Ticket'. Manually verified "
    "against a live screenshot that all three match the guideline exactly."
)

with open(JSON_PATH, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)

log(f"✅ Patched file saved: {JSON_PATH}")
log("")
log("=" * 70)
log("MANUALLY VERIFIED NON-ISSUES (documented for the final report/README):")
log("=" * 70)
log("RULE-011 (Forgot your password? - link vs button):")
log("  Verified by user: PDF screenshot and live site screenshot are pixel-")
log("  identical in text, position, and styling. The guideline's word 'link'")
log("  refers to clickable behavior, not a literal HTML <a> tag requirement.")
log("  The live <button> is styled identically to a link. NOT A BUG.")
log("")
log("RULE-077, RULE-078 (Active/Upcoming status badges missing):")
log("  Verified by user: guideline text reads 'a status badge — Active,")
log("  Upcoming, or Expired' (an OR list of possible values, not a")
log("  requirement that all three appear simultaneously). All current live")
log("  announcements happen to be Expired. NOT A BUG - correct behavior.")
log("")
log("RULE-083 (Announcements search placeholder):")
log("  Verified by user: side-by-side comparison of guideline and live site")
log("  shows identical search box presentation. NOT A BUG.")
log("=" * 70)