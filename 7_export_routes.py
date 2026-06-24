import json
import os
from datetime import datetime

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE             = r"D:\STUDIES\Internship\Vikas Anna\Assignment\Testing"
GUIDELINES_PATH  = os.path.join(BASE, "2_extraction", "json_data", "guidelines_parsed.json")
LIVE_UI_PATH     = os.path.join(BASE, "2_extraction", "json_data", "live_ui_extracted.json")
OUT_JSON         = os.path.join(BASE, "2_extraction", "json_data", "routes_discovered.json")
OUT_MD           = os.path.join(BASE, "2_extraction", "json_data", "routes_discovered.md")
LOG_PATH         = os.path.join(BASE, "logs", "export_routes.log")

# ── Public routes (no login needed) — hardcoded per script 3's PAGES list ────
PUBLIC_ROUTES = {"/", "/login", "/privacy", "/terms"}

# ── Logger ─────────────────────────────────────────────────────────────────────
def log(msg):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {msg}"
    print(line)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")

log("=" * 60)
log("Starting route export")
log("=" * 60)

# ── Step 1: Collect URLs from guidelines_parsed.json ─────────────────────────
log(f"Loading: {GUIDELINES_PATH}")
with open(GUIDELINES_PATH, "r", encoding="utf-8") as f:
    guidelines_data = json.load(f)

guideline_urls = set()
for rule in guidelines_data.get("rules", []):
    url = rule.get("page_url", "")
    if url and url != "NO_URL":
        guideline_urls.add(url)

log(f"  URLs from guidelines: {len(guideline_urls)}")

# ── Step 2: Collect URLs from live_ui_extracted.json ─────────────────────────
log(f"Loading: {LIVE_UI_PATH}")
with open(LIVE_UI_PATH, "r", encoding="utf-8") as f:
    live_data = json.load(f)

live_urls = set()
for page in live_data.get("pages", []):
    url = page.get("page_url", "")
    if url:
        live_urls.add(url)

log(f"  URLs from live UI:    {len(live_urls)}")

# ── Step 3: Union and deduplicate ─────────────────────────────────────────────
all_urls = sorted(guideline_urls | live_urls)
log(f"  Total unique routes:  {len(all_urls)}")

# ── Step 4: Build route records ───────────────────────────────────────────────
routes = []
pseudo_count = 0
for url in all_urls:
    is_pseudo = "#" in url           # fragment URLs = pseudo-pages (no dedicated route)
    is_auth   = url not in PUBLIC_ROUTES
    route_type = "pseudo" if is_pseudo else "real"
    if is_pseudo:
        pseudo_count += 1

    routes.append({
        "page_url":       url,
        "auth_required":  is_auth,
        "type":           route_type,
        "in_guidelines":  url in guideline_urls,
        "in_live_ui":     url in live_urls,
    })

log(f"  Real pages:           {len(routes) - pseudo_count}")
log(f"  Pseudo-URLs (#hash):  {pseudo_count}")

# ── Step 5: Save JSON ─────────────────────────────────────────────────────────
json_output = {
    "exported_at":    datetime.now().isoformat(),
    "total_routes":   len(routes),
    "real_pages":     len(routes) - pseudo_count,
    "pseudo_urls":    pseudo_count,
    "routes":         routes,
}
with open(OUT_JSON, "w", encoding="utf-8") as f:
    json.dump(json_output, f, indent=2, ensure_ascii=False)
log(f"✅ JSON saved: {OUT_JSON}")

# ── Step 6: Save Markdown table ───────────────────────────────────────────────
lines = [
    "# WaiverPro — Discovered Routes",
    "",
    f"_Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}_",
    "",
    f"**Total routes:** {len(routes)} &nbsp;|&nbsp; "
    f"**Real pages:** {len(routes) - pseudo_count} &nbsp;|&nbsp; "
    f"**Pseudo-URLs:** {pseudo_count}",
    "",
    "| Route | Auth Required | Type | In Guidelines | In Live UI |",
    "|-------|--------------|------|---------------|------------|",
]
for r in routes:
    lines.append(
        f"| `{r['page_url']}` "
        f"| {'Yes' if r['auth_required'] else 'No'} "
        f"| {r['type']} "
        f"| {'✅' if r['in_guidelines'] else '—'} "
        f"| {'✅' if r['in_live_ui'] else '—'} |"
    )

with open(OUT_MD, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
log(f"✅ Markdown saved: {OUT_MD}")

log(f"\nDone. {len(routes)} routes exported ({pseudo_count} pseudo-URLs).")