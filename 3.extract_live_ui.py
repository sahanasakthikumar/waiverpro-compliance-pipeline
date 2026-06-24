import json
import os
import time
from datetime import datetime
from playwright.sync_api import sync_playwright

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE            = r"D:\STUDIES\Internship\Vikas Anna\Assignment\Testing"
OUTPUT_JSON     = os.path.join(BASE, "2_extraction", "json_data", "live_ui_extracted.json")
SCREENSHOTS_DIR = os.path.join(BASE, "2_extraction", "screenshots")
LOG_PATH        = os.path.join(BASE, "logs", "extraction.log")

# ── Site Config ────────────────────────────────────────────────────────────────
BASE_URL = "https://white-cliff-0bca3ed00.1.azurestaticapps.net"
EMAIL    = "admin@gmail.com"
PASSWORD = "password"

# ── Pages to visit BEFORE login (public pages) ────────────────────────────────
PRE_LOGIN_PAGES = [
    {"name": "landing",         "url": "/",                              "auth": False},
    {"name": "login",           "url": "/login",                         "auth": False},
]

# ── Pages to visit AFTER login (authenticated dashboard pages) ───────────────
POST_LOGIN_PAGES = [
    {"name": "my_applications", "url": "/dashboard/my-applications",     "auth": True},
    {"name": "facilities",      "url": "/dashboard/facilities",          "auth": True},
    {"name": "action_items",    "url": "/dashboard/action-items",        "auth": True},
    {"name": "user_management", "url": "/dashboard/user-management",     "auth": True},
    {"name": "announcements",   "url": "/dashboard/announcements",       "auth": True},
    {"name": "settings",        "url": "/dashboard/settings",            "auth": True},
    {"name": "faqs",            "url": "/dashboard/faqs",                "auth": True},
    {"name": "tickets",         "url": "/dashboard/tickets",             "auth": True},
    {"name": "contact",         "url": "/dashboard/contact",             "auth": True},
    {"name": "privacy",         "url": "/privacy",                       "auth": False},
    {"name": "terms",           "url": "/terms",                         "auth": False},
]

PAGES = PRE_LOGIN_PAGES + POST_LOGIN_PAGES

# ── Logger ─────────────────────────────────────────────────────────────────────
def log(msg):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {msg}"
    print(line)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")

# ── Extract all UI elements from a page ───────────────────────────────────────
def extract_elements(page, page_url):
    elements = []

    raw = page.evaluate("""() => {
        const results = [];
        const selectors = [
            'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
            'button',
            'a',
            'input',
            'label',
            'th',
            'td',
            'nav a',
            'span',
            'p',
            'div',
            '[role="tab"]',
            '[role="button"]',
            '[placeholder]',
        ];

        const seen = new Set();

        selectors.forEach(sel => {
            document.querySelectorAll(sel).forEach(el => {
                const tag = el.tagName.toLowerCase();

                // For divs: only capture if it has its OWN direct text (not just
                // text inherited from nested children) AND has no element children
                // with their own substantial text - avoids noisy wrapper divs while
                // still catching leaf-node divs used as labels (e.g. brand/section text).
                // EXCEPTION: <br> tags don't count as "element children" since they
                // carry no text of their own - common in multi-line address/hours
                // values (e.g. "123 Main St<br>Suite 400<br>City, ST 00000").
                if (tag === 'div') {
                    const nonBrChildren = Array.from(el.children).filter(c => c.tagName.toLowerCase() !== 'br');
                    const hasElementChildren = nonBrChildren.length > 0;
                    const directText = (el.innerText || el.textContent || '').trim();
                    if (hasElementChildren || !directText) return;
                }

                const text = (el.innerText || el.textContent || el.placeholder || el.value || '').trim();
                const placeholder = el.placeholder || '';
                const type = el.type || '';
                const href = el.href || '';
                const role = el.getAttribute('role') || '';
                const ariaLabel = el.getAttribute('aria-label') || '';
                const className = el.className || '';
                const id = el.id || '';

                if (!text && !placeholder) return;
                if (text.length > 300) return;

                const key = tag + '|' + text + '|' + placeholder;
                if (seen.has(key)) return;
                seen.add(key);

                results.push({
                    tag: tag,
                    text: text,
                    placeholder: placeholder,
                    type: type,
                    href: href,
                    role: role,
                    aria_label: ariaLabel,
                    class_name: className.substring(0, 100),
                    id: id,
                });
            });
        });

        return results;
    }""")

    for el in raw:
        tag = el.get("tag", "")
        text = el.get("text", "").strip()
        placeholder = el.get("placeholder", "").strip()

        if tag in ["h1", "h2", "h3", "h4", "h5", "h6"]:
            component_type = "heading"
        elif tag == "button" or el.get("role") == "button":
            component_type = "button"
        elif tag == "a":
            component_type = "link"
        elif tag == "input":
            component_type = "input"
        elif tag == "label":
            component_type = "label"
        elif tag == "th":
            component_type = "table_column"
        elif tag == "td":
            component_type = "table_cell"
        elif el.get("role") == "tab":
            component_type = "tab"
        elif tag in ["span", "p", "div"]:
            component_type = "text_block"
        else:
            component_type = "element"

        elements.append({
            "page_url": page_url,
            "tag": tag,
            "component_type": component_type,
            "actual_text_content": text,
            "placeholder": placeholder,
            "href": el.get("href", ""),
            "role": el.get("role", ""),
            "aria_label": el.get("aria_label", ""),
            "class_name": el.get("class_name", ""),
            "id": el.get("id", ""),
            "retrieved_at": datetime.now().isoformat(),
        })

    return elements

# ── Save progress incrementally (so partial data is never lost) ───────────────
def save_progress(all_pages_data):
    output = {
        "site": BASE_URL,
        "extracted_at": datetime.now().isoformat(),
        "total_pages": len(all_pages_data),
        "pages": all_pages_data
    }
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

# ── Launch a fresh browser+context+page (used for restart on crash) ──────────
def launch_browser(p):
    browser = p.chromium.launch(
        headless=False,
        args=[
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-gpu",
            "--disable-extensions",
            "--disable-background-networking",
        ],
    )
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    context.set_default_timeout(30000)
    page = context.new_page()
    return browser, context, page

def login(page, log):
    log("Logging in...")
    page.goto(BASE_URL + "/login", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(2000)
    page.fill('input[type="email"], input[placeholder*="example"], input[name="email"]', EMAIL)
    page.fill('input[type="password"]', PASSWORD)
    page.click('button[type="submit"], button:has-text("Login")')
    page.wait_for_url("**/dashboard/**", timeout=15000)
    log("Login successful ✅")

# ── Main ───────────────────────────────────────────────────────────────────────
def main():
    log("=" * 60)
    log("Starting WaiverPro UI Extraction")
    log("=" * 60)

    all_pages_data = []
    done_names = set()
    is_logged_in = False

    with sync_playwright() as p:
        browser, context, page = launch_browser(p)

        for pg in PAGES:
            url = BASE_URL + pg["url"]
            name = pg["name"]
            if name in done_names:
                continue

            # Log in right before visiting the FIRST page that requires auth
            if pg.get("auth") and not is_logged_in:
                try:
                    login(page, log)
                    is_logged_in = True
                except Exception as e:
                    log(f"Login error: {e} ❌")
                    browser.close()
                    return

            log(f"\nVisiting: {name} ({url})")

            retries = 3
            success = False
            for attempt in range(retries):
                try:
                    # If browser/page died, relaunch and re-login if needed
                    if browser.is_connected() is False or page.is_closed():
                        log("  Browser/page closed unexpectedly. Relaunching... ⚠️")
                        try:
                            browser.close()
                        except Exception:
                            pass
                        browser, context, page = launch_browser(p)
                        if is_logged_in:
                            login(page, log)

                    page.goto(url, wait_until="domcontentloaded", timeout=30000)

                    # ── Timing measurement: track how long each phase actually
                    # takes, so wait times can be right-sized later instead of
                    # guessed. Logged per page for analysis.
                    t_goto_done = time.time()

                    # Wait for network to go idle (no pending requests) - means
                    # data fetching has actually finished, not just shell loaded.
                    # Timeout right-sized from measured data: slowest page (My
                    # Applications, 347 records + 2 charts) took 8.95s, so 12s
                    # gives a safe ~30% buffer without wasting time elsewhere.
                    try:
                        page.wait_for_load_state("networkidle", timeout=12000)
                    except Exception:
                        log("  Network didn't fully idle in time, continuing ⚠️")
                    t_networkidle_done = time.time()
                    networkidle_secs = round(t_networkidle_done - t_goto_done, 2)

                    # Wait for loading skeletons (animate-pulse placeholder blocks)
                    # to disappear. Measured max was 0.07s, so 5s is generous.
                    skeleton_wait_secs = 0
                    try:
                        page.wait_for_selector(
                            '[class*="animate-pulse"], [class*="skeleton"]',
                            state="detached",
                            timeout=5000
                        )
                        t_skeleton_done = time.time()
                        skeleton_wait_secs = round(t_skeleton_done - t_networkidle_done, 2)
                        log(f"  Skeletons cleared ✅ (networkidle: {networkidle_secs}s, skeleton-clear: {skeleton_wait_secs}s)")
                    except Exception:
                        skeleton_count = page.locator(
                            '[class*="animate-pulse"], [class*="skeleton"]'
                        ).count()
                        if skeleton_count > 0:
                            log(f"  {skeleton_count} skeleton(s) still visible after 5s wait, retrying longer... ⏳ (networkidle: {networkidle_secs}s)")
                            page.wait_for_timeout(4000)
                        else:
                            log(f"  No skeletons found (networkidle: {networkidle_secs}s)")

                    page.wait_for_timeout(1500)  # small buffer after skeletons/network settle

                    # Special case: on the main dashboard page, click the account
                    # avatar to reveal the Logout button (hidden in a dropdown menu
                    # per the guidelines) so it gets captured in extraction.
                    if name == "my_applications":
                        try:
                            avatar = page.locator('[class*="avatar"], button:has-text("AD")').first
                            if avatar.is_visible(timeout=3000):
                                avatar.click()
                                page.wait_for_timeout(1000)
                        except Exception:
                            pass  # avatar not found/clickable, continue without it

                    screenshot_path = os.path.join(SCREENSHOTS_DIR, f"{name}.png")
                    page.screenshot(path=screenshot_path, full_page=True, timeout=15000)
                    log(f"  Screenshot saved: {name}.png ✅")

                    elements = extract_elements(page, pg["url"])
                    log(f"  Elements extracted: {len(elements)} ✅")

                    # Special case: on the Tickets page, click "+ New Ticket" to
                    # open the "Create New Support Ticket" panel (per guideline
                    # Section 11/Figure 11.3) and capture its contents separately,
                    # since this panel has no dedicated URL and only appears on click.
                    panel_elements = []
                    panel_screenshot_path = None
                    if name == "tickets":
                        try:
                            new_ticket_btn = page.locator('button:has-text("New Ticket")').first
                            if new_ticket_btn.is_visible(timeout=3000):
                                new_ticket_btn.click()
                                page.wait_for_timeout(1500)
                                panel_screenshot_path = os.path.join(SCREENSHOTS_DIR, "tickets_new_ticket_panel.png")
                                page.screenshot(path=panel_screenshot_path, full_page=True, timeout=15000)
                                log(f"  New Ticket panel screenshot saved: tickets_new_ticket_panel.png ✅")
                                panel_elements = extract_elements(page, "/dashboard/tickets#new-ticket-panel")
                                log(f"  New Ticket panel elements extracted: {len(panel_elements)} ✅")
                                # Close the panel (Cancel button or Escape) before moving on
                                try:
                                    cancel_btn = page.locator('button:has-text("Cancel")').first
                                    if cancel_btn.is_visible(timeout=2000):
                                        cancel_btn.click()
                                    else:
                                        page.keyboard.press("Escape")
                                except Exception:
                                    page.keyboard.press("Escape")
                                page.wait_for_timeout(500)
                        except Exception as e:
                            log(f"  Could not open New Ticket panel: {e} ⚠️")

                    all_pages_data.append({
                        "page_name": name,
                        "page_url": pg["url"],
                        "full_url": url,
                        "screenshot_path": screenshot_path,
                        "element_count": len(elements),
                        "extracted_at": datetime.now().isoformat(),
                        "load_timing": {
                            "networkidle_seconds": networkidle_secs,
                            "skeleton_clear_seconds": skeleton_wait_secs,
                        },
                        "elements": elements
                    })

                    # Save the New Ticket panel as its own pseudo-page entry, so
                    # it can be matched against guideline rules for that panel.
                    if panel_elements:
                        all_pages_data.append({
                            "page_name": "tickets_new_ticket_panel",
                            "page_url": "/dashboard/tickets#new-ticket-panel",
                            "full_url": url + "#new-ticket-panel",
                            "screenshot_path": panel_screenshot_path,
                            "element_count": len(panel_elements),
                            "extracted_at": datetime.now().isoformat(),
                            "load_timing": {"networkidle_seconds": 0, "skeleton_clear_seconds": 0},
                            "elements": panel_elements
                        })
                    done_names.add(name)
                    save_progress(all_pages_data)  # save after every page
                    success = True
                    break

                except Exception as e:
                    log(f"  Attempt {attempt+1} failed: {e} ⚠️")
                    # Try to relaunch browser before next attempt
                    try:
                        if page.is_closed():
                            browser.close()
                            browser, context, page = launch_browser(p)
                            if is_logged_in:
                                login(page, log)
                    except Exception as e2:
                        log(f"  Relaunch failed: {e2} ⚠️")
                    time.sleep(3)

            if not success:
                log(f"  Skipping {name} after {retries} attempts ❌")

        try:
            browser.close()
        except Exception:
            pass
        log("\nBrowser closed ✅")

    save_progress(all_pages_data)

    total_elements = sum(p["element_count"] for p in all_pages_data)
    log(f"\n✅ Extraction complete!")
    log(f"   Pages visited : {len(all_pages_data)} / {len(PAGES)}")
    log(f"   Total elements: {total_elements}")
    log(f"   Saved to      : {OUTPUT_JSON}")

    # ── Timing summary: helps right-size wait times instead of guessing ──────
    timings = [p["load_timing"] for p in all_pages_data if "load_timing" in p]
    if timings:
        networkidle_vals = [t["networkidle_seconds"] for t in timings]
        skeleton_vals = [t["skeleton_clear_seconds"] for t in timings]
        log(f"\n⏱  Load timing summary (across {len(timings)} pages):")
        log(f"   Network-idle wait  -> max: {max(networkidle_vals)}s | avg: {round(sum(networkidle_vals)/len(networkidle_vals), 2)}s")
        log(f"   Skeleton-clear wait -> max: {max(skeleton_vals)}s | avg: {round(sum(skeleton_vals)/len(skeleton_vals), 2)}s")
        slowest = max(all_pages_data, key=lambda p: p["load_timing"]["networkidle_seconds"] + p["load_timing"]["skeleton_clear_seconds"])
        log(f"   Slowest page: {slowest['page_name']} (networkidle: {slowest['load_timing']['networkidle_seconds']}s, skeleton: {slowest['load_timing']['skeleton_clear_seconds']}s)")
        log(f"   💡 Suggested timeout: set wait limits ~20-30% above the max above to be safe.")

    missing = [pg["name"] for pg in PAGES if pg["name"] not in done_names]
    if missing:
        log(f"   ⚠️ Missing pages (failed all retries): {missing}")

if __name__ == "__main__":
    main()