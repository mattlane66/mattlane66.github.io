#!/usr/bin/env python3
"""Real-browser smoke checks for the static site at desktop and phone widths."""
from __future__ import annotations
import contextlib
import argparse
import http.server
import json
import re
import socket
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

ROOT = Path(__file__).resolve().parents[1]
DIRECT_NOTES = ROOT / "notes" / "direct-notes.json"
REMOVED_NOTES = ROOT / "notes" / "removed-note-ids.json"
DIRECT_TEST_ID = "ci-direct-sync-test"
PAGES = [
    ("/", "home"),
    ("/about/", "about"),
    ("/codeai/", "codeai"),
    ("/fit-check/", "fit-check"),
    ("/notes/", "notes"),
    ("/nyshex/", "nyshex"),
    ("/planning-tools/", "planning-tools"),
    ("/splice/", "splice"),
    ("/404.html", "404"),
]
ARTICLE_SLUGS = (
    "algorithm-for-doing-great-work",
    "an-experimental-governance-model",
    "design-as-functions",
    "downward-causation",
    "how-to-update-your-cognitive-and",
    "on-writing-after-fluency",
    "reality-is-relations-stabilizing",
    "the-unvarnished-truth",
    "utility-creates-value-meaning-shapes",
    "what-human-practice-is-for",
)
# Preserve the original fixtures and include every newly published article.
ARTICLE_SLUGS = tuple(sorted(set(ARTICLE_SLUGS) | {p.parent.name for p in (ROOT / "articles").glob("*/index.html")}))
PAGES.extend((f"/articles/{slug}/", f"article:{slug}") for slug in ARTICLE_SLUGS)
VIEWPORTS = {
    "desktop": {"width": 1440, "height": 900},
    "phone": {"width": 390, "height": 844},
}

class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

def check_invention_article(page) -> None:
    """Check article teaching controls, including newly added evidence and native details."""
    def visible(selector):
        item = page.locator(selector)
        item.evaluate("""el => {
            for (let p = el.parentElement; p; p = p.parentElement) {
                if (p.tagName === 'DETAILS') p.open = true;
            }
        }""")
        item.wait_for(state="visible", timeout=5000)
        return item

    def includes(selector, expected):
        actual = page.locator(selector).inner_text()
        assert expected in actual, f"{selector}: expected {expected!r}, got {actual!r}"

    for scenario, expected in {
        "independent": "actually declines",
        "coupled": "residual coordination need",
        "specialists": "limited coordination requirement",
        "traditional": "existing coordination mechanisms",
    }.items():
        button = visible(f'.quad-btn[data-scenario="{scenario}"]')
        button.click()
        assert button.get_attribute("aria-pressed") == "true"
        assert page.locator('.quad-btn[aria-pressed="true"]').count() == 1
        includes("#future-result", expected)

    for example, orientation in (("open", "OPEN"), ("focused", "FOCUSED")):
        visible(f'button[data-example="{example}"]').click()
        assert page.locator("#orientation").input_value() == orientation
        includes("#prompt-output", f"Research orientation: {orientation}")
    visible("#domain").fill("Test a changed situation")
    visible("#decision").fill("Choose the next investigation")
    for mode in ("SCOUT", "STANDARD", "FULL"):
        visible("#mode").select_option(mode)
        includes("#prompt-output", f"Mode: {mode}")
    includes("#prompt-output", "Test a changed situation")
    includes("#prompt-output", "Choose the next investigation")
    visible("#copy").click()
    page.wait_for_function(
        """() => /Copied|Text selected/.test(document.getElementById('copy-status').textContent)""",
        timeout=5000,
    )

    for advance, benefit, expected in (
        ("Home", "Home", "Neither criterion"),
        ("End", "Home", "Advanced, lower expected benefit"),
        ("Home", "End", "High benefit, limited advancement"),
        ("End", "End", "Potential lead-user territory"),
    ):
        visible("#advance").press(advance)
        visible("#benefit").press(benefit)
        includes("#position-result", expected)
        assert page.locator("#adv-value").inner_text() == ("0" if advance == "Home" else "10")
        assert page.locator("#ben-value").inner_text() == ("0" if benefit == "Home" else "10")

    for route, expected in {
        "ahead": "Pyramid",
        "need": "Search solution",
        "rare": "audit the tail",
        "rival": "discriminating observation",
        "response": "counterfactual",
        "population": "population study",
        "field": "targeted fieldwork",
    }.items():
        visible("#route-unknown").select_option(route)
        includes("#route-result", expected)

    checks = page.locator("#freeze-check input")
    assert checks.count() == 6
    for i in range(6):
        checks.nth(i).evaluate("""el => {
            for (let p = el.parentElement; p; p = p.parentElement)
                if (p.tagName === 'DETAILS') p.open = true;
        }""")
        checks.nth(i).check()
        includes("#freeze-result", f"{i + 1} of 6")
    includes("#freeze-result", "assess evidence and rationales before freezing")
    checks.first.uncheck()
    includes("#freeze-result", "Evidence remains open")

    for ground, grade in (("none", "L0_ROLEPLAY"), ("person", "L1_PERSON_GROUNDED"),
                           ("population", "L2_POPULATION_GROUNDED")):
        visible("#sim-ground").select_option(ground)
        includes("#sim-grade", grade)
    visible("#sim-change").fill("Test a changed condition")
    includes("#sim-output", "Test a changed condition")
    visible("#sim-copy").click()
    page.wait_for_function(
        """() => /Copied|Text selected/.test(document.getElementById('sim-status').textContent)""",
        timeout=5000,
    )
    for probability, expected in (("low", ["3.840", "7.740", "11.070"]),
                                  ("high", ["8.215", "11.045", "11.390"])):
        visible("#diffusion-prob").select_option(probability)
        assert page.locator("#diffusion-bars output").all_inner_texts() == expected
    for key, temperature in (("Home", 0.25), ("End", 2.0)):
        visible("#ssr-temp").press(key)
        weights = [x ** (1 / temperature) for x in (0, .1, .2, .3, .4)]
        expected = sum((i + 1) * w for i, w in enumerate(weights)) / sum(weights)
        includes("#ssr-summary", f"{expected:.2f} / 5")
    for key, estimate in (("Home", "2.00"), ("End", "3.00")):
        visible("#ppi-weight").press(key)
        includes("#ppi-result", estimate)

    for filter_name in ("need", "rival", "gap", "all"):
        button = visible(f'.filterset button[data-filter="{filter_name}"]')
        button.click()
        assert button.get_attribute("aria-pressed") == "true"
        cards = page.locator("#evidence-items details").evaluate_all(
            "els => els.map(el => ({kind: el.dataset.kind, hidden: el.hidden}))"
        )
        assert cards and all(
            item["hidden"] == (filter_name != "all" and item["kind"] != filter_name)
            for item in cards
        ), f"Incorrect evidence filter: {filter_name}"
    visible('.filterset button[data-filter="need"]').click()
    assert page.locator("#case-intent-dec03").get_attribute("hidden") is not None
    page.evaluate("location.hash = '#case-intent-dec03'")
    page.locator("#case-intent-dec03").wait_for(state="visible", timeout=5000)
    assert page.locator("#case-intent-dec03").get_attribute("open") is not None
    assert page.locator("#case-isolation-dec04").count() == 1

    prev = visible("#inquiry-prev")
    next_button = visible("#inquiry-next")
    steps = page.locator("#inquiry-steps > li")
    assert prev.is_disabled() and steps.count() == 5
    for i in range(5):
        includes("#inquiry-progress", f"Step {i + 1} of 5")
        assert steps.nth(i).is_visible()
        assert steps.evaluate_all("els => els.filter(el => !el.hidden).length") == 1
        if i < 4:
            next_button.click()
    assert next_button.is_disabled()
    for i in range(3, -1, -1):
        prev.click()
        includes("#inquiry-progress", f"Step {i + 1} of 5")
    assert prev.is_disabled()

    for ident, expected in (
        ("cumulative-withdrawal", "Reassess claims that require that report"),
        ("comparison-trial", "Independent masked adjudicators"),
        ("arch-program", "does not replace the standalone controller"),
    ):
        item = page.locator("#" + ident)
        summary = visible("#" + ident + " > summary")
        item.evaluate("el => el.open = false")
        summary.press("Enter")
        assert item.get_attribute("open") is not None, f"{ident} not keyboard-operable"
        includes("#" + ident, expected)
        summary.press("Enter")
        assert item.get_attribute("open") is None
    print("PASS: invention article teaching controls and evidence navigation", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--publication-base", default="")
    args = parser.parse_args()
    from publication_scope import publication_pages, scope_kind
    selected = publication_pages(args.publication_base)
    kind = scope_kind(selected)
    if kind == "full":
        pages = PAGES
    else:
        pages = [("/", "home")]
        if kind == "note":
            pages.append(("/notes/", "notes"))
        for rel in selected:
            if rel.startswith(("articles/", "notes/n/")):
                prefix = "article:" if rel.startswith("articles/") else "note:"
                pages.append(("/" + rel.removesuffix("index.html"), prefix + Path(rel).parent.name))
    print("BROWSER SMOKE SCOPE:", kind, pages, flush=True)
    failures: list[str] = []
    warnings: list[str] = []

    notes_html = (ROOT / "notes" / "index.html").read_text(encoding="utf-8")
    match = re.search(r"let NOTES=(\[.*?\]);(?=\s*(?:const CATEGORY_KEYS=|const CATS=))", notes_html, re.S)
    if not match:
        print("ERROR: notes/index.html: could not locate embedded Notes archive")
        return 1
    removed_ids = {str(x) for x in json.loads(REMOVED_NOTES.read_text(encoding="utf-8"))}
    archive_ids = {str(n["id"]) for n in json.loads(match.group(1)) if str(n["id"]) not in removed_ids}

    original_direct = DIRECT_NOTES.read_text(encoding="utf-8")
    direct_notes = json.loads(original_direct)
    if not isinstance(direct_notes, list):
        print("ERROR: notes/direct-notes.json must contain a JSON array")
        return 1

    # The committed HTML must contain every real note before JavaScript runs.
    expected_static_ids = set(archive_ids)
    for i, note in enumerate(direct_notes):
        if not isinstance(note, dict) or not note.get("title") or not note.get("date"):
            continue
        ident = str(note.get("id") or f"{note['date']}-{note['title']}-{i}").lower()
        ident = re.sub(r"[^a-z0-9_-]+", "-", ident).strip("-") or f"direct-{i}"
        if ident not in removed_ids:
            expected_static_ids.add(ident)
    expected_static_total = len(expected_static_ids)

    direct_notes.append({
        "id": DIRECT_TEST_ID,
        "date": "9999-12-31",
        "title": "CI direct note sync test",
        "body": "This temporary note verifies direct Notes loading.",
        "category": "Writing & craft",
        "related_note_ids": [],
    })
    DIRECT_NOTES.write_text(json.dumps(direct_notes, ensure_ascii=False), encoding="utf-8")
    # A direct note replaces the archive entry with the same ID; it is not
    # an additional note. Count valid, normalized IDs across both sources.
    expected_ids = set(expected_static_ids)
    for i, note in enumerate(direct_notes):
        if not isinstance(note, dict) or not note.get("title") or not note.get("date"):
            continue
        ident = str(note.get("id") or f"{note['date']}-{note['title']}-{i}").lower()
        ident = re.sub(r"[^a-z0-9_-]+", "-", ident).strip("-") or f"direct-{i}"
        if ident not in removed_ids:
            expected_ids.add(ident)
    expected_notes_total = len(expected_ids)

    port = free_port()
    handler = lambda *a, **kw: QuietHandler(*a, directory=str(ROOT), **kw)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            # Progressive enhancement guarantee: the full Notes archive and
            # real crawlable links must exist with JavaScript completely off.
            nojs_context = browser.new_context(java_script_enabled=False)
            nojs_page = nojs_context.new_page()
            try:
                response = nojs_page.goto(base + "/notes/", wait_until="domcontentloaded", timeout=60_000)
                if response is None or response.status >= 400:
                    failures.append(f"no-js /notes/: HTTP {getattr(response, 'status', None)}")
                else:
                    static_links = nojs_page.locator("#grid a.note[data-id]")
                    if static_links.count() != expected_static_total:
                        failures.append(
                            f"no-js /notes/: expected {expected_static_total} static Note links, "
                            f"found {static_links.count()}"
                        )
                    static_ids = set(static_links.evaluate_all(
                        "els => els.map(el => el.getAttribute('data-id'))"
                    ))
                    missing_static = sorted(expected_static_ids - static_ids)
                    if missing_static:
                        failures.append(
                            f"no-js /notes/: missing static Note IDs: {missing_static[:5]}"
                        )
                    leaked_static = sorted(removed_ids & static_ids)
                    if leaked_static:
                        failures.append(
                            f"no-js /notes/: removed Note IDs leaked into static HTML: {leaked_static}"
                        )
                    bad_hrefs = static_links.evaluate_all(
                        """els => els.filter(el => {
                            const href = el.getAttribute('href') || '';
                            return !/^\.\/n\/.+\/$/.test(href);
                        }).slice(0, 5).map(el => el.getAttribute('href'))"""
                    )
                    if bad_hrefs:
                        failures.append(
                            f"no-js /notes/: non-crawlable static Note href(s): {bad_hrefs}"
                        )
            finally:
                nojs_page.close()
                nojs_context.close()

            for viewport_name, viewport in VIEWPORTS.items():
                for path, name in pages:
                    page = browser.new_page(viewport=viewport)
                    page_errors: list[str] = []
                    page.on("pageerror", lambda exc, bag=page_errors: bag.append(str(exc)))
                    try:
                        response = page.goto(base + path, wait_until="domcontentloaded", timeout=60_000)
                        if response is None or response.status >= 400:
                            failures.append(f"{viewport_name} {path}: HTTP {getattr(response, 'status', None)}")
                            continue

                        # Let deferred JS/layout settle without waiting for third-party network idleness.
                        page.wait_for_timeout(1500 if name != "planning-tools" else 3000)

                        # Preserve the existing refresh-to-top contract for the original site pages.
                        # Standalone articles intentionally retain normal browser scroll restoration.
                        if name not in ("planning-tools", "404") and not name.startswith(("article:", "note:")):
                            page.evaluate("window.scrollTo(0, Math.min(700, Math.max(0, document.documentElement.scrollHeight - innerHeight)))")
                            page.wait_for_timeout(100)
                            page.reload(wait_until="domcontentloaded", timeout=60_000)
                            page.wait_for_timeout(800)
                            if page.evaluate("window.scrollY") > 3:
                                failures.append(f"{viewport_name} {path}: refresh did not reset scroll to top")

                        metrics = page.evaluate("""() => ({
                            htmlScroll: document.documentElement.scrollWidth,
                            htmlClient: document.documentElement.clientWidth,
                            bodyScroll: document.body ? document.body.scrollWidth : 0,
                            h1VisibleOrSemantic: document.querySelectorAll('h1').length,
                            missingAlt: [...document.images].filter(img => !img.hasAttribute('alt')).length
                        })""")
                        widest = max(metrics["htmlScroll"], metrics["bodyScroll"])
                        if widest > metrics["htmlClient"] + 4:
                            failures.append(
                                f"{viewport_name} {path}: page-level horizontal overflow "
                                f"{widest}px > {metrics['htmlClient']}px"
                            )
                        if metrics["h1VisibleOrSemantic"] != 1:
                            failures.append(
                                f"{viewport_name} {path}: expected one live h1, "
                                f"found {metrics['h1VisibleOrSemantic']}"
                            )
                        if metrics["missingAlt"]:
                            warnings.append(f"{viewport_name} {path}: {metrics['missingAlt']} image(s) without alt")

                        if page_errors:
                            failures.append(f"{viewport_name} {path}: JS error(s): {page_errors[:3]}")

                        # Core interactive smoke checks.
                        if name == "home":
                            # Regression: the workflow diagram must complete from exact
                            # source-pixel regions, not a late full-image overlay.
                            probe = browser.new_page(viewport=viewport)
                            hero_errors: list[str] = []
                            probe.on("pageerror", lambda exc, bag=hero_errors: bag.append(str(exc)))
                            try:
                                # Each frame is frozen deterministically on localhost;
                                # screenshots no longer alter the animation clock.
                                shots_dir = ROOT / "publication-preview" / "hero-frames"
                                if (ROOT / "publication-preview").is_dir():
                                    shots_dir.mkdir(parents=True, exist_ok=True)
                                stages = [
                                    ("25", 1.55), ("50", 3.05),
                                    ("75", 4.60), ("complete", 6.95),
                                ]
                                rectangles = []
                                for label, frame_position in stages:
                                    probe.goto(
                                        base + f"/?hero_frame={frame_position}",
                                        wait_until="domcontentloaded", timeout=60_000,
                                    )
                                    probe.wait_for_function(
                                        "!!document.querySelector('.hero-map.is-assembling .hero-assembly')",
                                        timeout=15_000,
                                    )
                                    if label == "complete":
                                        rectangles = probe.evaluate("""() => {
                                            const canvas = document.querySelector(
                                                '.hero-map.is-assembling canvas.hero-assembly'
                                            );
                                            return canvas ? JSON.parse(canvas.dataset.regions || '[]') : [];
                                        }""")
                                    if shots_dir.is_dir():
                                        probe.locator(".hero-map").screenshot(
                                            path=str(shots_dir / f"{viewport_name}-{label}.png"),
                                            timeout=15_000,
                                        )
                                if len(rectangles) != 14:
                                    failures.append(
                                        f"{viewport_name} /: hero must have 14 complete-image regions; "
                                        f"found {len(rectangles)}"
                                    )
                                else:
                                    xs = sorted({0, 1568} | {v for r in rectangles for v in (r["x"], r["x"]+r["w"])})
                                    ys = sorted({0, 1003} | {v for r in rectangles for v in (r["y"], r["y"]+r["h"])})
                                    for i in range(len(xs)-1):
                                        for j in range(len(ys)-1):
                                            mx = (xs[i]+xs[i+1])/2
                                            my = (ys[j]+ys[j+1])/2
                                            hits = sum(r["x"] <= mx < r["x"]+r["w"] and
                                                       r["y"] <= my < r["y"]+r["h"] for r in rectangles)
                                            if hits != 1:
                                                failures.append(
                                                    f"{viewport_name} /: hero has {hits} regions "
                                                    f"at ({mx:.0f},{my:.0f}); expected exactly one"
                                                )
                                # At the complete frame, all 14 tiles must show the
                                # exact JPEG pixels rather than dark compositing boxes.
                                final_state = probe.evaluate("""() => {
                                    const canvas = document.querySelector(
                                        '.hero-map.is-assembling canvas.hero-assembly'
                                    );
                                    const source = document.querySelector('.hero-map > img');
                                    if (!canvas || !source) return {ready:false};
                                    const reference = document.createElement('canvas');
                                    reference.width = canvas.width;
                                    reference.height = canvas.height;
                                    const ref = reference.getContext('2d', {willReadFrequently:true});
                                    ref.drawImage(source,0,0,canvas.width,canvas.height);
                                    const expected=ref.getImageData(0,0,canvas.width,canvas.height).data;
                                    const got=canvas.getContext('2d').getImageData(
                                        0,0,canvas.width,canvas.height).data;
                                    let wrong=0,samples=0;
                                    for(let y=12;y<canvas.height-12;y+=27){
                                        for(let x=12;x<canvas.width-12;x+=27){
                                            const k=(y*canvas.width+x)*4;
                                            if(Math.max(
                                                Math.abs(expected[k]-got[k]),
                                                Math.abs(expected[k+1]-got[k+1]),
                                                Math.abs(expected[k+2]-got[k+2])
                                            )>12)wrong++;
                                            samples++;
                                        }
                                    }
                                    return {ready:true,samples,wrong};
                                }""")
                                if not final_state["ready"] or final_state.get("wrong", 1) > 0:
                                    failures.append(
                                        f"{viewport_name} /: hero final canvas differs from source JPEG: "
                                        f"{final_state}"
                                    )
                                if hero_errors:
                                    failures.append(
                                        f"{viewport_name} /: hero animation JS error(s): {hero_errors[:3]}"
                                    )
                            except PlaywrightTimeoutError:
                                failures.append(f"{viewport_name} /: hero animation did not initialize")
                            finally:
                                probe.close()

                            # Cross-page invariant: the visible homepage CTA represents
                            # the active published collection before test-note injection.
                            home_note_ctas = page.locator(".notes-actions a")
                            if home_note_ctas.count() != 1 or not home_note_ctas.first.is_visible():
                                failures.append(f"{viewport_name} /: Notes CTA missing or duplicated")
                            elif home_note_ctas.first.inner_text().strip() != f"Browse all {expected_static_total} Notes →":
                                failures.append(
                                    f"{viewport_name} /: homepage Notes count does not match "
                                    f"{expected_static_total} published Notes"
                                )
                            # Check the ticker's actual rendered speed at desktop and phone widths,
                            # rather than just checking that the source contains a speed setting.
                            ticker = page.evaluate("""() => {
                                const track = document.querySelector('.tape .track');
                                const group = track?.querySelector('.ticker-sequence');
                                if (!group || group.children.length < 3) return null;
                                const items = Array.from(group.children).slice(0, 3);
                                const cycle = items.reduce((n, el) => n + el.getBoundingClientRect().width, 0);
                                const copies = group.children.length / 3;
                                const duration = parseFloat(getComputedStyle(track).animationDuration);
                                return {speed: cycle * copies / duration, duration, copies};
                            }""")
                            expected_ticker_speed = 64 if viewport_name == "phone" else 28
                            if not ticker or abs(ticker["speed"] - expected_ticker_speed) > 1:
                                failures.append(
                                    f"{viewport_name} /: ticker effective speed {ticker}, "
                                    f"expected {expected_ticker_speed}px/s"
                                )
                            # Featured previews are static images, never embedded scrollable documents.
                            if page.locator(".browser iframe, .fitpreview iframe").count():
                                failures.append(f"{viewport_name} /: static tile previews regressed to iframes")
                            if page.locator('.browser img[src*="splice-case-preview"], .fitpreview img[src*="fit-check-preview"]').count() != 2:
                                failures.append(f"{viewport_name} /: expected both static tile preview images")

                            # Top navigation must land correctly on the first click, including
                            # when the URL already has that hash and after returning from a subpage.
                            def nav_is_aligned(hash_value: str) -> bool:
                                try:
                                    page.wait_for_function(
                                        """hash => {
                                            const target = document.querySelector(hash);
                                            const header = document.querySelector('.top');
                                            if (!target || !header) return false;
                                            const expected = header.getBoundingClientRect().height;
                                            return location.hash === hash &&
                                                Math.abs(target.getBoundingClientRect().top - expected) <= 3;
                                        }""",
                                        arg=hash_value,
                                        timeout=3_000,
                                    )
                                    return True
                                except PlaywrightTimeoutError:
                                    return False

                            for href in ["#cases", "#projects", "#tools", "#writing"]:
                                link = page.locator(f'.nav a[href="{href}"]')
                                if link.count() != 1:
                                    failures.append(f"{viewport_name} /: missing nav link {href}")
                                    continue
                                link.click()
                                if not nav_is_aligned(href):
                                    failures.append(
                                        f"{viewport_name} /: first click on {href} did not align target below sticky header"
                                    )

                            # Re-clicking the current hash after scrolling away must realign it.
                            projects_link = page.locator('.nav a[href="#projects"]')
                            projects_link.click()
                            nav_is_aligned("#projects")
                            page.evaluate("window.scrollBy(0, 240)")
                            page.wait_for_timeout(100)
                            projects_link.click()
                            if not nav_is_aligned("#projects"):
                                failures.append(
                                    f"{viewport_name} /: repeated #projects click did not realign existing hash"
                                )

                            # Direct section URLs must align on initial load.
                            page.goto(base + "/#writing", wait_until="domcontentloaded", timeout=60_000)
                            if not nav_is_aligned("#writing"):
                                failures.append(
                                    f"{viewport_name} /#writing: direct hash load did not align target"
                                )
                            page.reload(wait_until="domcontentloaded", timeout=60_000)
                            page.wait_for_timeout(800)
                            reload_y = page.evaluate("window.scrollY")
                            reload_hash = page.evaluate("location.hash")
                            if reload_y > 3 or reload_hash:
                                failures.append(
                                    f"{viewport_name} /#writing: refresh did not reset homepage to top "
                                    f"(scrollY={reload_y}, hash={reload_hash!r})"
                                )

                            # Browser-history return must restore the previously selected section.
                            page.goto(base + "/", wait_until="domcontentloaded", timeout=60_000)
                            page.locator('.nav a[href="#projects"]').click()
                            if not nav_is_aligned("#projects"):
                                failures.append(
                                    f"{viewport_name} /: could not establish #projects before history test"
                                )
                            page.goto(base + "/about/", wait_until="domcontentloaded", timeout=60_000)
                            page.go_back(wait_until="domcontentloaded")
                            if not nav_is_aligned("#projects"):
                                failures.append(
                                    f"{viewport_name} /: browser Back from /about/ did not restore #projects"
                                )

                            # The About page's own return links intentionally go to the homepage top.
                            page.goto(base + "/about/", wait_until="domcontentloaded", timeout=60_000)
                            back = page.locator('a.back[href="../#top"]').first
                            if back.count():
                                back.click()
                                page.wait_for_url(base + "/#top", timeout=10_000)
                                try:
                                    page.wait_for_function("window.scrollY <= 3", timeout=3_000)
                                except PlaywrightTimeoutError:
                                    failures.append(
                                        f"{viewport_name} /about/: Back to work did not return to homepage top"
                                    )
                                page.locator('.nav a[href="#tools"]').click()
                                if not nav_is_aligned("#tools"):
                                    failures.append(
                                        f"{viewport_name} /: nav failed after About returned to top"
                                    )
                            else:
                                failures.append(f"{viewport_name} /about/: missing #top back-to-home link")

                            for opener, modal, closer in [
                                ("#paypal-open", "#paypal-modal", "#paypal-close"),
                                ("#simplebet-open", "#simplebet-modal", "#simplebet-close"),
                            ]:
                                if page.locator(opener).count():
                                    page.locator(opener).click()
                                    if "open" not in (page.locator(modal).get_attribute("class") or ""):
                                        failures.append(f"{viewport_name} /: {modal} did not open")
                                    page.locator(closer).click()
                        elif name == "notes":
                            try:
                                page.wait_for_function(
                                    f'document.documentElement.dataset.notesTotal === "{expected_notes_total}"',
                                    timeout=10_000,
                                )
                            except PlaywrightTimeoutError:
                                failures.append(
                                    f"{viewport_name} /notes/: expected total {expected_notes_total} "
                                    "after direct-note load"
                                )
                            if page.locator(f'[data-id="{DIRECT_TEST_ID}"]').count() != 1:
                                failures.append(
                                    f"{viewport_name} /notes/: directly added test note did not render"
                                )
                            # Related links must actually navigate between Notes
                            # within the existing dialog, on desktop and phone.
                            page.evaluate("""() => openNote(NOTES.find(n => String(n.id) === 'requirements-are-design-work-20261021'))""")
                            related = page.locator("#dbody .related-thinking a")
                            related.first.wait_for(timeout=15_000)
                            # A new editorial relationship can outrank older links.
                            # Verify both relevant destinations remain discoverable
                            # and that navigating to the established note still works.
                            shaping_link = related.filter(has_text="Shaping Is Finding a Buildable Path")
                            new_link = related.filter(has_text="The Space Before the Shape")
                            if shaping_link.count() != 1 or new_link.count() != 1:
                                failures.append(f"{viewport_name} /notes/: expected related links missing or duplicated")
                            else:
                                shaping_link.click()
                                page.wait_for_function(
                                    "() => document.getElementById('dtitle').textContent === 'Shaping Is Finding a Buildable Path'",
                                    timeout=10_000,
                                )
                                if not page.locator("#dialog[open]").count():
                                    failures.append(f"{viewport_name} /notes/: related navigation closed the modal")
                                if page.evaluate("location.hash") != "#note-shaping-a-buildable-path-20261019":
                                    failures.append(f"{viewport_name} /notes/: related navigation lost the note hash")
                            # Switch within the still-open dialog, matching how
                            # related-note navigation works for readers.
                            # The normal close behavior is checked separately below.
                            page.evaluate("""() => openNote(NOTES.find(n => String(n.id) === '299848006'))""")
                            page.locator("#dbody ol li").first.wait_for(timeout=15_000)
                            actual_numbers = page.evaluate("""() => {
                                const result = [];
                                for (const list of document.querySelectorAll("#dbody ol")) {
                                    let number = list.start || 1;
                                    for (const item of list.children) {
                                        if (item.tagName === "LI") result.push(number++);
                                    }
                                }
                                return result;
                            }""")
                            if actual_numbers[:11] != list(range(1, 12)):
                                failures.append(
                                    f"{viewport_name} /notes/: published modal numbered "
                                    f"{actual_numbers[:11]} instead of 1..11"
                                )
                            page.locator("#close").click()
                            # Interactive Notes must open in the same dialog, with their
                            # script running inside the isolated frame (also on phones).
                            page.locator('[data-id="comedy-constellation-20261022"]').first.click()
                            page.locator("#dialog[open].interactive-open").wait_for(timeout=15_000)
                            atlas = page.frame_locator("#interactive-note-frame")
                            atlas.locator("#compare").wait_for(timeout=25_000)
                            atlas.locator("#compare").click()
                            atlas.locator("#compare-builder").wait_for(state="visible", timeout=10_000)
                            atlas.locator("#compare-first").select_option("p0")
                            atlas.locator("#compare-second").select_option("p1")
                            if atlas.locator("#count-people").inner_text().strip() != "44":
                                failures.append(f"{viewport_name} /notes/: embedded constellation lost its data")
                            if page.evaluate("location.hash") != "#note-comedy-constellation-20261022":
                                failures.append(f"{viewport_name} /notes/: embedded note did not retain modal hash")
                            page.locator("#close").click()
                            if page.locator("#dialog[open]").count():
                                failures.append(f"{viewport_name} /notes/: constellation dialog did not close")
                            try:
                                page.wait_for_function(
                                    "() => !document.getElementById('interactive-note-frame').getAttribute('src')",
                                    timeout=5_000,
                                )
                            except PlaywrightTimeoutError:
                                failures.append(f"{viewport_name} /notes/: constellation iframe was not unloaded")
                            # A custom editorial Note must show exactly the shared
                            # category accent, and Safari must never reuse stale
                            # cached HTML when reopening the Notes modal.
                            page.locator('[data-id="what-a-line-can-leave-out-20261107"]').first.click()
                            forest = page.frame_locator("#interactive-note-frame")
                            forest.locator("main.wrap h1").wait_for(timeout=15_000)
                            forest_bar = forest.locator("main.wrap").evaluate("""el => {
                                const before = getComputedStyle(el, "::before");
                                return {
                                    sharedAccentHeight: before.height,
                                    sharedAccentDisplay: before.display,
                                    redundantAccentCount: el.querySelectorAll(".kicker").length
                                };
                            }""")
                            if forest_bar["sharedAccentHeight"] != "5px" or forest_bar["sharedAccentDisplay"] != "block":
                                failures.append(f"{viewport_name} /notes/: Forest Note lost its shared category accent")
                            if forest_bar["redundantAccentCount"] != 0:
                                failures.append(f"{viewport_name} /notes/: Forest Note has a duplicated accent")
                            frame_src = page.locator("#interactive-note-frame").get_attribute("src") or ""
                            full_link = page.locator(".interactive-note-tools a").get_attribute("href") or ""
                            if "v=" not in frame_src or "embed=1" not in frame_src or "v=" not in full_link:
                                failures.append(f"{viewport_name} /notes/: Forest Note iframe and full-page link are not cache-busted")
                            page.locator("#close").click()
                            page.locator("#dialog[open]").wait_for(state="hidden", timeout=8_000)
                            # Escape while focus is inside the iframe must also
                            # dismiss the parent dialog, not merely reset the map.
                            page.locator('[data-id="comedy-constellation-20261022"]').first.click()
                            atlas.locator("#search").focus()
                            atlas.locator("#search").press("Escape")
                            page.locator("#dialog[open]").wait_for(state="hidden", timeout=8_000)
                            leaked_removed = page.evaluate(
                                "(ids) => NOTES.filter(n => ids.includes(String(n.id))).map(n => String(n.id))",
                                sorted(removed_ids),
                            )
                            if leaked_removed:
                                failures.append(
                                    f"{viewport_name} /notes/: removed note IDs leaked into runtime: "
                                    f"{leaked_removed}"
                                )
                            for removed_id in sorted(removed_ids):
                                probe = browser.new_page(viewport=viewport)
                                try:
                                    probe.goto(
                                        base + f"/notes/#note-{removed_id}",
                                        wait_until="domcontentloaded",
                                        timeout=60_000,
                                    )
                                    probe.wait_for_timeout(1200)
                                    if probe.evaluate("location.hash"):
                                        failures.append(
                                            f"{viewport_name} /notes/#note-{removed_id}: "
                                            "removed-note hash was not cleared"
                                        )
                                    if probe.locator("#dialog[open]").count():
                                        failures.append(
                                            f"{viewport_name} /notes/#note-{removed_id}: "
                                            "removed note dialog opened"
                                        )
                                finally:
                                    probe.close()
                            if page.locator("#resultCount b").count():
                                shown = page.locator("#resultCount b").inner_text()
                                if shown != str(expected_notes_total):
                                    failures.append(
                                        f"{viewport_name} /notes/: displayed total {shown}, "
                                        f"expected {expected_notes_total}"
                                    )
                            # A phrase occurring only at the end of a long Note
                            # must still be searchable and shown in its card snippet.
                            page.locator("#search").fill("unexamined preference")
                            page.locator('[data-id="299848006"]').first.wait_for(timeout=10_000)
                            card = page.locator('[data-id="299848006"]').first
                            if "unexamined preference" not in card.locator(".excerpt").inner_text().lower():
                                failures.append(f"{viewport_name} /notes/: full-body result lacks matching passage")
                            page.locator("#search").fill("")
                            noisy_feed = page.evaluate("""() => NOTES.map(n => ({
                                id: String(n.id),
                                title: feedTitle(n),
                                excerpt: feedExcerpt(n, feedTitle(n))
                            })).filter(x => /https?:\\/\\//i.test(x.title + " " + x.excerpt) || /\\bAttachments?\\b/i.test(x.title + " " + x.excerpt)).slice(0, 5)""")
                            if noisy_feed:
                                failures.append(
                                    f"{viewport_name} /notes/: raw link/attachment noise leaked into feed: "
                                    f"{noisy_feed}"
                                )
                        elif name == "planning-tools":
                            try:
                                page.wait_for_function("window.__PLANNING_PORTAL_READY__ === true", timeout=20_000)
                            except PlaywrightTimeoutError:
                                failures.append(f"{viewport_name} /planning-tools/: runtime did not become ready")
                        elif name == "article:finding-what-is-worth-inventing":
                            check_invention_article(page)
                            if viewport_name == "desktop":
                                tablet = browser.new_page(viewport={"width": 768, "height": 1024})
                                tablet_errors = []
                                tablet.on("pageerror", lambda exc: tablet_errors.append(str(exc)))
                                try:
                                    tablet.goto(base + path, wait_until="domcontentloaded", timeout=60_000)
                                    check_invention_article(tablet)
                                    assert tablet.evaluate("""() => Math.max(
                                        document.documentElement.scrollWidth, document.body.scrollWidth
                                    ) <= document.documentElement.clientWidth + 4"""), "Tablet overflow"
                                    assert not tablet_errors, tablet_errors
                                finally:
                                    tablet.close()
                        elif name == "splice":
                            if page.locator("#next-button").count() and page.locator("#next-button").is_visible():
                                before = page.locator("#counter").inner_text() if page.locator("#counter").count() else ""
                                page.locator("#next-button").click()
                                page.wait_for_timeout(200)
                                after = page.locator("#counter").inner_text() if page.locator("#counter").count() else ""
                                if before == after:
                                    failures.append(f"{viewport_name} /splice/: next control did not advance")
                    except Exception as exc:
                        failures.append(f"{viewport_name} {path}: {type(exc).__name__}: {exc}")
                    finally:
                        page.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        DIRECT_NOTES.write_text(original_direct, encoding="utf-8")

    for w in sorted(set(warnings)):
        print("WARNING:", w)
    for f in failures:
        print("ERROR:", f)

    checks = len(pages) * len(VIEWPORTS)
    if failures:
        print(f"FAILED: {len(failures)} error(s) across {checks} browser/page combinations.")
        return 1
    print(f"PASS: {checks} browser/page combinations; no page-level overflow or runtime failures.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
