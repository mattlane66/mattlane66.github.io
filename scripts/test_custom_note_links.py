#!/usr/bin/env python3
from generate_note_pages import normalize_custom_links

source = """<a href="/notes/">Archive</a><a href='https://example.org'>Citation</a>
<a target="_self" href="/notes/">Same</a><a href="#section">Section</a>
<a target="_blank" rel="noopener" href="https://example.org">New tab</a>
<a download href="/asset.md">Download</a><a href="mailto:a@example.org">Mail</a>
<script>let x = '<a href="/notes/">';</script>"""
fixed = normalize_custom_links(source)
assert fixed.count('target="_top"') == 3
assert '<a href="#section">' in fixed
assert '<a download href="/asset.md">' in fixed
assert '<a target="_blank" rel="noopener"' in fixed
assert '<script>let x = \'<a href="/notes/">\';</script>' in fixed
assert normalize_custom_links(fixed) == fixed
print("Custom link normalization passed")
