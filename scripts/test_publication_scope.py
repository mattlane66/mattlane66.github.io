#!/usr/bin/env python3
"""Regression tests for the conservative publication scope."""
import json
from pathlib import Path
import tempfile
import unittest

from generate_note_pages import sync_archive_and_home
from publication_scope import allowed, shared_is_generated

HOME = '<div class="notes-panel"><div class="notes-actions"><a href="./notes/">Browse all 0 Notes →</a></div></div>'
ARCHIVE = '''<span id="resultCount">0</span><section class="grid" id="grid" aria-live="polite"></section>
<script>
let NOTES=[];const CATEGORY_KEYS={};
const DIRECT_NOTES_FALLBACK=[];
const FAVORITE_NOTE_IDS=new Set([]);
</script>'''


class ScopeTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
