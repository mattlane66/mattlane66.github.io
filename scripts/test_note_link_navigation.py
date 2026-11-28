#!/usr/bin/env python3
"""Real touch activation of every archive card and representative link paths."""
import argparse
import functools
import json
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

def activate(locator, touch):
    if touch:
        locator.tap(timeout=10000)
    else:
        locator.click(timeout=10000)

def run(engine, name, touch, base, full):
    browser = engine.launch()
    context = browser.new_context(viewport={"width": 390 if touch else 1280, "height": 844 if touch else 900},
                                  has_touch=touch, is_mobile=touch, accept_downloads=True)
    # A simulated remote response with a frame denial tests browsing context,
    # not destination availability (the HTTP inventory checks that separately).
    def route_handler(route):
        if route.request.url.startswith(base + "/"):
            route.continue_()
        elif route.request.resource_type == "document":
            route.fulfill(status=200, headers={"X-Frame-Options": "DENY"}, body="Navigation test destination")
        else:
            route.abort()
    context.route("**/*", route_handler)
    page = context.new_page()
    failures, cards, tested = [], 0, []
    try:
        page.goto(base + "/notes/", wait_until="domcontentloaded")
        page.wait_for_function("document.documentElement.dataset.notesReady==='true'")
        ids = page.evaluate("NOTES.map(n=>String(n.id))")
        if not full:
            ids = [ids[0], "requirements-are-design-work-20261021", "299848006", "comedy-constellation-20261022"]
        page.evaluate("limit=NOTES.length;render()")
        for ident in ids:
            try:
                # The actual link is activated by touch/mouse; no JS opens the modal.
                card = page.locator('[data-id="'+ident+'"]')
                activate(card, touch)
                page.locator("#dialog[open]").wait_for(timeout=10000)
                page.wait_for_function("id=>location.hash==='#note-'+id", arg=ident, timeout=10000)
                if page.locator("#dialog.interactive-open").count():
                    page.wait_for_function("""() => {
                        const frame = document.getElementById('interactive-note-frame');
                        return frame.contentDocument?.readyState === 'complete' &&
                            frame.contentDocument?.location.pathname === new URL(frame.src).pathname;
                    }""", timeout=15000)
                else:
                    page.wait_for_function("document.getElementById('dbody').textContent!=='Loading note…'", timeout=10000)
                    assert not page.locator("#dbody a").filter(has_text="Open full note →").count(), "published body fell back to source"
                # Every displayed Note must preserve a valid navigation context.
                if page.locator("#dialog.interactive-open").count():
                    trapped = page.frame_locator("#interactive-note-frame").locator("a[href]").evaluate_all("""els => els.filter(a => {
                        const raw=a.getAttribute('href')||'';
                        return raw && !raw.startsWith('#') && !a.hasAttribute('download') &&
                            /^https?:/.test(a.href) && (!a.target||a.target==='_self');
                    }).map(a=>a.href)""")
                    assert not trapped, f"embedded links lack safe native targets: {trapped}"
                else:
                    wrong = page.locator("#dbody a[href], #dcomments a[href]").evaluate_all("""els => els.filter(a => {
                        const href=a.getAttribute('href')||'';
                        return href.startsWith('#') || (!/^(?:[a-z][a-z0-9+.-]*:|\/\/|\/)/i.test(href));
                    }).map(a=>a.href)""")
                    assert not wrong, f"modal links not rebased: {wrong}"
                cards += 1
            except Exception as err:
                failures.append(f"card {ident}: {err}")
            finally:
                if page.locator("#dialog[open]").count():
                    page.locator("#close").click(timeout=10000)
        def open_card(ident):
            page.goto(base + "/notes/", wait_until="domcontentloaded")
            page.wait_for_function("document.documentElement.dataset.notesReady==='true'")
            page.evaluate("limit=NOTES.length;render()")
            activate(page.locator('[data-id="'+ident+'"]'), touch)
        # Native external link must leave the iframe even if the destination
        # rejects embedding. Test the first citation and every research URL.
        for href in [
            "https://www.claymath.org/millennium/p-vs-np/",
            "https://www.youtube.com/watch?v=E3vYVGMgZYY",
            "https://groups.psych.northwestern.edu/gentner/papers/Gentner83.2b.pdf",
            "https://people.math.harvard.edu/~ctm/home/text/others/shannon/entropy/entropy.pdf",
            "https://www.feynmanlectures.caltech.edu/I_04.html",
            "https://web.stanford.edu/class/archive/engr/engr40m.1178/slides/signals.pdf",
            "https://groups.psych.northwestern.edu/gentner/papers/GentnerLoewensteinThompson03.pdf",
            "https://aaalab.stanford.edu/papers/time_for_telling.pdf",
            "https://doi.org/10.3102/00346543211019105",
            "https://education.asu.edu/lcl/publications/chi-m-t-h-bassok-m-lewis-m-reimann-p-glaser-r-1989-self-explanations-how-0",
        ]:
            for mode in ("embedded", "standalone"):
                try:
                    if mode == "embedded":
                        open_card("designing-for-understanding-20261128")
                        scope = page.frame_locator("#interactive-note-frame")
                    else:
                        page.goto(base+"/notes/n/designing-for-understanding/", wait_until="domcontentloaded")
                        scope = page
                    activate(scope.locator("a[href="+json.dumps(href)+"]").first, touch)
                    page.wait_for_url(href, timeout=10000)
                    tested.append(f"{mode} {href}")
                except Exception as err:
                    failures.append(f"{mode} {href}: {err}")
        try:
            open_card("designing-for-understanding-20261128")
            frame = page.frame_locator("#interactive-note-frame")
            with page.expect_download(timeout=10000) as info:
                activate(frame.locator("a[download]").first, touch)
            assert info.value.suggested_filename == "explanatory-design-meta-prompt.md"
            tested.append("embedded Markdown download")
        except Exception as err:
            failures.append(f"download: {err}")
        # Exercise all the new note's internal related links and archive navigation.
        for href in ["/notes/n/good-diagramming-practice/", "/notes/n/from-procedure-design-to-knowledge-use/",
                     "/notes/n/education-beyond-the-given/"]:
            try:
                open_card("designing-for-understanding-20261128")
                frame = page.frame_locator("#interactive-note-frame")
                activate(frame.locator("a[href="+json.dumps(href)+"]").first, touch)
                page.wait_for_url(base+href, timeout=10000)
                tested.append("embedded "+href)
            except Exception as err:
                failures.append(f"embedded {href}: {err}")
        try:
            open_card("designing-for-understanding-20261128")
            frame = page.frame_locator("#interactive-note-frame")
            activate(frame.locator("a.back"), touch)
            page.wait_for_url("https://mattlane66.github.io/notes/", timeout=10000)
            tested.append("embedded archive return")
        except Exception as err:
            failures.append(f"archive return: {err}")
        try:
            open_card("requirements-are-design-work-20261021")
            link = page.locator("#dbody .related-thinking a").first
            href = link.get_attribute("href")
            target_id = page.evaluate("(href)=>NOTES.find(n=>new URL(noteHref(n),location.href).pathname===new URL(href,location.href).pathname).id", href)
            activate(link, touch)
            page.wait_for_function("id=>location.hash==='#note-'+id", arg=str(target_id))
            tested.append("standard modal related link")
        except Exception as err:
            failures.append(f"related link: {err}")
    finally:
        context.close()
        browser.close()
    return {"browser": name, "touch": touch, "cards_tested": cards, "link_activations": tested, "failures": failures}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--all-cards", action="store_true")
    p.add_argument("--output", default="note-link-browser-audit.json")
    p.add_argument("--webkit", action="store_true")
    args = p.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    results = []
    try:
        with sync_playwright() as pw:
            results.append(run(pw.chromium, "Chromium desktop", False, base, False))
            results.append(run(pw.chromium, "Chromium touch", True, base, args.all_cards))
            if args.webkit:
                results.append(run(pw.webkit, "WebKit touch", True, base, args.all_cards))
    finally:
        server.shutdown()
        Path(args.output).write_text(json.dumps(results, indent=2), encoding="utf-8")
    for result in results:
        print(result["browser"], result["cards_tested"], "cards;", len(result["link_activations"]), "link activations")
        for err in result["failures"]:
            print("FAIL", err)
    return any(x["failures"] for x in results)

if __name__ == "__main__":
    raise SystemExit(main())
