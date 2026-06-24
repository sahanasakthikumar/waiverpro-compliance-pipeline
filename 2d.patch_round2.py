import json
import os
from datetime import datetime

BASE      = r"D:\STUDIES\Internship\Vikas Anna\Assignment\Testing"
JSON_PATH = os.path.join(BASE, "2_extraction", "json_data", "guidelines_parsed.json")
LOG_PATH  = os.path.join(BASE, "logs", "patch_url_mapping.log")

def log(msg):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {msg}"
    print(line)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")

log("Loading guidelines_parsed.json for second round of fixes...")
with open(JSON_PATH, "r", encoding="utf-8") as f:
    data = json.load(f)

rules = data.get("rules", [])
fixed_count = 0
removed_count = 0
new_rules = []

for rule in rules:
    rid = rule.get("rule_id")

    # Fix RULE-027: the header search box placeholder was extracted as an
    # empty string, but the guideline (Section 4) explicitly names it:
    # "The header Search — a search box for the current page."
    if rid == "RULE-027":
        old_text = rule["expected_text_content"]
        rule["expected_text_content"] = "Search"
        rule["notes"] = "Header search box, explicitly named 'Search' in Section 4 body text"
        log(f"  Fixed {rid}: expected_text_content '{old_text}' -> 'Search'")
        fixed_count += 1

    # Fix RULE-086: this rule incorrectly expects the SIDEBAR nav item to say
    # "Support Tickets", but Section 4 (which describes the sidebar) lists it
    # simply as "Tickets". "Support Tickets" is the PAGE TITLE used in Section
    # 11's heading, a different UI element already covered by RULE-088. This
    # rule compares the wrong guideline text against the wrong UI element, so
    # remove it as a duplicate/invalid check rather than a real requirement.
    if rid == "RULE-086":
        log(f"  Removed {rid}: 'Support Tickets' is the Section 11 page title (already checked by RULE-088), not the Section 4 sidebar nav label which is simply 'Tickets'")
        removed_count += 1
        continue  # skip adding this rule to new_rules

    new_rules.append(rule)

log(f"Total rules fixed: {fixed_count}")
log(f"Total rules removed: {removed_count}")

# Re-number rule_ids cleanly after removal
for i, rule in enumerate(new_rules):
    rule["rule_id"] = f"RULE-{str(i+1).zfill(3)}"

data["rules"] = new_rules
data["total_rules"] = len(new_rules)
data["patched_at"] = datetime.now().isoformat()
data["patch_notes"] = data.get("patch_notes", "") + " | Fixed search placeholder text (RULE-027) and removed duplicate/invalid Tickets nav label check (RULE-086, which conflated Section 11's page title with Section 4's sidebar label)."

with open(JSON_PATH, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)

log(f"✅ Patched file saved: {JSON_PATH}")
log(f"   Final rule count: {len(new_rules)}")