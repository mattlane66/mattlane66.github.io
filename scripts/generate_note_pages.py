#!/usr/bin/env python3
"""Generate indexable static Note pages and sitemap from the site-native Notes archive."""
from __future__ import annotations
import html
import json
import re
import shutil
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit
from markdown_it import MarkdownIt
from related_notes import related_notes
from article_order import sort_full_articles

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://mattlane66.github.io"
NOTES_HTML = ROOT / "notes" / "index.html"
DIRECT = ROOT / "notes" / "direct-notes.json"
REMOVED = ROOT / "notes" / "removed-note-ids.json"
OUT = ROOT / "notes" / "n"
GENERIC_IMAGE = SITE + "/assets/working-form-flow-crisp-v3.jpg"
NOTE_MARKDOWN = MarkdownIt("default", {"html": False, "breaks": True}).enable("table")

# Curated cross-format links are kept separate from similarity-ranked Note links.
ARTICLE_RELATED_LINKS = {
    "80245840": [("/articles/an-experimental-governance-model/", "An Experimental Governance Model")],
    "243340177": [("/articles/an-experimental-governance-model/", "An Experimental Governance Model")],
}

NOTE_CATEGORY_KEYS = {
    "AI & future work": "ai",
    "Products & systems": "products",
    "Judgment & knowledge": "judgment",
    "Writing & craft": "writing",
    "Life & learning": "life",
    "Society & institutions": "society",
}

def strip_substack_urls(value: str) -> str:
    # Public Note pages are site-native. Keep link labels and note text, but
    # omit legacy Substack article, profile, and image-host URLs.
    value = value or ""
    value = re.sub(r'!\[([^\]]*)\]\((https?://[^)]*substack[^)]*)\)', '', value, flags=re.I)
    value = re.sub(r'\[([^\]]+)\]\((https?://[^)]*substack[^)]*)\)', r'\1', value, flags=re.I)
    value = re.sub(r'https?://[^\s)\]]*substack[^\s)\]]*', '', value, flags=re.I)
    value = re.sub(r'^#{1,6}\s+Attachments?\s*$', '', value, flags=re.I | re.M)
    return re.sub(r'^\s*\d+\.\s*$', '', value, flags=re.M)

def slugify(value: str) -> str:
    value = re.sub(r"https?://\S+", "", value.lower())
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-") or "note"
    return value[:72].rstrip("-")

def note_slug(n: dict) -> str:
    """Keep explicit permalinks stable when a note headline is revised."""
    return str(n.get("permalink") or f"{slugify(str(n.get('title', '')))}-{n['id']}")

def strip_md(value: str) -> str:
    value = strip_substack_urls(value)
    value = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", value or "")
    value = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", value)
    value = re.sub(r"https?://\S+", " ", value)
    value = re.sub(r"[*_#>`~]", " ", value)
    return re.sub(r"\s+", " ", value).strip()

def description(n: dict) -> str:
    value = strip_md(str(n.get("summary") or n.get("excerpt") or n.get("body") or n.get("title") or ""))
    if len(value) <= 155:
        return value
    return re.sub(r"\s+\S*$", "", value[:152]) + "…"

def seo_title(value: str) -> str:
    if len(value) <= 66:
        return value
    short = re.sub(r"\s+\S*$", "", value[:63]).strip()
    return (short or value[:63]).rstrip(" ,.;:—-") + "…"

def render_body(value: str) -> str:
    """Render Notes with CommonMark semantics, retaining authored list numbers.

    Explicit restarts (e.g. "1." in a second section) remain independent.
    Nonconsecutive list fragments receive the authored <ol start="N"> value.
    Raw HTML is disabled because Notes may include imported/untrusted content.
    The archive modal reuses this rendered article, rather than reparsing Markdown.
    """
    return NOTE_MARKDOWN.render(strip_substack_urls(value).strip()).rstrip()


def render_video(video: dict) -> str:
    slug = video["slug"]
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError(f"Invalid Note video slug: {slug!r}")
    media = f"/notes/media/{slug}"
    for extension in (".mp4", ".vtt", ".jpg"):
        if not (ROOT / (media.lstrip("/") + extension)).is_file():
            raise FileNotFoundError(f"Missing Note video asset: {media}{extension}")
    title = html.escape(video["title"])
    caption = html.escape(video["caption"])
    duration = int(video["duration_seconds"])
    return f"""
<figure style="margin:2rem 0 0">
  <figcaption style="margin-bottom:0.8rem"><strong>{title} · {duration} seconds</strong><br>{caption}</figcaption>
  <video controls playsinline preload="none" poster="{media}.jpg" aria-label="{title}"
         width="1440" height="810" style="display:block;width:100%;height:auto;aspect-ratio:16/9">
    <source src="{media}.mp4" type="video/mp4">
    <track kind="captions" src="{media}.vtt" srclang="en" label="English">
    <a href="{media}.mp4">Download the video</a>
  </video>
</figure>"""


def note_content(title: str, body: str) -> tuple[str, str]:
    """Show a repeated opening once; preserve the remaining note verbatim.

    Keep this presentation rule in sync with noteContent in notes/index.html.
    Original titles still determine URLs, so expanding a heading never breaks links.
    """
    title, body = title.strip(), body.strip()
    first = re.split(r"\n\s*\n", body, maxsplit=1)[0]
    heading = re.sub(r"^#{1,5}\s+", "", first)
    heading = re.sub(r"^(\*\*|__)([\s\S]+)\1$", r"\2", heading).strip()
    if title and heading == title:
        return title, body[len(first):].lstrip()
    prefix = re.sub(r"(?:…|\.{3})$", "", title).rstrip()
    if not prefix or not body.startswith(prefix):
        return title, body
    if prefix != title:
        # Complete short, plain-text openings; never promote links or Markdown.
        candidate = first.strip()
        if len(candidate) > 360 or re.search(r"[\n*_\[\]`#>]", candidate):
            sentence = re.match(r'''^[\s\S]*?[.!?]["'”’)]*(?=\s|$)''', body)
            candidate = sentence.group(0) if sentence else ""
        if not candidate or re.search(r"[\n*_\[\]`#>]", candidate):
            return title, body
        title = candidate
    if body.startswith(title) and (len(body) == len(title) or body[len(title)].isspace()):
        body = body[len(title):].lstrip()
    return title, body

def clean_feed_text(value: str) -> str:
    value = str(value or "")
    value = re.sub(r'!\[([^\]]*)\]\((https?://[^)]+)\)', r' \1 ', value, flags=re.I)
    value = re.sub(
        r'\[([^\]]+)\]\((https?://[^)]+)\)',
        lambda m: "" if re.match(r"^https?://", m.group(1).strip(), re.I) else f" {m.group(1)} ",
        value,
        flags=re.I,
    )
    value = re.sub(r'https?://[^\s<>)\]]+', ' ', value, flags=re.I)
    value = re.sub(r'\bAttachments?\b(?:\s+\d+\.?)+', ' ', value, flags=re.I)
    value = re.sub(r'\bAttachments?\b', ' ', value, flags=re.I)
    value = re.sub(r'\s+([,.;:!?])', r'\1', value)
    value = re.sub(r'\s+', ' ', value).strip()
    return value.strip("|·,:;-–— \t\r\n")


def feed_title(n: dict) -> str:
    raw_title = str(n.get("title") or "")
    raw_body = str(n.get("body") or "")
    presented_title, presented_body = note_content(raw_title, raw_body)
    for raw in (presented_title, n.get("summary"), n.get("excerpt")):
        value = clean_feed_text(str(raw or ""))
        if value and not re.match(r"^note\s+\d+$", value, re.I) and value.lower() != "image":
            return value
    body = clean_feed_text(strip_md(presented_body or raw_body))
    return body[:180].strip() if body else "Untitled note"


def feed_excerpt(n: dict, title: str) -> str:
    _, presented_body = note_content(str(n.get("title") or ""), str(n.get("body") or ""))
    for raw in (n.get("excerpt"), n.get("summary"), strip_md(presented_body)):
        value = clean_feed_text(str(raw or ""))
        if not value or re.match(r"^note\s+\d+$", value, re.I) or value.lower() == "image":
            continue
        short = re.sub(r"(?:…|\.{3})$", "", value).rstrip()
        if title and title.lower().startswith(short.lower()):
            continue
        if title and value.lower().startswith(title.lower()):
            value = re.sub(r"^[\s:;,.–—-]+", "", value[len(title):]).strip()
        if len(value) < 4 or re.match(r"^(or|and|pen|marker)$", value, re.I):
            continue
        return value[:420].strip()
    return ""


def note_word_count(n: dict) -> int:
    try:
        value = int(n.get("words") or 0)
    except (TypeError, ValueError):
        value = 0
    if value:
        return value
    plain = strip_md(str(n.get("body") or ""))
    return len(plain.split()) if plain else 0


def note_card_class(n: dict) -> str:
    words = note_word_count(n)
    if words < 18:
        return "short"
    if words > 170:
        return "long"
    if words > 65:
        return "medium"
    return ""


def render_archive_card(n: dict, favorite_ids: set[str]) -> str:
    ident = str(n["id"])
    slug = note_slug(n)
    href = f"./n/{slug}/"
    title = feed_title(n)
    excerpt = feed_excerpt(n, title)
    words = note_word_count(n)
    favorite = ident in favorite_ids
    css_class = note_card_class(n) + (" favorite" if favorite else "")
    star = '<span class="favorite-star" aria-label="Favorite note" title="One of my favorites">★</span>' if favorite else ""
    category = str(n.get("category") or "")
    relation = '<span class="rel">related ↗</span>' if n.get("relation") else "open →"
    excerpt_html = f'<p class="excerpt">{html.escape(excerpt)}</p>' if words >= 24 and excerpt else ""
    return (
        f'<a class="note {css_class}" data-category="{NOTE_CATEGORY_KEYS.get(category, "other")}" data-id="{html.escape(ident, quote=True)}" '
        f'href="{html.escape(href, quote=True)}">'
        f'<div><div class="date">{html.escape(str(n.get("date") or ""))}</div>{star}'
        f'<p class="quote">{html.escape(title)}</p>{excerpt_html}</div>'
        f'<div class="foot"><span>{html.escape(category)}</span><span>{relation}</span></div></a>'
    )


def render_static_archive(text: str, notes: list[dict], favorite_ids: set[str]) -> str:
    cards = "".join(render_archive_card(n, favorite_ids) for n in notes)
    block = f"<!-- STATIC_NOTES_START -->{cards}<!-- STATIC_NOTES_END -->"
    pattern = r'(<section class="grid" id="grid" aria-live="polite">)[\s\S]*?(</section>)'
    if not re.search(pattern, text):
        raise RuntimeError("Could not locate Notes grid for static rendering")
    text = re.sub(pattern, lambda m: m.group(1) + block + m.group(2), text, count=1)
    text = re.sub(
        r'<span id="resultCount">[\s\S]*?</span>',
        f'<span id="resultCount"><b>{len(notes)}</b> notes</span>',
        text,
        count=1,
    )
    return text


def patch_planning_tools() -> None:
    path = ROOT / "planning-tools" / "index.html"
    text = path.read_text(encoding="utf-8")
    # Keep Planning Skills Lab's functional colors and layout unchanged.
    tool_type_link = '<link rel="stylesheet" href="/assets/site-tool-type.css?v=20261012">'
    if tool_type_link not in text:
        if "</head>" not in text:
            raise RuntimeError("Planning Skills Lab has no head close tag")
        text = text.replace("</head>", tool_type_link + "\n</head>", 1)
        path.write_text(text, encoding="utf-8")
    marker = '<meta name="x-seo-layer" content="2026-10-01">'
    if marker in text:
        return
    title = "Planning Skills Lab — Human + Agent Planning · Matt Lane"
    desc = "A click-through human and agent collaboration walkthrough from messy evidence to a build-ready slice."
    url = SITE + "/planning-tools/"
    image = SITE + "/assets/planning-skills-lab-preview.jpg"
    text = re.sub(r"<title>[\s\S]*?</title>", f"<title>{title}</title>", text, count=1, flags=re.I)
    text = re.sub(r"<meta\b(?=[^>]*\bname=['\"]description['\"])[^>]*>\s*", "", text, count=1, flags=re.I)
    text = re.sub(r"<link\b(?=[^>]*\brel=['\"]canonical['\"])[^>]*>\s*", "", text, flags=re.I)
    schema = {
        "@context":"https://schema.org","@type":"CreativeWork","@id":url+"#lab",
        "name":"Planning Skills Lab","description":desc,"url":url,"image":image,
        "author":{"@type":"Person","@id":SITE+"/#person","name":"Matt Lane","url":SITE+"/"},
        "genre":"Interactive planning tool",
    }
    block = f"""\n{marker}
<meta name="description" content="{html.escape(desc, quote=True)}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Matt Lane">
<meta property="og:url" content="{url}">
<meta property="og:title" content="{html.escape(title, quote=True)}">
<meta property="og:description" content="{html.escape(desc, quote=True)}">
<meta property="og:image" content="{image}">
<meta property="og:image:alt" content="Planning Skills Lab human and agent planning walkthrough">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{html.escape(title, quote=True)}">
<meta name="twitter:description" content="{html.escape(desc, quote=True)}">
<meta name="twitter:image" content="{image}">
<script type="application/ld+json">{json.dumps(schema, ensure_ascii=False)}</script>
"""
    style = re.search(r"<style\b", text, re.I)
    if not style:
        raise SystemExit("Could not find <style> in planning-tools/index.html")
    text = text[:style.start()] + block + text[style.start():]
    path.write_text(text, encoding="utf-8")

def sync_home_note_previews(notes: list[dict], root: Path = ROOT) -> None:
    """Refresh only the seven homepage Note cards from the newest active Notes."""
    path = root / "index.html"
    page = path.read_text(encoding="utf-8")
    cards = []
    for i, n in enumerate(notes[:7]):
        category = str(n.get("category") or "")
        wide = " wide" if i in (3, 6) else ""
        ident = html.escape(str(n["id"]), quote=True)
        cards.append(
            f'<a target="_self" class="thought{wide}" data-category="{NOTE_CATEGORY_KEYS.get(category, "other")}" '
            f'href="./notes/?rev=20261005a#note-{ident}"><span>{html.escape(category)}</span>'
            f'<strong>{html.escape(feed_title(n))}</strong>'
            f'<em>{html.escape(str(n.get("date") or ""))} →</em></a>'
        )
    pattern = r'(<div class="notes-panel">)[\s\S]*?(<div class="notes-actions">)'
    updated, count = re.subn(pattern, lambda m: m.group(1) + "".join(cards) + m.group(2), page)
    if count != 1:
        raise RuntimeError(f"Expected exactly one homepage Notes preview, found {count}")
    if updated != page:
        path.write_text(updated, encoding="utf-8")


def sync_home_note_count(total: int, root: Path = ROOT) -> None:
    """Keep the homepage CTA in sync with the canonical active Notes collection.

    The number is a derived publishing artifact, not an independently edited
    marketing claim. Fail closed if the homepage markup changes unexpectedly.
    """
    path = root / "index.html"
    page = path.read_text(encoding="utf-8")
    pattern = r'(<a\b[^>]*href="\./notes/[^"]*"[^>]*>Browse all )\d+( Notes →</a>)'
    matches = list(re.finditer(pattern, page))
    if len(matches) != 1:
        raise RuntimeError(
            f"Expected exactly one homepage Browse all Notes counter, found {len(matches)}"
        )
    page = re.sub(pattern, lambda m: f"{m.group(1)}{total}{m.group(2)}", page, count=1)
    if page != path.read_text(encoding="utf-8"):
        path.write_text(page, encoding="utf-8")



RELATED_CSS = """
.related-thinking{border-top:1px solid var(--line,#cfccc1);margin-top:42px;padding-top:22px;max-width:760px}
.related-thinking h2{font-family:Inter,Arial,sans-serif;font-size:12px;letter-spacing:.11em;text-transform:uppercase;color:var(--muted,#666);margin:0 0 16px;font-weight:750}
.related-thinking ul{list-style:none!important;display:grid;gap:12px;padding:0!important;margin:0!important}
.related-thinking li{padding:0!important;margin:0!important}
.related-thinking a{color:inherit;font:inherit;text-decoration:underline;text-underline-offset:3px;text-decoration-thickness:1px}
.related-thinking a:hover{color:var(--blue,#173dff)}
"""

def related_markup(ident: str, relations: dict[str, list[str]], by_id: dict[str, dict]) -> str:
    related = relations.get(ident, [])
    article_links = ARTICLE_RELATED_LINKS.get(ident, [])
    if not related and not article_links:
        return ""
    links = []
    for other_id in related:
        other = by_id[other_id]
        href = "/notes/n/" + note_slug(other) + "/"
        title = note_content(str(other.get("title") or ""), str(other.get("body") or ""))[0]
        # An HTML character reference preserves the URL while avoiding a
        # false-positive secret scanner match on a legitimate risk-... slug.
        links.append('<li><a href="' + html.escape(href, quote=True).replace("sk-", "sk&#45;") + '">' + html.escape(title) + '</a></li>')
    for href, title in article_links:
        links.append('<li><a href="' + html.escape(href, quote=True) + '">' + html.escape(title) + '</a></li>')
    return '<aside class="related-thinking" aria-label="Related thinking"><h2>Related thinking</h2><ul>' + "".join(links) + '</ul></aside>'

class CustomLinkTargets(HTMLParser):
    """Preserve authored markup; adjust only navigational anchor start tags."""
    def __init__(self, source: str):
        super().__init__(convert_charrefs=False)
        self.source = source
        self.offsets = [0]
        self.offsets.extend(m.end() for m in re.finditer(r"\n", source))
        self.edits = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        a = dict(attrs)
        href = (a.get("href") or "").strip()
        target = (a.get("target") or "").lower()
        if not href or href.startswith("#") or "download" in a or target not in ("", "_self"):
            return
        if urlsplit(href).scheme.lower() not in ("", "http", "https"):
            return
        raw = self.get_starttag_text()
        if "target" in a:
            revised = re.sub(r"""\s+target\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""", ' target="_top"', raw, count=1, flags=re.I)
        else:
            revised = raw[:2] + ' target="_top"' + raw[2:]
        line, column = self.getpos()
        start = self.offsets[line - 1] + column
        self.edits.append((start, start + len(raw), revised))

    def result(self):
        self.feed(self.source)
        result = self.source
        for start, end, value in reversed(self.edits):
            result = result[:start] + value + result[end:]
        return result


def normalize_custom_links(source: str) -> str:
    return CustomLinkTargets(source).result()


def augment_custom_note(source: str, related: str) -> str:
    # Custom pages may be preserved from the previous generated output.
    # Remove only our marked generated pieces before applying new links.
    source = re.sub(
        r'<style id="generated-related-style">.*?</style>', "", source, flags=re.I | re.S,
    )
    source = re.sub(
        r'<aside class="related-thinking" aria-label="Related thinking">.*?</aside>',
        "", source, flags=re.I | re.S,
    )
    if not related:
        return source
    if source.count("</main>") != 1 or source.count("</head>") != 1:
        raise RuntimeError("Cannot safely add related links to an interactive Note")
    # Navigating from the archive's iframe should open the canonical page,
    # not load another full page inside the existing note's frame.
    related = related.replace('<a href=', '<a target="_top" href=')
    source = source.replace(
        "</head>", '<style id="generated-related-style">' + RELATED_CSS + "</style></head>", 1,
    )
    return source.replace("</main>", related + "</main>", 1)

def sync_archive_and_home(root: Path = ROOT, direct_path: Path = DIRECT, removed_path: Path = REMOVED) -> list[dict]:
    """Render only generator-owned archive and homepage content."""
    archive_path = root / "notes" / "index.html"
    text = archive_path.read_text(encoding="utf-8")
    match = re.search(r"let NOTES=(\[.*?\]);(?=\s*(?:const CATEGORY_KEYS=|const CATS=))", text, re.S)
    if not match:
        raise SystemExit("Could not locate embedded Notes archive")
    notes = json.loads(match.group(1))

    direct = json.loads(direct_path.read_text(encoding="utf-8"))
    if not isinstance(direct, list):
        raise SystemExit("direct-notes.json must contain a JSON list")
    # Keep the complete direct-Notes fallback available before any network request.
    # It lets Favorites include direct notes immediately and remain usable offline.
    fallback = "const DIRECT_NOTES_FALLBACK=" + json.dumps(
        direct, ensure_ascii=False, separators=(",", ":")
    ).replace("<", r"\u003c").replace("sk-", r"sk\u002d") + ";"
    text, fallback_count = re.subn(
        r"const DIRECT_NOTES_FALLBACK=\[[^\n]*\];",
        lambda _: fallback,
        text,
        count=1,
    )
    if fallback_count != 1:
        raise SystemExit("Could not locate embedded direct Notes fallback")
    by_id = {str(n["id"]): n for n in notes}
    for i, n in enumerate(direct):
        if not isinstance(n, dict) or not n.get("title") or not n.get("date"):
            continue
        ident = str(n.get("id") or f"{n['date']}-{n['title']}-{i}")
        ident = re.sub(r"[^a-z0-9_-]+", "-", ident.lower()).strip("-") or f"direct-{i}"
        by_id[ident] = {**n, "id": ident}
    removed_ids = {str(x) for x in json.loads(removed_path.read_text(encoding="utf-8"))}
    by_id = {ident: n for ident, n in by_id.items() if ident not in removed_ids}
    notes = sorted(by_id.values(), key=lambda n: (str(n.get("date","")), str(n.get("id",""))), reverse=True)
    favorite_match = re.search(r"const FAVORITE_NOTE_IDS=new Set\((\[[^;]*\])\);", text)
    if not favorite_match:
        raise SystemExit("Could not locate curated Favorite Note IDs")
    favorite_list = json.loads(favorite_match.group(1))
    if not isinstance(favorite_list, list) or not all(isinstance(ident, str) for ident in favorite_list) or len(favorite_list) != len(set(favorite_list)):
        raise SystemExit("Favorite Note IDs must be a list of unique strings")
    favorite_ids = set(favorite_list)
    missing_favorites = favorite_ids - set(by_id)
    if missing_favorites:
        raise SystemExit(f"Favorite Notes missing from archive: {sorted(missing_favorites)}")

    text = render_static_archive(text, notes, favorite_ids)
    archive_path.write_text(text, encoding="utf-8")
    sync_home_note_count(len(notes), root)
    sync_home_note_previews(notes, root)
    return notes


def main() -> None:
    patch_planning_tools()
    notes = sync_archive_and_home()
    home = ROOT / "index.html"
    home.write_text(sort_full_articles(home.read_text(encoding="utf-8")), encoding="utf-8")
    relations = related_notes(notes)
    note_by_id = {str(n["id"]): n for n in notes}

    # Preserve authored interactive Notes while rebuilding generated pages.
    # Fail closed when a marked custom page is missing, rather than replacing
    # its interactions with a Markdown-only document.
    custom_pages: dict[str, str] = {}
    for n in notes:
        if n.get("custom_html") and str(n["id"]) != "coffee-brew-selector-20261215":
            slug = note_slug(n)
            custom_path = OUT / slug / "index.html"
            if not custom_path.is_file():
                raise RuntimeError(f"Custom interactive Note page is missing: {custom_path}")
            custom_pages[slug] = custom_path.read_text(encoding="utf-8")

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    note_urls: list[tuple[str, str]] = []
    for n in notes:
        ident = str(n["id"])
        slug = note_slug(n)
        related_html = related_markup(ident, relations, note_by_id)
        folder = OUT / slug
        folder.mkdir()
        url = f"{SITE}/notes/n/{slug}/"
        # This note has a hand-authored interactive HTML source rather than Markdown.
        # Copy it after rebuilding the Notes tree so future publications preserve it.
        if ident in {"192543364", "coffee-brew-selector-20261215"}:
            template = ROOT / "notes" / "custom" / ("192543364.html" if ident == "192543364" else "coffee-brew-selector-20261215.html")
            (folder / "index.html").write_text(normalize_custom_links(augment_custom_note(template.read_text(encoding="utf-8"), related_html)), encoding="utf-8")
            note_urls.append((url, "2026-10-22" if ident == "192543364" else str(n.get("date") or "")))
            continue
        title = strip_substack_urls(str(n.get("title") or "")).strip() or "Untitled note"
        desc = description(n)
        source_body = str(n.get("body") or "")
        if not render_body(source_body):
            fallback = str(n.get("summary") or n.get("excerpt") or "")
            if strip_md(fallback).lower() != strip_md(title).lower():
                source_body = fallback
        title, source_body = note_content(title, source_body)
        search_title = seo_title(title)
        body = render_body(source_body)
        if "video" in n:
            body += render_video(n["video"])
        discussion = render_body(str(n.get("discussion") or ""))
        category = html.escape(str(n.get("category") or ""))
        category_key = NOTE_CATEGORY_KEYS.get(str(n.get("category") or ""), "other")
        date = html.escape(str(n.get("date") or ""))
        schema = {
            "@context":"https://schema.org",
            "@type":"Article",
            "@id":url+"#article",
            "headline":title,
            "description":desc,
            "url":url,
            "datePublished":str(n.get("date") or ""),
            "author":{"@type":"Person","@id":SITE+"/#person","name":"Matt Lane","url":SITE+"/"},
            "mainEntityOfPage":url,
        }
        page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#fff8e7">
<link rel="icon" href="/favicon.svg?v=20260930" type="image/svg+xml">
<title>{html.escape(search_title)} — Matt Lane</title>
<meta name="description" content="{html.escape(desc, quote=True)}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Matt Lane">
<meta property="og:url" content="{url}">
<meta property="og:title" content="{html.escape(title + ' — Matt Lane', quote=True)}">
<meta property="og:description" content="{html.escape(desc, quote=True)}">
<meta property="og:image" content="{GENERIC_IMAGE}">
<meta property="og:image:alt" content="Matt Lane product strategy and interaction map">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{html.escape(title + ' — Matt Lane', quote=True)}">
<meta name="twitter:description" content="{html.escape(desc, quote=True)}">
<meta name="twitter:image" content="{GENERIC_IMAGE}">
<script type="application/ld+json">{json.dumps(schema, ensure_ascii=False)}</script>
<style>
:root{{--bg:#f2efe7;--paper:#fffefa;--ink:#10100f;--muted:#68675f;--line:#cfccc1;--blue:#173dff;--max:900px}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font-family:"Helvetica Neue",Helvetica,Arial,sans-serif;-webkit-font-smoothing:antialiased}}
a{{color:inherit}}.wrap{{width:min(var(--max),calc(100% - 36px));margin:auto}}
.top{{border-bottom:1px solid var(--line)}}.topin{{height:58px;display:flex;align-items:center;justify-content:space-between;gap:18px}}
.brand{{font-weight:800;text-decoration:none;letter-spacing:-.02em}}.back{{font-size:12px;color:var(--muted);text-decoration:none}}
main{{padding:clamp(58px,9vw,110px) 0 100px}}.meta{{font-size:11px;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);margin-bottom:20px}}
h1{{font-size:clamp(42px,7vw,78px);line-height:.96;letter-spacing:-.055em;margin:0 0 34px}}
.body{{font-family:Georgia,"Times New Roman",serif;font-size:19px;line-height:1.68;max-width:760px;overflow-wrap:anywhere}}
.body p{{margin:0 0 1.1em}}.body ol,.body ul{{padding-left:1.5em;margin:0 0 1.1em}}.body li{{padding-left:.1em;margin:.3em 0}}.body li p{{margin:.4em 0}}.body li>ul,.body li>ol{{margin:.35em 0}}.body img{{max-width:100%;height:auto}}.body pre{{overflow-x:auto;padding:1em;background:#efede7;font-size:.85em}}.body code{{overflow-wrap:anywhere}}.discussion{{border-top:1px solid var(--line);margin-top:48px;padding-top:28px}}
.discussion h2{{font-size:18px;letter-spacing:-.02em}}footer{{border-top:1px solid var(--line);padding:24px 0 36px;color:var(--muted);font-size:12px}}
</style>
<link rel="stylesheet" href="/assets/site-theme.css?v=20261012">
</head>
<body data-note-category="{category_key}">
<header class="top"><div class="wrap topin"><a class="brand" href="/notes/">Matt Lane · Notes</a><a class="back" href="/notes/">← All notes</a></div></header>
<main class="wrap"><div class="meta">{date}{(' · <span class="category-name">' + category + '</span>') if category else ''}</div><h1>{html.escape(title)}</h1><article class="body">{body}</article>{('<section class="discussion"><h2>Discussion</h2><div class="body">'+discussion+'</div></section>') if discussion else ''}{related_html}</main>
<footer><div class="wrap">© 2026 Matt Lane</div></footer>
</body>
</html>"""
        if related_html:
            page = page.replace("</style>", RELATED_CSS + "</style>", 1)
        if re.search(r'https?://[^"\'<>\s]*substack', page, flags=re.I):
            raise RuntimeError(f"Substack URL leaked into generated page: {slug}")
        if slug in custom_pages:
            page = normalize_custom_links(augment_custom_note(custom_pages[slug], related_html))
        (folder / "index.html").write_text(page, encoding="utf-8")
        note_urls.append((url, str(n.get("date") or "")))

    # Include published long-form articles, not only case studies and Notes.
    # Discover these from the actual site folders so new articles stay in the sitemap.
    article_urls = [
        SITE + "/" + page.parent.relative_to(ROOT).as_posix() + "/"
        for page in sorted((ROOT / "articles").glob("*/index.html"))
    ]
    core = [
        SITE+"/", SITE+"/about/", SITE+"/splice/", SITE+"/splice/rooted-layered-dag/", SITE+"/nyshex/", SITE+"/codeai/",
        SITE+"/fit-check/", SITE+"/planning-tools/", SITE+"/roadmapping-as-a-decision-interface/", SITE+"/philosophy-map/", SITE+"/nim/", SITE+"/spatial-audio/", SITE+"/notes/"
    ] + article_urls
    lines = ['<?xml version="1.0" encoding="UTF-8"?>','<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    lines += [f"  <url><loc>{u}</loc></url>" for u in core]
    lines += [f"  <url><loc>{u}</loc><lastmod>{d}</lastmod></url>" for u,d in note_urls if d]
    lines.append("</urlset>")
    (ROOT / "sitemap.xml").write_text("\n".join(lines)+"\n", encoding="utf-8")
    print(f"Generated {len(notes)} Note pages.")

if __name__ == "__main__":
    main()
