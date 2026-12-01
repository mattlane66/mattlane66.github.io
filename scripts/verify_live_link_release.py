#!/usr/bin/env python3
"""Check that the actual public site is serving the merge's static files.

Do not mistake successful deployment metadata or a mocked response for live
publication. Retry while the CDN/Pages deployment is converging, then fail
with a list of any mismatches.
"""
import argparse
import concurrent.futures
import hashlib
import subprocess
import time
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://mattlane66.github.io"
FILES = (
    "index.html",
    "notes/index.html",
    "notes/n/designing-for-understanding/index.html",
    "notes/n/pathfinding-fit-check-82452179/index.html",
    "assets/explanatory-design-meta-prompt.md",
    "articles/a-portfolio-of-competing-bets/index.html",
    "roadmapping-as-a-decision-interface/index.html",
    "writing-that-demonstrates-itself/index.html",
    "sitemap.xml",
)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def verify(path, expected, revision):
    url = SITE + "/" + path.removesuffix("index.html") + "?verify=" + revision
    try:
        req = Request(url, headers={"User-Agent": "PublicSiteLinkVerification/1.0", "Cache-Control": "no-cache"})
        with urlopen(req, timeout=20) as res:
            actual = digest(res.read())
            if res.status != 200 or actual != expected:
                return path, f"HTTP {res.status}, content differs from merged revision"
        return path, None
    except Exception as exc:
        return path, str(exc)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--revision", required=True)
    p.add_argument("--attempts", type=int, default=25)
    p.add_argument("--base", default="")
    args = p.parse_args()
    files = set(FILES)
    if args.base and args.base != "0" * 40:
        # Verify the actual newly published files, not just older examples.
        changed = subprocess.check_output(["git", "diff", "--name-only", "--no-renames", "-z", args.base, args.revision], cwd=ROOT).decode().split("\0")
        for path in changed:
            if ((path.startswith("notes/n/") and path.endswith("/index.html"))
                    or (path.startswith("articles/") and path.endswith("/index.html"))
                    or (path.startswith("assets/") and path.endswith(".md"))):
                if (ROOT / path).is_file():
                    files.add(path)
    files = sorted(files)
    expected = {path: digest((ROOT/path).read_bytes()) for path in files}
    for attempt in range(args.attempts):
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            outcomes = list(pool.map(lambda p: verify(p, expected[p], args.revision), files))
        errors = [(p,e) for p,e in outcomes if e]
        if not errors:
            print("LIVE: all", len(files), "representative and changed public files match the checked-out revision", flush=True)
            return 0
        print("Attempt", attempt+1, errors, flush=True)
        if attempt+1 < args.attempts:
            time.sleep(20)
    return 1

if __name__ == "__main__":
    raise SystemExit(main())
