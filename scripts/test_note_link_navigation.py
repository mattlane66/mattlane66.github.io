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

def run(engine, name, touch, base, full, shard=0, shards=1, selected=None):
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
        representative = [ids[0], "requirements-are-design-work-20261021", "299848006", "comedy-constellation-20261022"]
        if selected is not None:
            routes = {"/" + p.removesuffix("index.html") for p in selected if p.startswith("notes/n/")}
            inventory = page.evaluate("NOTES.map(n=>[String(n.id),new URL(noteHref(n),location.href).pathname])")
            matched = {route for ident, route in inventory if route in routes}
            if matched != routes:
                print("Unresolved scoped archive routes; testing every card:", sorted(routes - matched), flush=True)
                # Scoped jobs have one shard per browser, so fallback covers all.
            else:
                ids = list(dict.fromkeys(representative + [ident for ident, route in inventory if route in routes]))
        elif not full:
            ids = representative
        else:
            ids = ids[shard::shards]
        page.evaluate("limit=NOTES.length;render()")
        for ident in ids:
            try:
                # A failed navigation must not invalidate the remaining card tests.
                if page.url.split("#", 1)[0] != base + "/notes/":
                    page.goto(base + "/notes/", wait_until="domcontentloaded")
                    page.wait_for_function("document.documentElement.dataset.notesReady==='true'")
                    page.evaluate("limit=NOTES.length;render()")
                # The actual link is activated by touch/mouse; no JS opens the modal.
                card = page.locator('[data-id="'+ident+'"]')
                expected_href = page.evaluate("id=>noteHref(NOTES.find(n=>String(n.id)===id))", ident)
                assert card.get_attribute("href") == expected_href, "Archive card must retain its canonical full-page destination"
                activate(card, touch)
                page.locator("#dialog[open]").wait_for(timeout=10000)
                page.wait_for_function("id=>location.hash==='#note-'+id", arg=ident, timeout=10000)
                if page.locator("#dialog.interactive-open").count():
                    page.wait_for_function("""() => {
                        const frame = document.getElementById('interactive-note-frame');
                        return frame.contentDocument?.documentElement?.dataset.noteNavReady === 'true' &&
                            frame.contentDocument?.location.pathname === new URL(frame.src).pathname;
                    }""", timeout=15000)
                else:
                    page.wait_for_function("document.getElementById('dbody').dataset.status !== 'loading'", timeout=10000)
                    assert page.locator("#dbody").get_attribute("data-status") == "published"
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
                if cards % 25 == 0:
                    print(name, cards, "cards passed", flush=True)
            except Exception as err:
                failures.append(f"card {ident} (URL: {page.url}): {err}")
                print("FAIL card", name, ident, str(err)[:400], flush=True)
            finally:
                if page.locator("#dialog[open]").count():
                    activate(page.locator("#close"), touch)
                    page.wait_for_function("!document.getElementById('dialog').open && !location.hash.startsWith('#note-')", timeout=10000)
        def open_card(ident):
            page.goto(base + "/notes/", wait_until="domcontentloaded")
            page.wait_for_function("document.documentElement.dataset.notesReady==='true'")
            page.evaluate("limit=NOTES.length;render()")
            activate(page.locator('[data-id="'+ident+'"]'), touch)
        # Native external link must leave the iframe even if the destination
        # rejects embedding. Test the first citation and every research URL.
        page.goto(base+"/notes/n/designing-for-understanding/", wait_until="domcontentloaded")
        hrefs=page.locator("a[href]").evaluate_all("""els=>[...new Set(els.map(a=>a.href).filter(h=>/^https?:/.test(h)&&!h.startsWith(location.origin+'/')&&!h.startsWith('https://mattlane66.github.io/'))) ]""")
        assert len(hrefs)>=8, "Unexpected loss of research citations"
        for href in hrefs:
            for mode in ("embedded", "standalone"):
                try:
                    if mode == "embedded":
                        open_card("designing-for-understanding-20261128")
                        page.wait_for_function("document.getElementById('interactive-note-frame').contentDocument?.documentElement?.dataset.noteNavReady==='true'", timeout=10000)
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
        # Related thinking is generated editorial data. The independent
        # related-notes test verifies the exact destinations against the model.
        # Discover the actual rendered links and exercise each one, rather
        # than requiring a historical ranking that can legitimately change.
        page.goto(base + "/notes/n/designing-for-understanding/", wait_until="domcontentloaded")
        related_hrefs = page.locator(".related-thinking a[href]").evaluate_all(
            "els=>els.map(a=>a.getAttribute('href'))")
        assert related_hrefs, "Representative interactive Note lost all Related thinking links"
        assert len(related_hrefs) == len(set(related_hrefs)), "Duplicate related links"
        for href in related_hrefs:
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
        # A browser that rejects History API writes must not redirect a modal
        # to a full page. Exercise actual activation with only the quota fault
        # simulated; normal all-card runs above still use native browser APIs.
        try:
            page.goto(base + "/notes/", wait_until="domcontentloaded")
            page.wait_for_function("document.documentElement.dataset.notesReady==='true'")
            page.evaluate("""() => {
                history.replaceState = () => { throw new DOMException('History write quota', 'SecurityError') };
            }""")
            ident = page.evaluate("String(NOTES[0].id)")
            activate(page.locator('[data-id="'+ident+'"]'), touch)
            page.wait_for_function("id=>document.getElementById('dialog')?.open && location.hash==='#note-'+id", arg=ident)
            activate(page.locator("#close"), touch)
            page.wait_for_function("!document.getElementById('dialog')?.open && !location.hash.startsWith('#note-')")
            assert page.url.split("#", 1)[0] == base + "/notes/"
            tested.append("modal open/close with History API quota fault")
        except Exception as err:
            failures.append(f"history quota fallback: {err}")
    finally:
        context.close()
        browser.close()
    return {"browser": name, "touch": touch, "cards_tested": cards, "link_activations": tested, "failures": failures}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--all-cards", action="store_true")
    p.add_argument("--live", action="store_true", help="Exercise deployed first-party pages, with external navigation probes intercepted")
    p.add_argument("--output", default="note-link-browser-audit.json")
    p.add_argument("--webkit", action="store_true")
    p.add_argument("--firefox", action="store_true")
    p.add_argument("--engine", choices=("chromium","webkit","firefox"))
    p.add_argument("--shard", type=int, default=0)
    p.add_argument("--shards", type=int, default=1)
    p.add_argument("--publication-base", default="")
    args = p.parse_args()
    selected = None
    if args.publication_base and not args.live and args.shards == 1:
        from publication_scope import publication_pages, scope_kind
        candidate = publication_pages(args.publication_base)
        if scope_kind(candidate) == "note":
            selected = candidate
    server = None
    if args.live:
        base = "https://mattlane66.github.io"
    else:
        server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
    results = []
    try:
        with sync_playwright() as pw:
            if args.engine in (None,"chromium"):
                if args.shard==0:
                    results.append(run(pw.chromium, "Chromium desktop", False, base, False, selected=selected))
                results.append(run(pw.chromium, "Chromium touch", True, base, args.all_cards, args.shard, args.shards, selected=selected))
            if args.engine=="webkit" or (args.engine is None and args.webkit):
                if args.shard==0:
                    results.append(run(pw.webkit, "WebKit desktop", False, base, False, selected=selected))
                results.append(run(pw.webkit, "WebKit touch", True, base, args.all_cards, args.shard, args.shards, selected=selected))
            if args.engine=="firefox" or (args.engine is None and args.firefox):
                results.append(run(pw.firefox, "Firefox desktop", False, base, args.all_cards, args.shard, args.shards, selected=selected))
    finally:
        if server:
            server.shutdown()
        Path(args.output).write_text(json.dumps(results, indent=2), encoding="utf-8")
    for result in results:
        print(result["browser"], result["cards_tested"], "cards;", len(result["link_activations"]), "link activations")
        for err in result["failures"]:
            print("FAIL", err)
    return any(x["failures"] for x in results)

if __name__ == "__main__":
    raise SystemExit(main())
