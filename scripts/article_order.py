"""Stable newest-first ordering for the homepage's authored Full Articles cards."""
from datetime import date
import re

PANEL = re.compile(r'(<div class="articles-panel">)(.*?)(</div></div>)', re.S)
CARD = re.compile(r'<a class="article-card(?: [^"]*)?"[^>]*>.*?</a>', re.S)
STAMP = re.compile(r'<span>[^<>]* · (\d{4}-\d{2}-\d{2})</span>')


def sort_full_articles(home: str) -> str:
    """Move intact cards only; preserve whitespace slots and all other HTML.

    Equal dates retain their authored relative order. Fail closed if the
    panel format changes or a publication date is missing or invalid.
    """
    matches = list(PANEL.finditer(home))
    if len(matches) != 1:
        raise ValueError("Full Articles: expected exactly one article panel")
    panel = matches[0]
    body = panel.group(2)
    cards = CARD.findall(body)
    if not cards or CARD.sub("", body).strip():
        raise ValueError("Full Articles: unrecognized panel markup")
    def published(card):
        stamps = STAMP.findall(card)
        if len(stamps) != 1:
            raise ValueError("Full Articles: expected one YYYY-MM-DD date per card")
        return date.fromisoformat(stamps[0])
    ordered = iter(sorted(cards, key=published, reverse=True))
    result = CARD.sub(lambda _: next(ordered), body)
    return home[:panel.start(2)] + result + home[panel.end(2):]
