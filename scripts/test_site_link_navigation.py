#!/usr/bin/env python3
"""Exercise visible links across public articles, homepage, case studies and tools.

Use the actual page and trusted mouse/touch activation. Intercept only destination
documents after the click, not the source page, and record excluded hidden or
non-navigation links separately. The HTTP audit independently checks destinations.
"""
import argparse
import functools
import json
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://mattlane66.github.io"

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

def sources(selected=None):
    if selected is not None:
        for rel in selected:
            yield rel, "/" + rel.removesuffix("index.html")
        return
    for path in sorted(ROOT.rglob("*.html")):
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith(("notes/", "publication-preview/", "google")) or any(x.startswith(".") for x in Path(rel).parts):
            continue
        if rel == "404.html":
            yield rel, "/404.html"
        else:
            yield rel, "/" + rel.removesuffix("index.html")

def run(engine, mode, base, selected=None):
    touch = mode == "touch"
    browser = engine.launch()
    context = browser.new_context(viewport={"width": 390 if touch else 1440, "height": 844 if touch else 900},
                                  has_touch=touch, is_mobile=touch, accept_downloads=True)
    state = {"loading": True}
    # Map first-party absolute links to the local fixture only for source loading.
    # After activation, every document request records the intended destination;
    # external pages need not be allowed to load in CI.
    def route_handler(route):
        req = route.request
        if req.resource_type == "document":
            if state["loading"] and req.url.startswith(base+"/"):
                route.continue_()
            elif state["loading"]:
                route.abort()
            elif req.url.startswith(base+"/assets/") and urlsplit(req.url).path.endswith(".md"):
                route.continue_()
            elif req.url.startswith(base+"/notes/") or req.url.startswith(SITE+"/notes/"):
                # The archive's hash routes require the real destination code.
                if req.url.startswith(base+"/"):
                    route.continue_()
                else:
                    route.fulfill(status=200, content_type="text/html", body="<title>Navigation probe</title>")
            else:
                route.fulfill(status=200, content_type="text/html", headers={"X-Frame-Options": "DENY"}, body="<title>Navigation probe</title>")
        elif req.url.startswith(base+"/"):
            route.continue_()
        else:
            route.abort()
    context.route("**/*", route_handler)
    page = context.new_page()
    rows = []
    def load(url):
        state["loading"] = True
        page.goto(url, wait_until="domcontentloaded", timeout=25000)
        page.wait_for_timeout(120)
        state["loading"] = False
    def comparable(url):
        return url.replace(SITE+"/", base+"/", 1) if url.startswith(SITE+"/") else url
    def activate(locator):
        if touch:
            locator.tap(timeout=8000)
        else:
            locator.click(timeout=8000)
    def reveal(locator, path):
        # Reveal page-specific UI via the actual user controls before opening
        # nested disclosures. Never force a click or remove hidden/inert CSS.
        if path == "roadmapping-as-a-decision-interface/index.html":
            cluster = locator.evaluate("a=>a.closest('.cluster-view')?.dataset.cluster||null")
            if cluster and not locator.is_visible():
                activate(page.locator("label[for='milestone-"+cluster+"']"))
            if locator.evaluate("a=>!!a.closest('#automatic-offers-work')") and not page.locator("#automatic-offers-work").is_visible():
                activate(page.locator("a[href='#automatic-offers-work']").first)
        if path == "splice/rooted-layered-dag/index.html":
            panel = locator.evaluate("a=>a.closest('.panel')?.id||null")
            if panel and not page.locator("#"+panel).is_visible():
                control=page.locator("button[aria-controls="+json.dumps(panel)+"]").first
                if control.count():
                    activate(control)
        if path == "writing-that-demonstrates-itself/index.html":
            view=locator.evaluate("a=>a.closest('.view')?.id||null")
            if view and not page.locator("#"+view).is_visible():
                control=page.locator("button[data-mode="+json.dumps(view)+"]").first
                if control.count():
                    activate(control)
        # Native dialog buttons need to open the parent before its details.
        dialog_id=locator.evaluate("a=>a.closest('dialog,[role=dialog]')?.id||null")
        if dialog_id and not page.locator("#"+dialog_id).is_visible():
            control=page.locator("[aria-controls="+json.dumps(dialog_id)+"]").first
            if control.count() and control.is_visible():
                activate(control)
        # Native disclosure panels are part of the readable article, not hidden
        # dead markup. Open their summaries via the same trusted activation.
        if locator.is_visible():
            return
        ids = locator.evaluate("""a => {
            const out=[];
            for(let el=a.parentElement; el; el=el.parentElement){
                if(el.tagName==='DETAILS'&&!el.open){
                    out.unshift([...document.querySelectorAll('details')].indexOf(el));
                }
            }
            return out;
        }""")
        for idx in ids:
            summary=page.locator("details").nth(idx).locator(":scope > summary")
            if not summary.is_visible():
                break
            activate(summary)
    try:
        for path, url in sources(selected):
            source = base+url
            try:
                load(source)
                links = page.locator("a[href]").evaluate_all("""els => els.map((a,i)=>({
                    index:i, href:a.getAttribute('href'), resolved:a.href, target:a.target,
                    download:a.hasAttribute('download'), keyboardOnly:a.matches('.skip,.skip-link,[class*="skip-to"]'), label:(a.innerText||a.getAttribute('aria-label')||'').trim().slice(0,120),
                    visible:!!(a.offsetWidth||a.offsetHeight||a.getClientRects().length)&&
                        getComputedStyle(a).visibility!=='hidden'&&!a.closest('[inert]')
                }))""")
            except Exception as exc:
                rows.append({"page":path,"result":"source-error","error":str(exc)[:500]})
                continue
            for link in links:
                row = dict(link, page=path)
                rows.append(row)
                href = link["href"] or ""
                if not href or href=="#" or urlsplit(link["resolved"]).scheme not in ("http","https"):
                    row["result"]="non-navigation"
                    continue
                try:
                    load(source)
                    # Re-identify rather than using a stale DOM index after hydration.
                    locator = page.locator("a[href]").nth(link["index"])
                    if locator.get_attribute("href") != href:
                        raise AssertionError("link inventory changed on reload")
                    reveal(locator, path)
                    if locator.get_attribute("href") != href:
                        raise AssertionError("link changed after opening its parent")
                    if not locator.is_visible() and not link["keyboardOnly"]:
                        row["result"]="hidden-not-reached"
                        row["reason"]=locator.evaluate("""a=>{for(let e=a;e;e=e.parentElement){let s=getComputedStyle(e);if(e.hidden||e.inert||s.display==='none'||s.visibility==='hidden')return e.tagName+'#'+e.id+'.'+e.className;}return 'no rendered link box';}""")
                        if link["visible"]:
                            raise AssertionError("Initially visible link disappeared")
                        continue
                    expected = comparable(link["resolved"])
                    if link["keyboardOnly"]:
                        locator.focus()
                        assert locator.evaluate("a=>a===document.activeElement"), "skip link cannot receive keyboard focus"
                        locator.press("Enter", timeout=8000)
                        page.wait_for_url(lambda u: comparable(u)==expected, timeout=8000)
                    elif link["download"]:
                        with page.expect_download(timeout=8000) as download:
                            activate(locator)
                        row["result"]="download-activated"
                        row["filename"]=download.value.suggested_filename
                        continue
                    elif link["target"]=="_blank":
                        # Arm the event before activation; a noopener popup can
                        # appear after the tap has completed, especially WebKit.
                        with context.expect_page(timeout=8000) as opened:
                            activate(locator)
                        popup=opened.value
                        popup.wait_for_url(lambda u: comparable(u)==expected, timeout=8000)
                    else:
                        activate(locator)
                        page.wait_for_url(lambda u: comparable(u)==expected, timeout=8000)
                    observed = [p.url for p in context.pages if p!=page] if link["target"]=="_blank" else [page.url]
                    if any(comparable(v)==expected for v in observed):
                        row["result"]="keyboard-activated" if link["keyboardOnly"] else "activated"
                        # Follow an archive hash on the local copy even when an
                        # article uses a canonical absolute production URL.
                        if expected.startswith(base+"/notes/") and "#note-" in expected:
                            if not page.url.startswith(base+"/notes/"):
                                load(expected)
                            page.locator("#dialog[open]").wait_for(timeout=10000)
                            assert page.evaluate("location.hash") == "#"+urlsplit(expected).fragment
                    elif href.startswith("#"):
                        row["result"]="fragment-review"
                    else:
                        row["result"]="activation-failed"
                    row["observed"]=observed[:8]
                except Exception as exc:
                    row["result"]="activation-failed"
                    row["error"]=str(exc)[:600]
                finally:
                    for popup in context.pages:
                        if popup!=page:
                            popup.close()
                    if page.is_closed():
                        page=context.new_page()
            print(mode, path, len(links), "links", flush=True)
    finally:
        context.close()
        browser.close()
    return rows

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--browser", choices=("chromium","webkit","firefox"), required=True)
    parser.add_argument("--mode", choices=("desktop","touch"))
    parser.add_argument("--publication-base", default="", help="Prove a content-local change; otherwise run the full site regression.")
    args=parser.parse_args()
    from publication_scope import publication_pages
    selected = publication_pages(args.publication_base)
    print("BROWSER AUDIT SCOPE:", selected if selected is not None else "FULL SITE", flush=True)
    server=ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=str(ROOT)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    base=f"http://127.0.0.1:{server.server_port}"
    results={}
    try:
        with sync_playwright() as pw:
            engine=getattr(pw,args.browser)
            modes = (args.mode,) if args.mode else (("desktop",) if args.browser=="firefox" else ("desktop","touch"))
            if args.browser=="firefox" and "touch" in modes:
                parser.error("Use desktop mode for Firefox; Playwright does not support Firefox mobile emulation.")
            for mode in modes:
                results[mode]=run(engine,mode,base,selected)
    finally:
        server.shutdown()
        Path("site-link-navigation.json").write_text(json.dumps(results,indent=2,ensure_ascii=False),encoding="utf-8")
    from collections import Counter
    failed=False
    for mode, rows in results.items():
        print(mode, dict(Counter(r["result"] for r in rows)))
        for row in rows:
            if row["result"]=="hidden-not-reached":
                print("UNEXERCISED", mode, row["page"], row.get("href"), row.get("reason"))
        for row in rows:
            if row["result"] in ("activation-failed","source-error","fragment-review"):
                print("REVIEW",mode,row["page"],row.get("href"),row["result"],row.get("error",row.get("observed","")))
            if row["result"] in ("activation-failed","source-error","fragment-review"):
                failed=True
    return failed

if __name__=="__main__":
    raise SystemExit(main())
