#!/usr/bin/env python3
"""Regression tests for the conservative publication scope."""
import json
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest

from generate_note_pages import sync_archive_and_home
from article_order import sort_full_articles
from content_release import classify as release_kind
from publication_scope import allowed, publication_pages, shared_is_generated, scope_kind, archive_matrix

HOME = '<div class="notes-panel"><div class="notes-actions"><a href="./notes/">Browse all 0 Notes →</a></div></div>'
ARCHIVE = '''<span id="resultCount">0</span><section class="grid" id="grid" aria-live="polite"></section>
<script>
let NOTES=[];const CATEGORY_KEYS={};
const DIRECT_NOTES_FALLBACK=[];
const FAVORITE_NOTE_IDS=new Set([]);
</script>'''


class ScopeTests(unittest.TestCase):
    def test_live_verifier_without_build_dependencies(self):
        # The verification job runs in fresh Python, before any pip installs.
        cli = Path(__file__).resolve().with_name("content_release.py")
        result = subprocess.run([sys.executable, "-S", str(cli), "verify", "--help"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--receipt", result.stdout)

    def test_review_identity_and_receipt_checks(self):
        from content_release import ANCHORS, preview_identity, check_receipt
        page = "notes/n/example/index.html"
        hashes = {name: "f" * 64 for name in [*ANCHORS, page]}
        draft = {"mode": "note", "base": "b" * 40, "revision": "a" * 40, "tree": "d" * 40,
                 "pages": [page], "changed": [page], "removed": [], "hashes": hashes,
                 "private_preview": True}
        checked = {**draft, "revision": "c" * 40, "private_preview": False}
        # Adding a trailer to an identical tree is fine; source or output drift is not.
        check_receipt(checked)
        identity = preview_identity(draft)
        self.assertEqual(preview_identity(checked), identity)
        for diff in ({"mode": "full"}, {"tree": "e" * 40}, {"base": "f" * 40},
                     {"pages": []}, {"removed": ["old"]}, {"changed": []},
                     {"hashes": {**hashes, page: "0" * 64}}):
            self.assertNotEqual(preview_identity({**checked, **diff}), identity)
        for data in (draft, {**checked, "hashes": {}}, {**checked, "pages": []},
                     {**checked, "hashes": {name: hashes[name] for name in ANCHORS}}):
            with self.assertRaises(ValueError):
                check_receipt(data)

    def test_path_policy(self):
        for path in ("notes/direct-notes.json", "notes/n/new-note/index.html", "assets/download.md", "notes/index.html", "sitemap.xml"):
            self.assertTrue(allowed(path), path)
        for path in ("scripts/generate_note_pages.py", ".github/workflows/notes-link-audit.yml", "assets/site-theme.css", "assets/app.js", "articles/new/index.html", "notes/n/../index.html"):
            self.assertFalse(allowed(path), path)

    def test_shared_shell_proof(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "notes").mkdir()
            (root / "notes/direct-notes.json").write_text(json.dumps([{"id":"test-note","title":"Test","date":"2026-12-01","body":"A test note.","permalink":"test-note"}]), encoding="utf-8")
            (root / "notes/removed-note-ids.json").write_text("[]", encoding="utf-8")
            base = {"index.html": HOME.encode(), "notes/index.html": ARCHIVE.encode()}
            for path, content in base.items():
                (root / path).write_bytes(content)
            sync_archive_and_home(root, root / "notes/direct-notes.json", root / "notes/removed-note-ids.json")
            generated = {p: (root / p).read_bytes() for p in base}
            self.assertTrue(shared_is_generated(root, base, base))
            self.assertTrue(shared_is_generated(root, base, generated))
            modified = dict(generated)
            modified["notes/index.html"] += b"<script>changedNavigation()</script>"
            self.assertFalse(shared_is_generated(root, base, modified))
            (root / "index.html").write_bytes(generated["index.html"] + b"<script>changedNavigation()</script>")
            self.assertFalse(shared_is_generated(root, base, generated))


    def test_real_diff_scope_and_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", "-C", str(root), *args]).decode().strip()
            def write(path, content):
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
            git("init", "-q")
            git("config", "user.name", "Scope regression test")
            git("config", "user.email", "test@example.invalid")
            write("index.html", HOME)
            write("notes/index.html", ARCHIVE)
            write("notes/direct-notes.json", "[]")
            write("notes/removed-note-ids.json", "[]")
            write("sitemap.xml", "<urlset>\n</urlset>\n")
            sync_archive_and_home(root, root / "notes/direct-notes.json", root / "notes/removed-note-ids.json")
            git("add", ".")
            git("commit", "-qm", "base")
            base = git("rev-parse", "HEAD")
            self.assertIsNone(publication_pages(base, root))
            write("notes/direct-notes.json", json.dumps([{"id":"test-note","title":"Test","date":"2026-12-01","body":"A test note.","permalink":"test-note"}]))
            write("notes/n/test-note/index.html", '<a href="/assets/test.md" download>Download</a>')
            write("assets/test.md", "# Test")
            sync_archive_and_home(root, root / "notes/direct-notes.json", root / "notes/removed-note-ids.json")
            expected = ["index.html", "notes/n/test-note/index.html"]
            self.assertEqual(publication_pages(base, root), expected)
            git("add", ".")
            git("commit", "-qm", "note release")
            self.assertEqual(publication_pages(base, root), expected)
            self.assertIsNone(publication_pages("", root))
            self.assertIsNone(publication_pages("0" * 40, root))
            write("assets/site-theme.css", "body{}")
            self.assertIsNone(publication_pages(base, root))
            (root / "assets/site-theme.css").unlink()
            write("index.html", (root / "index.html").read_text(encoding="utf-8") + "<script>changed()</script>")
            self.assertIsNone(publication_pages(base, root))
            git("checkout", "--", "index.html")
            self.assertEqual(publication_pages(base, root), expected)
            (root / "assets/test.md").unlink()
            self.assertIsNone(publication_pages(base, root))


    def test_source_entry_permalink_across_release_lanes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", "-C", str(root), *args]).decode().strip()
            git("init", "-q")
            git("config", "user.name", "Scope regression test")
            git("config", "user.email", "test@example.invalid")
            entry = root / "notes/entries/url-regression.json"
            entry.parent.mkdir(parents=True)
            css = root / "assets/site-theme.css"
            css.parent.mkdir()
            note = {"id": "url-regression", "date": "2026-12-01",
                    "title": "Original title", "body": "Original body.",
                    "category": "Products & systems", "related_note_ids": [],
                    "permalink": "stable-url"}
            def commit(data, css_text):
                entry.write_text(json.dumps(data), encoding="utf-8")
                css.write_text(css_text, encoding="utf-8")
                git("add", ".")
                git("commit", "-qm", "fixture")
                return git("rev-parse", "HEAD")
            base = commit(note, "body{}")
            renamed = commit({**note, "permalink": "broken-url"}, "body{} /* edit */")
            with self.assertRaisesRegex(ValueError, "canonical URL"):
                release_kind(base, renamed, root=root)
            body_edit = commit({**note, "body": "Edited body."}, "body{} /* edit */")
            self.assertEqual(release_kind(base, body_edit, root=root), "full")
            title_edit = commit({**note, "title": "New title"}, "body{}")
            self.assertEqual(release_kind(base, title_edit, root=root), "note")
            note_only_rename = commit({**note, "permalink": "broken-url"}, "body{}")
            with self.assertRaisesRegex(ValueError, "canonical URL"):
                release_kind(base, note_only_rename, root=root)

    def test_article_scope_and_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", "-C", str(root), *args]).decode().strip()
            def write(path, content):
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
            git("init", "-q")
            git("config", "user.name", "Scope regression test")
            git("config", "user.email", "test@example.invalid")
            panel = '<div class="articles-panel">\n'
            card = '<a class="article-card compact" data-series="design" href="./articles/new/"><span>Date</span><strong>Title</strong><p>Text</p><em>Read the full article →</em></a>\n'
            home = "<main>" + panel + "\n</div></div><script>same()</script></main>"
            write("index.html", home)
            write("sitemap.xml", "<urlset>\n</urlset>\n")
            git("add", ".")
            git("commit", "-qm", "base")
            base = git("rev-parse", "HEAD")
            article = "articles/new/index.html"
            write(article, "<h1>New article</h1>")
            write("index.html", home.replace(panel, panel + card))
            sitemap = "<urlset>\n  <url><loc>https://mattlane66.github.io/articles/new/</loc></url>\n</urlset>\n"
            write("sitemap.xml", sitemap)
            git("add", ".")
            git("commit", "-qm", "article")
            expected = ["index.html", article]
            self.assertEqual(publication_pages(base, root), expected)
            self.assertEqual(scope_kind(expected), "article")
            self.assertEqual(len(archive_matrix("full")["include"]), 12)
            self.assertEqual(len(archive_matrix("note")["include"]), 3)
            write("index.html", home.replace(panel, panel + card.replace("<p>Text", "<p onclick='evil()'>Text")))
            self.assertIsNone(publication_pages(base, root))
            git("checkout", "--", "index.html")
            write("index.html", home.replace(panel, panel + card).replace("same()", "changed()"))
            self.assertIsNone(publication_pages(base, root))
            git("checkout", "--", "index.html")
            write("sitemap.xml", sitemap.replace("</urlset>", "  <url><loc>https://mattlane66.github.io/unrelated/</loc></url>\n</urlset>"))
            self.assertIsNone(publication_pages(base, root))
            git("checkout", "--", "sitemap.xml")
            write("assets/site-theme.css", "body{}")
            self.assertIsNone(publication_pages(base, root))
            (root / "assets/site-theme.css").unlink()
            (root / article).unlink()
            self.assertIsNone(publication_pages(base, root))


class ArticleOrderTests(unittest.TestCase):
    def test_newest_first_stable_and_lossless(self):
        def card(slug, day):
            return f'<a class="article-card compact" href="./articles/{slug}/"><span>Series · {day}</span><strong>{slug}</strong><p>Text</p></a>'
        old = card("old", "2023-11-03")
        first = card("first", "2026-12-01")
        second = card("second", "2026-12-01")
        middle = card("middle", "2023-11-07")
        prefix = '<main><div class="articles-panel">\n'
        suffix = '\n</div></div><script>same()</script></main>'
        original = prefix + old + "\n\n" + first + "\n" + second + "\n" + middle + suffix
        expected = prefix + first + "\n\n" + second + "\n" + middle + "\n" + old + suffix
        self.assertEqual(sort_full_articles(original), expected)
        self.assertEqual(sort_full_articles(expected), expected)
        with self.assertRaises(ValueError):
            sort_full_articles(original.replace("2023-11-03", "2023-02-30"))
        with self.assertRaises(ValueError):
            sort_full_articles(original.replace("2023-11-03", "unknown"))
        with self.assertRaises(ValueError):
            sort_full_articles(original.replace(prefix, prefix + "<script>unsafe()</script>"))


if __name__ == "__main__":
    unittest.main()
