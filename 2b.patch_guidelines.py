import json
import os
from datetime import datetime

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE        = r"D:\STUDIES\Internship\Vikas Anna\Assignment\Testing"
JSON_PATH   = os.path.join(BASE, "2_extraction", "json_data", "guidelines_parsed.json")
LOG_PATH    = os.path.join(BASE, "logs", "patch_guidelines.log")

def log(msg):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {msg}"
    print(line)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")

log("Loading guidelines_parsed.json for patching...")
with open(JSON_PATH, "r", encoding="utf-8") as f:
    data = json.load(f)

rules = data.get("rules", [])
before = len(rules)

# ── Patch: Drop redundant footer/nav links to Privacy Policy / Terms of
# Service when mis-assigned to the /privacy or /terms pages themselves.
# These describe the LANDING PAGE footer (already covered under "/"),
# not a self-referential link on the privacy/terms pages.
def is_redundant_footer_link(rule):
    url = rule.get("page_url")
    ctype = rule.get("component_type", "")
    text = (rule.get("expected_text_content") or "").lower()
    if url in ("/privacy", "/terms") and ctype in ("footer", "nav_item", "link"):
        if "privacy policy" in text or "terms of service" in text:
            return True
    return False

removed = [r for r in rules if is_redundant_footer_link(r)]
rules = [r for r in rules if not is_redundant_footer_link(r)]

for r in removed:
    log(f"  Removed: {r.get('rule_id')} | {r.get('page_url')} | {r.get('component_type')} | '{r.get('expected_text_content')}'")

log(f"Removed {len(removed)} redundant rule(s). {before} -> {len(rules)} rules.")

# Re-number rule_ids cleanly after removal
for i, rule in enumerate(rules):
    rule["rule_id"] = f"RULE-{str(i+1).zfill(3)}"

data["rules"] = rules
data["total_rules"] = len(rules)
data["patched_at"] = datetime.now().isoformat()
data["patch_notes"] = "Removed redundant Privacy Policy/Terms of Service footer-link rules mis-assigned to /privacy and /terms pages themselves (these describe the landing page footer, already covered under '/')."

with open(JSON_PATH, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)

log(f"✅ Patched file saved: {JSON_PATH}")
log(f"   Final rule count: {len(rules)}")
