import json
import os
import csv
from datetime import datetime

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE         = r"D:\STUDIES\Internship\Vikas Anna\Assignment\Testing"
REPORT_PATH  = os.path.join(BASE, "4_reports", "discrepancy_report.json")
CSV_PATH     = os.path.join(BASE, "4_reports", "discrepancy_report_TABLE.csv")
HTML_PATH    = os.path.join(BASE, "4_reports", "discrepancy_report_TABLE.html")

# ── Load report ────────────────────────────────────────────────────────────────
with open(REPORT_PATH, "r", encoding="utf-8") as f:
    report = json.load(f)

results = report.get("results", [])

# ── Save as CSV (easy to open in Excel) ───────────────────────────────────────
fieldnames = [
    "rule_id", "page_url", "component_type", "guideline_reference",
    "expected_text_content", "actual_text_content",
    "discrepancy_flag", "discrepancy_reason", "screenshot_path"
]

with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for r in results:
        writer.writerow(r)

print(f"✅ CSV saved: {CSV_PATH}")

# ── Save as a readable HTML table (color-coded) ───────────────────────────────
rows_html = ""
for r in results:
    flag = r.get("discrepancy_flag")
    row_color = "#ffe5e5" if flag else "#e8f9e8"
    status = "❌ MISMATCH" if flag else "✅ MATCH"
    rows_html += f"""
    <tr style="background-color:{row_color}">
        <td>{r.get('rule_id','')}</td>
        <td>{r.get('page_url','')}</td>
        <td>{r.get('component_type','')}</td>
        <td>{r.get('guideline_reference','')}</td>
        <td>{r.get('expected_text_content','')}</td>
        <td>{r.get('actual_text_content') or '<i>missing</i>'}</td>
        <td><b>{status}</b></td>
        <td>{r.get('discrepancy_reason','')}</td>
    </tr>"""

html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>WaiverPro Discrepancy Report</title>
<style>
  body {{ font-family: Arial, sans-serif; margin: 20px; }}
  h1 {{ color: #1a5c38; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 13px; }}
  th, td {{ border: 1px solid #ccc; padding: 8px; text-align: left; vertical-align: top; }}
  th {{ background-color: #1a5c38; color: white; position: sticky; top: 0; }}
  .summary {{ margin-bottom: 20px; font-size: 16px; }}
  .summary b {{ color: #1a5c38; }}
</style>
</head>
<body>
<h1>WaiverPro Compliance Discrepancy Report</h1>
<div class="summary">
  Generated: {report.get('report_generated_at','')}<br>
  Total rules checked: <b>{report.get('total_rules_checked',0)}</b><br>
  Discrepancies found: <b style="color:red">{report.get('total_discrepancies',0)}</b><br>
  Passed: <b style="color:green">{report.get('pass_count',0)}</b><br>
  <i>{report.get('disclaimer','')}</i>
</div>
<table>
<tr>
  <th>Rule ID</th>
  <th>Page URL</th>
  <th>Component</th>
  <th>Guideline Ref</th>
  <th>Expected Text</th>
  <th>Actual Text</th>
  <th>Status</th>
  <th>Reason</th>
</tr>
{rows_html}
</table>
</body>
</html>"""

with open(HTML_PATH, "w", encoding="utf-8") as f:
    f.write(html)

print(f"✅ HTML table saved: {HTML_PATH}")
print(f"\nOpen the HTML file in your browser to see a color-coded table:")
print(f"  Green rows = matches")
print(f"  Red rows   = flagged discrepancies")