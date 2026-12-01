#!/usr/bin/env python3
"""Prove a publication is note-local before narrowing the expensive browser matrix.

Never infer scope from a PR title, label, author or path list alone. Reconstruct
the shared generated pages from the *base* shells using the candidate data.
Anything ambiguous, deleted, broadly changed or not reproducible stays full.
"""
from pathlib import Path
import re
import subprocess
import tempfile

from generate_note_pages import ROOT, sync_archive_and_home

SHARED = ("index.html", "notes/index.html")
DATA = ("notes/direct-notes.json", "notes/removed-note-ids.json")
MAX_NOTE_PAGES = 20


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def allowed(path):
    return (path in (*SHARED, *DATA, "sitemap.xml")
            or re.fullmatch(r"notes/n/[a-z0-9_-]+/index\.html", path)
            or re.fullmatch(r"assets/[a-zA-Z0-9_.-]+\.md", path))


def shared_is_generated(root, base_files, head_files):
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        for path, content in base_files.items():
            dest = scratch / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
        sync_archive_and_home(scratch, root / DATA[0], root / DATA[1])
        for path in SHARED:
            expected = (scratch / path).read_bytes()
            # Before preview generation, a branch may still carry the base
            # derived pages. After generation the working copy must match.
            if head_files[path] not in (base_files[path], expected):
                return False
            if (root / path).read_bytes() != expected:
                return False
    return True


def changed_paths(root, base):
    raw = git(root, "diff", "--name-only", "--no-renames", "-z", base, "--")
    extra = git(root, "ls-files", "--others", "--exclude-standard", "-z")
    committed = git(root, "diff", "--name-only", "--no-renames", "-z", base, "HEAD")
    return set(filter(None, (raw + extra + committed).decode().split("\0")))


def publication_pages(base, root=ROOT):
    """Return exact scoped source pages, or None for the full regression suite."""
    try:
        if not re.fullmatch(r"[a-f0-9]{40}", base or "") or base == "0" * 40:
            return None
        git(root, "merge-base", "--is-ancestor", base, "HEAD")
        paths = changed_paths(root, base)
        if not paths or not all(allowed(p) and (root / p).is_file()
                                and not (root / p).is_symlink() for p in paths):
            return None
        # A note-data edit or a local note page change is required. An
        # arbitrary homepage-only or asset-only edit is not a note release.
        if not (paths.intersection(DATA) or any(p.startswith("notes/n/") for p in paths)):
            return None
        before = {p: git(root, "show", f"{base}:{p}") for p in SHARED}
        committed = {p: git(root, "show", f"HEAD:{p}") for p in SHARED}
        if not shared_is_generated(root, before, committed):
            return None
        pages = {p for p in paths if p.startswith("notes/n/")}
        # Include every Note that references a changed downloadable Markdown
        # asset, even if its own generated HTML did not change.
        downloads = {Path(p).name for p in paths if p.startswith("assets/")}
        if downloads:
            for page in (root / "notes/n").glob("*/index.html"):
                if any(name in page.read_text(encoding="utf-8") for name in downloads):
                    pages.add(page.relative_to(root).as_posix())
        if not pages or len(pages) > MAX_NOTE_PAGES:
            return None
        return ["index.html", *sorted(pages)]
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, SystemExit) as exc:
        print("Scope could not be established; running full suite:", exc, flush=True)
        return None
