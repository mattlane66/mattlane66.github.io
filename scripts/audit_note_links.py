#!/usr/bin/env python3
"""Inventory published site anchors; distinguish local errors from remote uncertainty."""
import argparse
import concurrent.futures
import json
from collections import defaultdict, Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urldefrag, unquote
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://mattlane66.github.io"
PROJECTS = ("/planning-skills-for-agents-and-humans/",)

class Links(HTMLParser):
    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.links, self.ids = [], set()
        self.feed(path.read_text(encoding="utf-8"))
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "a":
            if a.get("name"):
                self.ids.add(a["name"])
            if "href" in a:
                self.links.append({"href": a["href"] or "", "target": a.get("target", ""), "download": "download" in a, "line": self.getpos()[0]})

def remote(url):
    # GET a small range (HEAD frequently receives different treatment from browsers).
    req = Request(url, headers={"User-Agent": "NotesLinkAudit/1.0", "Range": "bytes=0-2047"})
    try:
        with urlopen(req, timeout=12) as res:
            return {"status": res.status, "final_url": res.geturl(), "result": "reachable" if 200 <= res.status < 400 else "unverified"}
    except HTTPError as err:
        return {"status": err.code, "final_url": err.geturl(), "result": "missing" if err.code in (404, 410) else "unverified"}
    except Exception as err:
        return {"result": "unverified", "error": str(err)[:300]}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--external", action="store_true")
    parser.add_argument("--site", action="store_true", help="Include articles, homepage, case studies and tools")
    parser.add_argument("--output", default="note-link-audit.json")
    args = parser.parse_args()
    pages = [ROOT / "notes/index.html", *sorted((ROOT / "notes/n").glob("*/index.html"))]
    if args.site:
        pages = sorted(p for p in ROOT.rglob("*.html") if not
                       any(part.startswith(".") for part in p.relative_to(ROOT).parts)
                       and not p.relative_to(ROOT).as_posix().startswith(("notes/custom/", "publication-preview/"))
                       and not (p.parent == ROOT and p.name.startswith("google")))
    parsed = {p: Links(p) for p in pages}
    links, errors, remote_refs, fragment_checks = [], [], defaultdict(list), []
    for path, doc in parsed.items():
        relative = path.relative_to(ROOT).as_posix()
        base = SITE + "/" + relative.removesuffix("index.html")
        for a in doc.links:
            href = a["href"].strip()
            url = urljoin(base, href)
            row = dict(a, page=relative, url=url)
            links.append(row)
            u = urlsplit(url)
            if not href or href == "#":
                row["result"] = "placeholder"
                continue
            if u.scheme not in ("http", "https"):
                row["result"] = "non-http"
                continue
            if u.netloc == urlsplit(SITE).netloc and not u.path.startswith(PROJECTS):
                target = ROOT / unquote(u.path).lstrip("/")
                if target.is_dir() or u.path.endswith("/"):
                    target = target / "index.html"
                if not target.is_file():
                    row["result"] = "missing-local"
                    errors.append(row)
                else:
                    row["result"] = "local-exists"
                    if u.fragment and target.suffix == ".html":
                        target_doc = parsed.get(target)
                        if target_doc is None:
                            target_doc = Links(target)
                            parsed_ids = target_doc.ids
                        else:
                            parsed_ids = target_doc.ids
                        fragment = unquote(u.fragment)
                        if fragment not in parsed_ids:
                            # Archive hash routes and interactive JS-generated IDs
                            # are not necessarily represented in static HTML.
                            fragment_checks.append(row)
            else:
                row["result"] = "remote"
                remote_refs[urldefrag(url)[0]].append({"page": relative, "line": a["line"]})
    external = {}
    if args.external:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            for url, result in zip(remote_refs, pool.map(remote, remote_refs)):
                external[url] = dict(result, sources=remote_refs[url])
    else:
        external = {u: {"result": "not-checked", "sources": v} for u, v in remote_refs.items()}
    report = {"pages_audited": len(pages), "note_pages": sum(p.relative_to(ROOT).as_posix().startswith("notes/n/") for p in pages), "article_pages": sum(p.relative_to(ROOT).as_posix().startswith("articles/") for p in pages), "anchor_occurrences": len(links), "local_counts": dict(Counter(x["result"] for x in links)),
              "external_counts": dict(Counter(x["result"] for x in external.values())), "local_errors": errors,
              "fragments_requiring_runtime_review": fragment_checks, "external": external, "links": links}
    Path(args.output).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("pages_audited", "note_pages", "article_pages", "anchor_occurrences", "local_counts", "external_counts")}, indent=2))
    for row in errors:
        print("MISSING LOCAL", row["page"], row["href"])
    for url, result in external.items():
        if result["result"] != "reachable":
            print(result["result"].upper(), result.get("status", ""), url, "FROM", ", ".join(sorted({s["page"] for s in result["sources"]})))
    print("Fragments requiring runtime review:", len(fragment_checks))
    for row in fragment_checks:
        print("FRAGMENT REVIEW", row["page"], row["href"])
    return bool(errors)

if __name__ == "__main__":
    raise SystemExit(main())
