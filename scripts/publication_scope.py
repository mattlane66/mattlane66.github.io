#!/usr/bin/env python3
"""Prove a publication is content-local before narrowing the expensive browser matrix.

Never infer scope from a PR title, label, author or path list alone. Reconstruct
the shared generated pages from the *base* shells using the candidate data.
Anything ambiguous, deleted, broadly changed or not reproducible stays full.
"""
from pathlib import Path
import re
import json
import argparse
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


ARTICLE = re.compile(r"articles/([a-z0-9_-]+)/index\.html")
ARTICLE_CARD = re.compile(
    r'<a class="article-card(?: compact| dense)*" data-series="[a-z0-9_-]+" '
    r'href="\./articles/([a-z0-9_-]+)/"><span>[^<>\n]+</span>'
    r'<strong>[^<>\n]+</strong><p>[^<>\n]+</p><em>Read the full article →</em></a>\n'
)
ARTICLE_PANEL = '<div class="articles-panel">\n'
PANEL_END = '\n</div></div>'


def strip_article_cards(home, slugs):
    """Only plain-text cards inside the exact existing article panel may differ."""
    if home.count(ARTICLE_PANEL) != 1:
        raise ValueError("unrecognized article panel")
    before, remainder = home.split(ARTICLE_PANEL, 1)
    panel, after = remainder.split(PANEL_END, 1)
    # Include the last newline in the panel for line-oriented matching.
    seen = set()
    def strip(match):
        slug = match.group(1)
        if slug not in slugs:
            return match.group(0)
        if slug in seen:
            raise ValueError("duplicate changed article card")
        seen.add(slug)
        return ""
    return before + ARTICLE_PANEL + ARTICLE_CARD.sub(strip, panel + "\n").removesuffix("\n") + PANEL_END + after, seen


def strip_sitemap(text, pages):
    """Strip only exact, local URL entries for affected pages."""
    routes = {p.removesuffix("index.html") for p in pages}
    seen = set()
    lines = []
    pattern = re.compile(r'  <url><loc>https://mattlane66\.github\.io/([^<]*)</loc>(?:<lastmod>\d{4}-\d{2}-\d{2}</lastmod>)?</url>\n')
    for line in text.splitlines(keepends=True):
        match = pattern.fullmatch(line)
        if match and match.group(1) in routes:
            if match.group(1) in seen:
                raise ValueError("duplicate changed sitemap route")
            seen.add(match.group(1))
        else:
            lines.append(line)
    return "".join(lines), seen


def article_publication_pages(base, root, paths):
    articles = {p for p in paths if ARTICLE.fullmatch(p)}
    if not articles or len(articles) > MAX_NOTE_PAGES:
        return None
    if paths - articles - {"index.html", "sitemap.xml"}:
        return None
    slugs = {ARTICLE.fullmatch(p).group(1) for p in articles}
    # A new article must appear in both the homepage and sitemap. Existing
    # article metadata may change, but its card/URL must not disappear.
    existing = set(git(root, "ls-tree", "-r", "--name-only", base, "--", "articles").decode().splitlines())
    added = {ARTICLE.fullmatch(p).group(1) for p in articles - existing}
    before_home, before_cards = strip_article_cards(git(root, "show", f"{base}:index.html").decode(), slugs)
    before_map, before_urls = strip_sitemap(git(root, "show", f"{base}:sitemap.xml").decode(), articles)
    for home in (git(root, "show", "HEAD:index.html").decode(), (root / "index.html").read_text(encoding="utf-8")):
        after_home, after_cards = strip_article_cards(home, slugs)
        if after_home != before_home or not (before_cards | added) <= after_cards:
            return None
    for sitemap in (git(root, "show", "HEAD:sitemap.xml").decode(), (root / "sitemap.xml").read_text(encoding="utf-8")):
        after_map, after_urls = strip_sitemap(sitemap, articles)
        if after_map != before_map or not (before_urls | {"articles/" + slug + "/" for slug in added}) <= after_urls:
            return None
    return ["index.html", *sorted(articles)]


def scope_kind(pages):
    if pages is None:
        return "full"
    return "article" if any(ARTICLE.fullmatch(p) for p in pages) else "note"


def archive_matrix(kind):
    shards = 4 if kind == "full" else 1
    return {"include": [{"browser": b, "shard": i, "shards": shards}
                        for b in ("chromium", "webkit", "firefox") for i in range(shards)]}


def publication_pages(base, root=ROOT):
    """Return exact scoped source pages, or None for the full regression suite."""
    try:
        if not re.fullmatch(r"[a-f0-9]{40}", base or "") or base == "0" * 40:
            return None
        git(root, "merge-base", "--is-ancestor", base, "HEAD")
        paths = changed_paths(root, base)
        if not paths or not all((allowed(p) or ARTICLE.fullmatch(p)) and (root / p).is_file()
                                and not (root / p).is_symlink() for p in paths):
            return None
        if any(ARTICLE.fullmatch(p) for p in paths):
            return article_publication_pages(base, root, paths)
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
        # A sitemap edit may only affect routes already in the selected set.
        before_map, before_urls = strip_sitemap(git(root, "show", f"{base}:sitemap.xml").decode(), pages)
        for sitemap in (git(root, "show", "HEAD:sitemap.xml").decode(), (root / "sitemap.xml").read_text(encoding="utf-8")):
            after_map, after_urls = strip_sitemap(sitemap, pages)
            if before_map != after_map or not before_urls <= after_urls:
                return None
        return ["index.html", *sorted(pages)]
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, SystemExit) as exc:
        print("Scope could not be established; running full suite:", exc, flush=True)
        return None

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="")
    parser.add_argument("--github-output", type=Path)
    args = parser.parse_args()
    pages = publication_pages(args.base)
    kind = scope_kind(pages)
    print("PUBLICATION SCOPE:", kind, pages, flush=True)
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as out:
            print("kind=" + kind, file=out)
            print("archive_matrix=" + json.dumps(archive_matrix(kind), separators=(",", ":")), file=out)
