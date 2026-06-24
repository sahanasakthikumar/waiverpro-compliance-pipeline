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

log("Loading guidelines_parsed.json for URL mapping fixes...")
with open(JSON_PATH, "r", encoding="utf-8") as f:
    data = json.load(f)

rules = data.get("rules", [])
fixed_count = 0

PANEL_URL = "/dashboard/tickets#new-ticket-panel"

fixes = {
    "RULE-012": "/dashboard/my-applications",
    "RULE-089": PANEL_URL,
    "RULE-093": PANEL_URL,
    "RULE-094": PANEL_URL,
    "RULE-095": PANEL_URL,
    "RULE-096": "/dashboard/contact",
}

for rule in rules:
    rid = rule.get("rule_id")
    if rid in fixes:
        old_url = rule["page_url"]
        rule["page_url"] = fixes[rid]
        log(f"  Fixed {rid}: '{old_url}' -> '{fixes[rid]}'")
        fixed_count += 1

log(f"Total rules fixed: {fixed_count}")

data["rules"] = rules
data["patched_at"] = datetime.now().isoformat()
data["patch_notes"] = (
    data.get("patch_notes", "")
    + " | Fixed RULE-012 (login->my-applications),"
    + " RULE-089/093/094/095 (->tickets#new-ticket-panel),"
    + " RULE-096 (tickets->contact) page_url mis-assignments."
)

with open(JSON_PATH, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)

log(f"✅ Patched file saved: {JSON_PATH}")