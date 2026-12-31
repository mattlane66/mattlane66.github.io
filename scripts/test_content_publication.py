#!/usr/bin/env python3
"""Actual desktop/touch testing of the receipt's changed Note pages.

The expected related destinations come from the independently validated
generated HTML, not a historical list. Every rendered related link is clicked.
"""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

SITE = "https://mattlane66.github.io"

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

def activate(locator, touch):
    if touch:
        locator.tap(timeout=10000)
    else:
        locator.click(timeout=10000)

def exercise(browser_type, name, touch, base, pages, screenshots):
    browser = browser_type.launch()
    context = browser.new_context(viewport={"width": 390 if touch else 1440, "height": 844 if touch else 900},
                                  has_touch=touch, is_mobile=touch, accept_downloads=True)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    # Browser tests prove native navigation independent of an external site's
    # uptime. First-party local or live pages are always actually fetched.
    def route_handler(route):
        url = route.request.url
        if url.startswith(base + "/"):
            route.continue_()
        elif route.request.resource_type == "document":
            route.fulfill(status=200, headers={"X-Frame-Options": "DENY"}, body="External navigation test")
        else:
            route.abort()
    context.route("**/*", route_handler)

    def go(path):
        res = page.goto(base + path, wait_until="domcontentloaded")
        assert res and res.status == 200, path
    def layout():
        assert page.locator("h1").count() == 1
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth+4")
    def archive():
        go("/notes/")
        page.wait_for_function("document.documentElement.dataset.notesReady==='true'")
        layout()
        page.evaluate("limit=NOTES.length;render()")
    def find_id(path):
        return page.evaluate("""path=>NOTES.find(n=>new URL(noteHref(n),location.href).pathname===path)?.id""", path)
    def open_card(ident):
        archive()
        card = page.locator('[data-id='+json.dumps(str(ident))+']')
        activate(card, touch)
        page.locator("#dialog[open]").wait_for()
        page.wait_for_function("id=>location.hash==='#note-'+id", arg=str(ident))
        if page.locator("#dialog.interactive-open").count():
            page.wait_for_function("""() => {
                const f=document.getElementById('interactive-note-frame');
                return f.contentDocument?.documentElement?.dataset.noteNavReady==='true' &&
                  f.contentDocument?.location.pathname===new URL(f.src).pathname;
            }""")
            return page.frame_locator("#interactive-note-frame")
        page.wait_for_function("document.getElementById('dbody').dataset.status==='published'")
        return page.locator("#dbody")
    try:
        archive()
        if screenshots:
            page.screenshot(path=str(screenshots / (name+"-archive.png")))
        for rel in pages:
            path = "/" + rel.removesuffix("index.html")
            archive()
            ident = find_id(path)
            assert ident, f"No archive card for {path}"
            go(path)
            layout()
            title = page.locator("h1").inner_text().strip()
            body = page.locator("article.body")
            expected_body = body.inner_text().strip() if body.count() else ""
            assert title
            # Snapshot the validated related links before testing the modal.
            destinations = page.locator(".related-thinking a[href]").evaluate_all(
                "els=>els.map(a=>new URL(a.href).pathname)")
            assert len(destinations) == len(set(destinations)), path
            if screenshots:
                page.screenshot(path=str(screenshots / (name+"-"+rel.split("/")[-2]+".png")))
            # Test actual modal and every currently displayed related Note.
            scope = open_card(ident)
            modal_title = (scope.locator("h1").inner_text().strip()
                           if page.locator("#dialog.interactive-open").count()
                           else page.locator("#dtitle").inner_text().strip())
            assert modal_title == title, (modal_title, title)
            if expected_body and not page.locator("#dialog.interactive-open").count():
                assert expected_body in scope.inner_text().strip(), path
            go("/")
            home_link = page.locator('a.thought[href$="#note-'+str(ident)+'"]')
            if home_link.count():
                activate(home_link.first, touch)
                page.wait_for_function("id=>location.hash==='#note-'+id && document.getElementById('dialog').open", arg=str(ident))
            scope = open_card(ident)
            modal_links = scope.locator(".related-thinking a[href]").evaluate_all(
                "els=>els.map(a=>new URL(a.href).pathname)")
            assert modal_links == destinations, (path, modal_links, destinations)
            for target in destinations:
                scope = open_card(ident)
                interactive = bool(page.locator("#dialog.interactive-open").count())
                link = scope.locator(".related-thinking a[href]")
                idx = destinations.index(target)
                assert urlsplit(link.nth(idx).get_attribute("href")).path == target
                if interactive or target.startswith("/articles/"):
                    activate(link.nth(idx), touch)
                    page.wait_for_url(base+target, timeout=10000)
                    assert page.locator("h1").count() == 1
                else:
                    target_id = find_id(target)
                    assert target_id
                    activate(link.nth(idx), touch)
                    page.wait_for_function("id=>location.hash==='#note-'+id", arg=str(target_id), timeout=10000)
                # Standalone version must navigate to the same destination.
                go(path)
                activate(page.locator(".related-thinking a[href]").nth(idx), touch)
                page.wait_for_url(base+target, timeout=10000)
            # Check the card close interaction, including when there are no links.
            open_card(ident)
            activate(page.locator("#close"), touch)
            page.wait_for_function("!document.getElementById('dialog').open && !location.hash.startsWith('#note-')")
            print(name, path, len(destinations), "related links passed", flush=True)
        assert not errors, errors
    finally:
        context.close()
        browser.close()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--site", type=Path)
    p.add_argument("--receipt", type=Path, required=True)
    p.add_argument("--screenshots", type=Path)
    p.add_argument("--live", action="store_true")
    p.add_argument("--engine", choices=("chromium","webkit","firefox","all"), default="all")
    args=p.parse_args()
    data=json.loads(args.receipt.read_text())
    if not args.live and not args.site:
        p.error("--site is required for local verification")
    if not data["pages"]:
        raise ValueError("No changed Note pages to test")
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    server=None
    try:
        if args.live:
            base=SITE
        else:
            server=ThreadingHTTPServer(("127.0.0.1",0),partial(Quiet,directory=str(args.site.resolve())))
            Thread(target=server.serve_forever,daemon=True).start()
            base=f"http://127.0.0.1:{server.server_port}"
        with sync_playwright() as pw:
            for engine in ("chromium","webkit","firefox"):
                if args.engine not in ("all",engine):
                    continue
                for touch in ([False] if engine=="firefox" else [False,True]):
                    exercise(getattr(pw,engine),engine+("-touch" if touch else "-desktop"),touch,base,data["pages"],args.screenshots)
    finally:
        if server:
            server.shutdown()

if __name__=="__main__":
    main()
