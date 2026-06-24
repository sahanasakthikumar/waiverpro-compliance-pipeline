"""
WaiverPro Compliance Query Agent
=================================
Run: python 6_query_agent.py
Opens a local browser UI at http://localhost:5000
Ask plain-English questions about the WaiverPro compliance report.
"""

import json
import os
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from groq import Groq

# ── CONFIG ────────────────────────────────────────────────────────────────────
BASE = r"D:\STUDIES\Internship\Vikas Anna\Assignment\Testing"
REPORT_PATH = os.path.join(BASE, "4_reports", "discrepancy_report.json")
GROQ_KEY_PATH = os.path.join(BASE, "Groq_api3.txt")
PORT = 5000
MODEL = "llama-3.3-70b-versatile"

DISCLAIMER = (
    "⚠️ Automated compliance check only — not a replacement for manual QA. "
    "Post-processing rules in this pipeline are biased toward reducing flagged counts. "
    "'Passing' does not mean verified bug-free."
)

# ── LOAD DATA ─────────────────────────────────────────────────────────────────
def load_report():
    with open(REPORT_PATH, encoding="utf-8") as f:
        data = json.load(f)
    # JSON is a dict with a "results" list inside
    return data.get("results", data) if isinstance(data, dict) else data

def load_api_key():
    with open(GROQ_KEY_PATH, encoding="utf-8") as f:
        return f.read().strip()

# ── RETRIEVAL ─────────────────────────────────────────────────────────────────
PAGE_ALIASES = {
    "landing": "/",
    "home": "/",
    "homepage": "/",
    "login": "/login",
    "sign in": "/login",
    "dashboard": "/dashboard",
    "my applications": "/dashboard/my-applications",
    "applications": "/dashboard/my-applications",
    "tickets": "/dashboard/tickets",
    "support": "/dashboard/tickets",
    "new ticket": "/dashboard/tickets#new-ticket-panel",
    "modal": "/dashboard/tickets#new-ticket-panel",
    "profile": "/dashboard/profile",
    "faq": "/dashboard/faq",
    "faqs": "/dashboard/faq",
    "contact": "/dashboard/contact",
    "privacy": "/privacy",
    "terms": "/terms",
    "waiver": "/dashboard/waivers",
    "waivers": "/dashboard/waivers",
}

def retrieve_rules(question: str, all_rules: list) -> list:
    q = question.lower()

    # Detect if question is specifically about issues/discrepancies
    only_issues = any(w in q for w in ["discrepan", "mismatch", "fail", "wrong", "issue", "bug", "error", "incorrect", "list all"])

    # Match ALL page URL aliases found in the question
    matched_urls = set()
    for alias, url in PAGE_ALIASES.items():
        if alias in q:
            matched_urls.add(url)

    # Filter by URL if matched
    if matched_urls:
        rules = [r for r in all_rules if r.get("page_url") in matched_urls]
        if not rules:  # fallback if alias matched but no rules (edge case)
            rules = all_rules
    else:
        rules = all_rules

    # If question is about issues, prefer flagged — but if none flagged,
    # return all rules for that page so agent can say "none found"
    if only_issues:
        flagged = [r for r in rules if r.get("discrepancy_flag")]
        rules = flagged if flagged else rules

    return rules[:80]

# ── AI CALL ───────────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are WaiverPro Compliance Agent — an AI that answers questions about whether the live WaiverPro web app matches its official User Guidelines PDF.

Rules you MUST follow:
1. Answer ONLY using the rule data provided. Never invent or assume information not in the data.
2. For every claim, cite the guideline_reference field (e.g. "Section 3: Dashboard Overview").
3. When explaining a discrepancy, always include:
   - The rule_id
   - expected_text_content vs actual_text_content
   - The discrepancy_reason from the data
4. Use clear, structured output: bullet points or numbered lists where appropriate.
5. If the data doesn't cover what was asked, say "The loaded data does not contain information about that."
6. Be concise and factual. No filler text.
"""

def ask_agent(question: str, rules: list, client: Groq) -> str:
    rules_text = json.dumps(rules, indent=2)
    user_msg = f"""Question: {question}

Compliance rule data (use ONLY this):
{rules_text}"""

    response = client.chat.completions.create(
        model=MODEL,
        max_tokens=1500,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
    )
    return response.choices[0].message.content.strip()

# ── STATS ─────────────────────────────────────────────────────────────────────
def compute_stats(rules: list) -> dict:
    total = len(rules)
    flagged = sum(1 for r in rules if r.get("discrepancy_flag"))
    passing = total - flagged
    pages = len(set(r.get("page_url", "") for r in rules))
    return {"total": total, "flagged": flagged, "passing": passing, "pages": pages}

# ── HTML UI ───────────────────────────────────────────────────────────────────
HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>WaiverPro Compliance Agent</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap');

  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

  :root {
    --bg: #0f1117;
    --surface: #1a1d27;
    --surface2: #232637;
    --border: #2e3148;
    --accent: #6c63ff;
    --accent-dim: rgba(108,99,255,0.15);
    --pass: #22c55e;
    --fail: #ef4444;
    --text: #e2e4f0;
    --muted: #8b8fa8;
    --mono: 'JetBrains Mono', monospace;
    --sans: 'Inter', sans-serif;
  }

  body {
    font-family: var(--sans);
    background: var(--bg);
    color: var(--text);
    min-height: 100vh;
    display: grid;
    grid-template-rows: auto 1fr;
  }

  header {
    padding: 20px 32px;
    border-bottom: 1px solid var(--border);
    display: flex;
    align-items: center;
    gap: 12px;
    background: var(--surface);
  }

  header .logo {
    width: 36px; height: 36px;
    background: var(--accent);
    border-radius: 8px;
    display: flex; align-items: center; justify-content: center;
    font-size: 18px;
  }

  header h1 { font-size: 16px; font-weight: 600; letter-spacing: -0.01em; }
  header p  { font-size: 12px; color: var(--muted); margin-top: 1px; }

  .stats-bar {
    display: flex; gap: 0;
    border-bottom: 1px solid var(--border);
    background: var(--surface);
  }

  .stat {
    padding: 10px 24px;
    border-right: 1px solid var(--border);
    font-size: 12px;
    color: var(--muted);
  }
  .stat strong { display: block; font-size: 20px; font-weight: 600; color: var(--text); line-height: 1.2; }
  .stat.pass strong { color: var(--pass); }
  .stat.fail strong { color: var(--fail); }

  main {
    display: grid;
    grid-template-columns: 1fr 1fr;
    height: calc(100vh - 120px);
  }

  .panel {
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }

  .panel-header {
    padding: 14px 20px;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--muted);
    border-bottom: 1px solid var(--border);
    background: var(--surface);
  }

  .left-panel { border-right: 1px solid var(--border); }

  /* Question area */
  .question-area {
    flex: 1;
    display: flex;
    flex-direction: column;
    padding: 20px;
    gap: 12px;
    overflow-y: auto;
  }

  .suggestions {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .suggestions p {
    font-size: 11px;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 0.06em;
    margin-bottom: 4px;
  }

  .suggestion-btn {
    background: var(--surface2);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px 14px;
    color: var(--text);
    font-size: 13px;
    cursor: pointer;
    text-align: left;
    transition: border-color 0.15s, background 0.15s;
  }
  .suggestion-btn:hover {
    border-color: var(--accent);
    background: var(--accent-dim);
  }

  .input-area {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 16px 20px;
    border-top: 1px solid var(--border);
    background: var(--surface);
  }

  textarea {
    width: 100%;
    background: var(--surface2);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 12px 14px;
    color: var(--text);
    font-family: var(--sans);
    font-size: 14px;
    resize: none;
    min-height: 70px;
    outline: none;
    transition: border-color 0.15s;
  }
  textarea:focus { border-color: var(--accent); }
  textarea::placeholder { color: var(--muted); }

  .send-btn {
    align-self: flex-end;
    background: var(--accent);
    color: #fff;
    border: none;
    border-radius: 8px;
    padding: 10px 20px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    transition: opacity 0.15s;
  }
  .send-btn:hover { opacity: 0.85; }
  .send-btn:disabled { opacity: 0.4; cursor: not-allowed; }

  /* Response area */
  .response-area {
    flex: 1;
    overflow-y: auto;
    padding: 20px;
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  .empty-state {
    margin: auto;
    text-align: center;
    color: var(--muted);
    font-size: 13px;
    line-height: 1.6;
  }
  .empty-state .icon { font-size: 40px; margin-bottom: 12px; }

  .response-block {
    background: var(--surface2);
    border: 1px solid var(--border);
    border-radius: 10px;
    overflow: hidden;
  }

  .response-question {
    background: var(--accent-dim);
    border-bottom: 1px solid var(--border);
    padding: 10px 16px;
    font-size: 12px;
    color: var(--accent);
    font-weight: 500;
  }

  .response-body {
    padding: 16px;
    font-size: 13px;
    line-height: 1.7;
    white-space: pre-wrap;
    word-break: break-word;
  }

  .disclaimer-tag {
    margin: 0 16px 14px;
    background: rgba(239,68,68,0.08);
    border: 1px solid rgba(239,68,68,0.25);
    border-radius: 6px;
    padding: 8px 12px;
    font-size: 11px;
    color: #f87171;
    line-height: 1.5;
  }

  .loading-dots {
    display: flex; gap: 4px; align-items: center; padding: 16px;
  }
  .loading-dots span {
    width: 6px; height: 6px;
    border-radius: 50%;
    background: var(--accent);
    animation: bounce 1.2s infinite;
  }
  .loading-dots span:nth-child(2) { animation-delay: 0.2s; }
  .loading-dots span:nth-child(3) { animation-delay: 0.4s; }

  @keyframes bounce {
    0%, 80%, 100% { transform: scale(0.7); opacity: 0.5; }
    40% { transform: scale(1); opacity: 1; }
  }

  ::-webkit-scrollbar { width: 6px; }
  ::-webkit-scrollbar-track { background: transparent; }
  ::-webkit-scrollbar-thumb { background: var(--border); border-radius: 3px; }
</style>
</head>
<body>

<header>
  <div class="logo">🛡</div>
  <div>
    <h1>WaiverPro Compliance Agent</h1>
    <p>AI-powered guideline discrepancy checker</p>
  </div>
</header>

<div class="stats-bar" id="statsBar">
  <div class="stat"><strong>—</strong>Total Rules</div>
  <div class="stat pass"><strong>—</strong>Passing</div>
  <div class="stat fail"><strong>—</strong>Flagged</div>
  <div class="stat"><strong>—</strong>Pages Checked</div>
</div>

<main>
  <!-- LEFT: Ask -->
  <div class="panel left-panel">
    <div class="panel-header">Ask the Agent</div>
    <div class="question-area">
      <div class="suggestions">
        <p>Try asking</p>
        <button class="suggestion-btn" onclick="fillQ(this)">Does the live landing page match the official guidelines?</button>
        <button class="suggestion-btn" onclick="fillQ(this)">List all UI discrepancies found on the My Applications dashboard.</button>
        <button class="suggestion-btn" onclick="fillQ(this)">Is the support contact information on the live site correct?</button>
        <button class="suggestion-btn" onclick="fillQ(this)">Which pages have the most discrepancies?</button>
        <button class="suggestion-btn" onclick="fillQ(this)">Show me all flagged rules with their guideline references.</button>
        <button class="suggestion-btn" onclick="fillQ(this)">What discrepancies exist on the login page?</button>
        <button class="suggestion-btn" onclick="fillQ(this)">Are there any issues with the support tickets section?</button>
      </div>
    </div>
    <div class="input-area">
      <textarea id="questionBox" placeholder="Type your compliance question here…" rows="3"></textarea>
      <button class="send-btn" id="sendBtn" onclick="askQuestion()">Ask Agent →</button>
    </div>
  </div>

  <!-- RIGHT: Responses -->
  <div class="panel">
    <div class="panel-header">Agent Responses</div>
    <div class="response-area" id="responseArea">
      <div class="empty-state">
        <div class="icon">🔍</div>
        <p>Ask a question on the left<br>to see the agent's analysis here.</p>
      </div>
    </div>
  </div>
</main>

<script>
  // Load stats on page load
  fetch('/stats').then(r => r.json()).then(s => {
    const bar = document.getElementById('statsBar');
    bar.innerHTML = `
      <div class="stat"><strong>${s.total}</strong>Total Rules</div>
      <div class="stat pass"><strong>${s.passing}</strong>Passing</div>
      <div class="stat fail"><strong>${s.flagged}</strong>Flagged</div>
      <div class="stat"><strong>${s.pages}</strong>Pages Checked</div>
    `;
  });

  function fillQ(btn) {
    document.getElementById('questionBox').value = btn.textContent.trim();
    document.getElementById('questionBox').focus();
  }

  function askQuestion() {
    const q = document.getElementById('questionBox').value.trim();
    if (!q) return;

    const area = document.getElementById('responseArea');
    // Clear empty state on first question
    const empty = area.querySelector('.empty-state');
    if (empty) empty.remove();

    // Insert loading block at top
    const block = document.createElement('div');
    block.className = 'response-block';
    block.innerHTML = `
      <div class="response-question">Q: ${escHtml(q)}</div>
      <div class="loading-dots"><span></span><span></span><span></span></div>
    `;
    area.insertBefore(block, area.firstChild);

    document.getElementById('sendBtn').disabled = true;

    fetch('/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: 'question=' + encodeURIComponent(q)
    })
    .then(r => r.json())
    .then(data => {
      block.innerHTML = `
        <div class="response-question">Q: ${escHtml(q)}</div>
        <div class="response-body">${escHtml(data.answer)}</div>
        <div class="disclaimer-tag">${escHtml(data.disclaimer)}</div>
      `;
      document.getElementById('sendBtn').disabled = false;
    })
    .catch(err => {
      block.innerHTML = `
        <div class="response-question">Q: ${escHtml(q)}</div>
        <div class="response-body" style="color:#f87171;">Error: ${err.message}</div>
      `;
      document.getElementById('sendBtn').disabled = false;
    });
  }

  function escHtml(s) {
    return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  }

  // Enter to submit (Shift+Enter for newline)
  document.getElementById('questionBox').addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); askQuestion(); }
  });
</script>
</body>
</html>
"""

# ── HTTP SERVER ───────────────────────────────────────────────────────────────
class Handler(BaseHTTPRequestHandler):
    rules = []
    client = None
    stats = {}

    def log_message(self, fmt, *args):
        pass  # silence default server logs

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/" or path == "/index.html":
            self._respond(200, "text/html", HTML.encode())
        elif path == "/stats":
            self._respond(200, "application/json", json.dumps(self.stats).encode())
        else:
            self._respond(404, "text/plain", b"Not found")

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/ask":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode()
            params = parse_qs(body)
            question = params.get("question", [""])[0].strip()

            if not question:
                self._respond(400, "application/json", json.dumps({"error": "empty"}).encode())
                return

            relevant = retrieve_rules(question, self.rules)
            try:
                answer = ask_agent(question, relevant, self.client)
            except Exception as e:
                answer = f"Agent error: {e}"

            payload = json.dumps({"answer": answer, "disclaimer": DISCLAIMER}).encode()
            self._respond(200, "application/json", payload)
        else:
            self._respond(404, "text/plain", b"Not found")

    def _respond(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


# ── MAIN ──────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("Loading report...")
    rules = load_report()
    print(f"  → {len(rules)} rules loaded")

    print("Loading Groq API key...")
    api_key = load_api_key()
    client = Groq(api_key=api_key)

    stats = compute_stats(rules)
    print(f"  → {stats['passing']} passing / {stats['flagged']} flagged / {stats['pages']} pages")

    Handler.rules = rules
    Handler.client = client
    Handler.stats = stats

    server = HTTPServer(("localhost", PORT), Handler)
    url = f"http://localhost:{PORT}"
    print(f"\n✅ Agent running at {url}")
    print("   Opening browser... (Ctrl+C to stop)\n")

    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")