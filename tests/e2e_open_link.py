#!/usr/bin/env python3
"""End-to-end check: the link made by scripts/relationmap_link.py opens in the live editor.

    pip install playwright && playwright install chromium webkit
    python3 tests/e2e_open_link.py                 # every chart in examples/ and tests/charts/, in Chromium and WebKit
    python3 tests/e2e_open_link.py --browser webkit examples/crew-colors-multiple-lines.json

For each chart it opens the link at https://relationmap.io/edit/ and asserts: the number of characters and relationships
drawn matches the file, circle colors and sizes match, relationships between the same two people are drawn as separate
curves, nothing throws, and the link's utm parameters reach the analytics event for the import.
It also opens a chart that is too big for a link through the editor's Open button (file route).

Safe by design: it never signs in, never saves, never opens a /map/ page. Requests to analytics services (event posts,
Clarity, Google, X) are blocked and recorded, so nothing is sent to them.
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import urllib.parse

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "relationmap_link.py"
EDITOR_URL = "https://relationmap.io/edit/"
BLOCKED_HOSTS = ("clarity.ms", "googletagmanager.com", "google-analytics.com", "doubleclick.net", "ads-twitter.com", "twitter.com", "analytics.twitter.com", "t.co")


def make_link(chart_path):
    result = subprocess.run([sys.executable, str(SCRIPT), str(chart_path)], capture_output=True, text=True, check=True)
    return result.stdout.strip()


def install_blocking(page, recorded_events, blocked_urls):
    def handle(route):
        request = route.request
        url = request.url
        if request.method == "POST" and url.endswith("/api/event"):
            recorded_events.append(json.loads(request.post_data or "{}"))
            route.fulfill(status=202, body="ok")
        elif any(host in urllib.parse.urlparse(url).hostname for host in BLOCKED_HOSTS):
            blocked_urls.append(url)
            route.abort()
        else:
            route.continue_()
    page.route("**/*", handle)
    # The analytics script ignores browsers that announce themselves as automated; our event posts are intercepted anyway
    page.add_init_script("Object.defineProperty(navigator, 'webdriver', { get: () => false });")


def count_drawn(page):
    return page.evaluate("""() => ({
      nodes: document.querySelectorAll('g.node-group').length,
      edges: document.querySelectorAll('g.edge-group').length,
      fills: [...document.querySelectorAll('g.node-group')].map(group => {
        const circle = group.querySelector('circle.node-circle');
        return { name: group.querySelector('text.node-name')?.textContent, fill: circle?.getAttribute('fill') || getComputedStyle(circle).fill,
                 stroke: circle?.getAttribute('stroke'), radius: Number(circle?.getAttribute('r')) };
      }),
      curves: [...document.querySelectorAll('g.edge-group')].map(group => ({
        label: group.querySelector('text.edge-label')?.textContent, path: group.querySelector('path.edge-path')?.getAttribute('d') })),
    })""")


def run_chart(browser_type, chart_path, failures):
    chart = json.loads(pathlib.Path(chart_path).read_text(encoding="utf-8"))
    link = make_link(chart_path)
    assert "utm_medium=agent" in link and link.count("#data=") == 1
    recorded_events, blocked_urls, errors = [], [], []
    browser = browser_type.launch()
    page = browser.new_page()
    install_blocking(page, recorded_events, blocked_urls)
    page.on("pageerror", lambda error: errors.append(f"pageerror: {error}"))
    page.on("console", lambda message: errors.append(f"console: {message.text}")
            if message.type == "error" and "Failed to load resource" not in message.text else None)
    page.goto(link)
    expected_nodes, expected_edges = len(chart["nodes"]), len(chart.get("edges", []))
    try:
        page.wait_for_function("(expected) => document.querySelectorAll('g.node-group').length === expected", arg=expected_nodes, timeout=20000)
    except Exception:
        pass
    page.wait_for_timeout(1500)
    drawn = count_drawn(page)
    alert_text = page.evaluate("(document.querySelector('.modal-overlay, .modal, [role=dialog]')?.innerText || '').slice(0, 200)")
    name = f"{pathlib.Path(chart_path).name} [{browser_type.name}]"

    def check(condition, message):
        print(f"  {'ok  ' if condition else 'FAIL'} {message}")
        if not condition:
            failures.append(f"{name}: {message}")

    print(name)
    check(drawn["nodes"] == expected_nodes, f"characters drawn {drawn['nodes']} == {expected_nodes}")
    check(drawn["edges"] == expected_edges, f"relationships drawn {drawn['edges']} == {expected_edges}")
    check(not errors, f"no console or page errors {errors[:3] if errors else ''}")
    check("could not be opened" not in alert_text.lower() and "damaged" not in alert_text.lower(), f"no error dialog {alert_text!r}")
    check("#data=" not in page.url, "address bar cleared of #data=")

    named = {node["name"]: node for node in chart["nodes"]}
    for shape in drawn["fills"]:
        node = named.get(shape["name"])
        if node and node.get("color"):
            colors = [str(value).lower() for value in (shape["fill"], shape["stroke"])]
            check(node["color"].lower() in colors or _rgb(node["color"]) in colors, f"{shape['name']} color {node['color']} drawn as {colors}")
        if node and node.get("radius"):
            check(shape["radius"] == node["radius"], f"{shape['name']} radius {shape['radius']} == {node['radius']}")

    paths = [curve["path"] for curve in drawn["curves"]]
    check(len(set(paths)) == len(paths), f"every relationship is its own curve ({len(set(paths))} distinct of {len(paths)})")
    check(all(curve["label"] for curve in drawn["curves"] if chart["edges"]), "every relationship has its label drawn")

    page.wait_for_timeout(1500)
    imports = [event for event in recorded_events if event.get("n") == "Chart Imported"]
    check(len(imports) == 1, f"one 'Chart Imported' event recorded ({len(recorded_events)} events in all)")
    if imports:
        properties = imports[0].get("p")
        properties = json.loads(properties) if isinstance(properties, str) else (properties or {})
        check(properties.get("from") == "link", f"Chart Imported props {properties}")
        query = urllib.parse.parse_qs(urllib.parse.urlparse(imports[0].get("u", "")).query)
        check(query.get("utm_medium") == ["agent"] and query.get("utm_campaign") == ["relationmap-skill"] and query.get("utm_source"),
              f"event url carries the utm parameters: {imports[0].get('u')}")
        check("data=" not in imports[0].get("u", ""), "event url does not contain the chart data")
    pageviews = [event for event in recorded_events if event.get("n") == "pageview"]
    check(any("utm_medium=agent" in event.get("u", "") for event in pageviews), f"pageview url carries utm_medium=agent ({len(pageviews)} pageviews)")
    check(not any("data=" in event.get("u", "") for event in recorded_events), "no event url contains #data=")
    print(f"  blocked analytics requests: {len(blocked_urls)}; recorded events: {[event.get('n') for event in recorded_events]}")
    browser.close()


def _rgb(hex_color):
    value = hex_color.lstrip("#")
    return "rgb({}, {}, {})".format(*(int(value[index:index + 2], 16) for index in (0, 2, 4)))


def run_file_route(browser_type, failures):
    """A cast over 40 people: the script hands over a file; the editor's Open button must take it."""
    nodes = [{"id": f"p{index}", "name": f"Person {index}"} for index in range(60)]
    edges = [{"id": f"e{index}", "source": f"p{index}", "target": f"p{(index + 1) % 60}", "label": "friend"} for index in range(60)]
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder) / "big.json"
        path.write_text(json.dumps({"meta": {"version": "1.2"}, "nodes": nodes, "edges": edges}), encoding="utf-8")
        result = subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True, check=True)
        print(f"big.json [{browser_type.name}]")
        ok = os.path.realpath(result.stdout.strip()) == os.path.realpath(path) and result.stderr.count("FILE") == 1
        print(f"  {'ok  ' if ok else 'FAIL'} script hands over the file path, not a link")
        if not ok:
            failures.append("big.json: script did not hand over a file")
        recorded_events, blocked_urls, errors = [], [], []
        browser = browser_type.launch()
        page = browser.new_page()
        install_blocking(page, recorded_events, blocked_urls)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(EDITOR_URL)
        page.wait_for_selector("#json-file-input", state="attached")
        page.set_input_files("#json-file-input", str(path))
        page.wait_for_timeout(3000)
        drawn = count_drawn(page)
        for label, condition in ((f"characters drawn {drawn['nodes']} == 60", drawn["nodes"] == 60),
                                 (f"relationships drawn {drawn['edges']} == 60", drawn["edges"] == 60),
                                 ("no page errors", not errors)):
            print(f"  {'ok  ' if condition else 'FAIL'} {label}")
            if not condition:
                failures.append(f"big.json [{browser_type.name}]: {label}")
        browser.close()


def main(arguments):
    browser_names = ["chromium", "webkit"]
    if "--browser" in arguments:
        position = arguments.index("--browser")
        browser_names = [arguments[position + 1]]
        del arguments[position:position + 2]
    charts = arguments or sorted(str(path) for folder in ("examples", "tests/charts") for path in (ROOT / folder).glob("*.json"))
    failures = []
    with sync_playwright() as playwright:
        for browser_name in browser_names:
            browser_type = getattr(playwright, browser_name)
            for chart_path in charts:
                run_chart(browser_type, chart_path, failures)
            if not arguments:
                run_file_route(browser_type, failures)
    print("\nFAILURES:" if failures else "\nAll checks passed.")
    for failure in failures:
        print(" -", failure)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
