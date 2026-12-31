#!/usr/bin/env python3
"""Deterministic, source-only Notes build and deployment receipt.

Builds from Git objects, never from an agent's working copy. Uses existing
renderers in an isolated directory. A source-only fast lane is proved from the
actual diff, not labels or PR titles; any other change uses the full lane.
"""
from __future__ import annotations
import argparse
import concurrent.futures
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit, urldefrag
from audit_note_links import Links, remote, PROJECTS
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
ENTRY = re.compile(r"notes/entries/([a-z0-9][a-z0-9_-]{0,127})\.json")
FIELDS = {"id", "date", "title", "body", "category", "related_note_ids"}
CATEGORIES = {"AI & future work", "Products & systems", "Judgment & knowledge",
              "Writing & craft", "Life & learning", "Society & institutions"}
SITE = "https://mattlane66.github.io"
ANCHORS = {"index.html", "notes/index.html", "notes/direct-notes.json", "sitemap.xml"}

def git(*args, root=ROOT):
    return subprocess.check_output(["git", "-C", str(root), *args])

def classify(base, head, root=ROOT):
    if not base or not head or base == "0" * 40:
        return "full"
    try:
        raw = git("diff", "--name-status", "--no-renames", "-z", base, head, root=root)
        words = raw.decode().strip("\0").split("\0")
        changes = list(zip(words[::2], words[1::2]))
    except (OSError, subprocess.CalledProcessError, UnicodeError) as error:
        raise ValueError("Cannot compare publication revisions safely") from error
    # This invariant applies before choosing a lane. The full lane must not
    # interpret a renamed entry's old public URL as an authorized removal.
    for status, path in changes:
        if not path.startswith("notes/entries/"):
            continue
        if status not in ("A", "M") or not ENTRY.fullmatch(path):
            raise ValueError(f"Unsupported entry change: {status} {path}")
        if status == "M":
            # Only the build job installs the renderer. Live verification
            # must run on the standard library alone.
            from generate_note_pages import note_slug
            prior = json.loads(git("show", f"{base}:{path}", root=root),
                               object_pairs_hook=unique_object)
            current = json.loads(git("show", f"{head}:{path}", root=root),
                                 object_pairs_hook=unique_object)
            if (prior["id"], note_slug(prior)) != (current["id"], note_slug(current)):
                raise ValueError(f"Editing this entry would change its canonical URL: {path}")
    if changes and all(status in ("A", "M") and ENTRY.fullmatch(path) for status, path in changes):
        return "note"
    return "full"

def unique_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON key {key!r}")
        out[key] = value
    return out

def read_entry(path):
    if not path.is_file() or path.is_symlink() or not ENTRY.fullmatch("notes/entries/" + path.name):
        raise ValueError(f"Invalid entry path: {path.name}")
    note = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    if not isinstance(note, dict) or not FIELDS <= note.keys() or note.keys() - FIELDS - {"permalink"}:
        raise ValueError(f"{path.name}: expected plain Note fields only")
    if note["id"] != path.stem:
        raise ValueError(f"{path.name}: filename must match stable id")
    for field in ("id", "date", "title", "body", "category"):
        if not isinstance(note[field], str) or not note[field].strip():
            raise ValueError(f"{path.name}: invalid {field}")
    if date.fromisoformat(note["date"]).isoformat() != note["date"]:
        raise ValueError(f"{path.name}: invalid date")
    if note["category"] not in CATEGORIES:
        raise ValueError(f"{path.name}: invalid category")
    if "permalink" in note and (not isinstance(note["permalink"], str) or
            not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,127}", note["permalink"])):
        raise ValueError(f"{path.name}: invalid permalink")
    links = note["related_note_ids"]
    if (not isinstance(links, list) or len(links) > 3 or
            any(not isinstance(x, str) or not x for x in links) or
            len(set(links)) != len(links) or note["id"] in links):
        raise ValueError(f"{path.name}: invalid reviewed links")
    return note

def prepare(root):
    """Materialize canonical legacy direct notes + per-note source files."""
    directory = root / "notes/entries"
    if not directory.exists():
        return
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Invalid entries directory")
    primary = root / "notes/direct-notes.json"
    notes = json.loads(primary.read_text(encoding="utf-8"))
    archive = (root / "notes/index.html").read_text(encoding="utf-8")
    match = re.search(r"let NOTES=(\[.*?\]);(?=\s*(?:const CATEGORY_KEYS=|const CATS=))", archive, re.S)
    if not match:
        raise ValueError("Unable to identify embedded legacy Notes")
    legacy = {str(n["id"]) for n in json.loads(match.group(1))}
    ids = {str(n["id"]) for n in notes} | legacy
    incoming = []
    for file in sorted(directory.iterdir()):
        note = read_entry(file)
        if note["id"] in ids:
            raise ValueError(f"Note ID collides with legacy or another entry: {note['id']}")
        ids.add(note["id"])
        incoming.append(note)
    if incoming:
        primary.write_text(json.dumps(notes + incoming, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Materialized {len(incoming)} individual Note entries", flush=True)

def snapshot(ref, dest):
    dest.mkdir(parents=True)
    with tempfile.TemporaryFile() as f:
        subprocess.run(["git", "-C", str(ROOT), "archive", "--format=tar", ref], stdout=f, check=True)
        f.seek(0)
        with tarfile.open(fileobj=f) as archive:
            archive.extractall(dest, filter="data")

def run(root, script, *args):
    subprocess.run([sys.executable, "scripts/" + script, *args], cwd=root, check=True)

def render(root, validate):
    prepare(root)
    if validate:
        for script in ("validate_notes.py", "test_note_rendering.py", "test_article_rendering.py"):
            run(root, script)
    run(root, "generate_note_pages.py")
    if validate:
        for script in ("test_related_notes.py", "check_site_consistency.py", "check_site.py",
                       "test_custom_note_links.py"):
            run(root, script)
        with tempfile.TemporaryDirectory() as tmp:
            run(root, "audit_note_links.py", "--site", "--output", str(Path(tmp)/"links.json"))
    # GitHub's Pages artifact does not deploy workflow metadata. Keep all public
    # tracked assets, including canonical aggregate JSON used by the Notes UI.
    for path in (root / ".github", root / "notes/entries"):
        if path.exists():
            shutil.rmtree(path)
    for path in root.rglob("__pycache__"):
        shutil.rmtree(path)

def hashes(root):
    out = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink: {path}")
        if path.is_file() and not any(x.startswith(".") for x in path.relative_to(root).parts):
            out[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out

def generated(path):
    return path in ANCHORS or bool(re.fullmatch(r"notes/n/[a-z0-9_-]+/index\.html", path))

def external_links(root, pages):
    urls = set()
    for path in pages:
        for link in Links(root / path).links:
            url = urldefrag(urljoin(SITE + "/" + path.removesuffix("index.html"), link["href"]))[0]
            u = urlsplit(url)
            if u.scheme in ("http", "https") and (u.netloc != urlsplit(SITE).netloc or u.path.startswith(PROJECTS)):
                urls.add(url)
    return urls

def build(base, head, output, require_note=False, private_preview=False):
    if private_preview and not require_note:
        raise ValueError("Private previews require --require-note")
    # Receipts identify immutable revisions even when local callers pass refs.
    head = git("rev-parse", "--verify", f"{head}^{{commit}}").decode().strip()
    if base and base != "0" * 40:
        base = git("rev-parse", "--verify", f"{base}^{{commit}}").decode().strip()
    mode = classify(base, head)
    if require_note and mode != "note":
        raise ValueError("Fast lane requires exclusively plain Note entry changes")
    if output.exists():
        raise ValueError("Output directory must not exist")
    output.mkdir(parents=True)
    site = output / "site"
    snapshot(head, site)
    render(site, True)
    after = hashes(site)
    prior_remote = set()
    if base and base != "0" * 40:
        with tempfile.TemporaryDirectory() as temp:
            old = Path(temp) / "site"
            snapshot(base, old)
            render(old, False)
            before = hashes(old)
            if mode == "note":
                prior_remote = external_links(old, [p for p in before if p.endswith(".html") and before[p] != after.get(p)])
    else:
        before = {}
    changed = sorted(k for k, value in after.items() if before.get(k) != value)
    removed = sorted(set(before) - set(after))
    if mode == "note" and (removed or not changed or any(not generated(path) for path in changed)):
        raise ValueError(f"Non-content output changes: {changed}; removed: {removed}")
    pages = sorted(p for p in changed if p.startswith("notes/n/") and p.endswith("/index.html"))
    if mode == "note" and not pages:
        # Edits to source metadata may still produce no detail change; reject
        # unexpected no-op submissions instead of pretending publication.
        raise ValueError("No changed public Note page")
    external_results = {}
    # Do not send unpublished URLs to their destinations before review.
    # CI and deployment always run the normal remote audit.
    if mode == "note" and not private_preview:
        introduced = sorted(external_links(site, [p for p in changed if p.endswith(".html")]) - prior_remote)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            external_results = dict(zip(introduced, pool.map(remote, introduced)))
        print("New external link audit:", json.dumps(external_results), flush=True)
        if any(result["result"] == "missing" for result in external_results.values()):
            raise ValueError("New Note introduces a missing external destination")
    manifest = {"private_preview": private_preview,
                "tree": git("rev-parse", f"{head}^{{tree}}").decode().strip(),
                "external_links": external_results, "revision": head, "base": base, "mode": mode, "changed": changed,
                "removed": removed, "pages": pages,
                "hashes": {p: after[p] for p in sorted(set(changed) | (ANCHORS & after.keys()))}}
    check_receipt(manifest, private=private_preview)
    if require_note:
        identity = preview_identity(manifest)
        if private_preview:
            print(f"Note-Preview: {identity}", flush=True)
        else:
            # Required static-health builds the PR head, not a merge ref.
            # Do not trust the PR description, label or an old job artifact.
            lines = git("log", "-1", "--format=%(trailers:key=Note-Preview,valueonly)", head)
            if lines.decode().strip().splitlines() != [identity]:
                raise ValueError("Missing or stale Note-Preview trailer; rebuild privately")
    (output / "receipt.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Built {mode} candidate: {len(changed)} changed files, {len(pages)} Note pages", flush=True)

def check_receipt(data, *, private=False):
    values = data.get("hashes")
    if (data.get("private_preview") is not private or
            data.get("mode") not in ("note", "full") or
            not re.fullmatch(r"[0-9a-f]{40}", data.get("revision", "")) or
            not re.fullmatch(r"[0-9a-f]{40}", data.get("tree", "")) or
            not isinstance(values, dict) or not ANCHORS <= values.keys() or
            not all(re.fullmatch(r"[0-9a-f]{64}", value) for value in values.values()) or
            not isinstance(data.get("changed"), list) or
            not isinstance(data.get("removed"), list) or
            not isinstance(data.get("pages"), list) or
            not set(data["changed"] + data["pages"]) <= values.keys()):
        raise ValueError("Wrong or incomplete publication receipt")
    if data["mode"] == "note" and (not data["pages"] or data["removed"]):
        raise ValueError("Invalid Note receipt")

def preview_identity(data):
    """Pin the complete source tree and rendered result, not the commit message.
    A match proves identity, never consent. The author approves privately.
    """
    keys = ("base", "tree", "mode", "changed", "removed", "pages", "hashes")
    payload = json.dumps({k: data[k] for k in keys}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()

def verify(receipt, attempts=18):
    data = json.loads(receipt.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    check_receipt(data)
    def check(pair):
        path, expected = pair
        url = SITE + "/" + path.removesuffix("index.html") + "?verify=" + data["revision"]
        try:
            with urlopen(Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "NoteReleaseVerification/1.0"}), timeout=20) as response:
                actual = hashlib.sha256(response.read()).hexdigest()
                return None if response.status == 200 and actual == expected else path
        except Exception:
            return path
    def check_removed(path):
        url = SITE + "/" + path.removesuffix("index.html") + "?verify=" + data["revision"]
        try:
            with urlopen(Request(url, headers={"Cache-Control": "no-cache"}), timeout=20):
                return path
        except HTTPError as error:
            return None if error.code in (404, 410) else path
        except Exception:
            return path
    for i in range(attempts):
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            errors = [p for p in pool.map(check, data["hashes"].items()) if p]
            errors += [p for p in pool.map(check_removed, data["removed"]) if p]
        if not errors:
            print("LIVE: public output matches", data["revision"], flush=True)
            return
        print(f"Attempt {i+1}: {errors}", flush=True)
        if i + 1 < attempts:
            time.sleep(15)
    raise RuntimeError("Live site does not match the deployment receipt")

def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    scope = sub.add_parser("classify")
    scope.add_argument("--base", default="")
    scope.add_argument("--head", required=True)
    scope.add_argument("--github-output", type=Path)
    prep = sub.add_parser("prepare")
    prep.add_argument("--root", type=Path, default=ROOT)
    candidate = sub.add_parser("build")
    candidate.add_argument("--base", default="")
    candidate.add_argument("--head", required=True)
    candidate.add_argument("--output", required=True, type=Path)
    candidate.add_argument("--require-note", action="store_true",
                           help="Require a plain Note and matching Note-Preview trailer unless previewing")
    candidate.add_argument("--private-preview", action="store_true")
    live = sub.add_parser("verify")
    live.add_argument("--receipt", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "classify":
        mode = classify(args.base, args.head)
        print(mode)
        if args.github_output:
            with args.github_output.open("a") as f:
                print("kind=" + mode, file=f)
    elif args.command == "prepare":
        prepare(args.root)
    elif args.command == "build":
        build(args.base, args.head, args.output.resolve(), args.require_note, args.private_preview)
    else:
        verify(args.receipt)

if __name__ == "__main__":
    main()
