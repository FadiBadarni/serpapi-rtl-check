"""A results page as the text a reader sees: one line per text node, blank lines dropped."""

from __future__ import annotations

import re

from selectolax.lexbor import LexborHTMLParser

_NOT_SHOWN = ["script", "style", "noscript", "template", "svg", "head"]
# \s takes in no-break and thin spaces too; direction marks are not whitespace and stay.
_SPACE = re.compile(r"\s+")


def visible_text(raw_html: str) -> str:
    tree = LexborHTMLParser(raw_html)
    tree.strip_tags(_NOT_SHOWN)
    node = tree.body or tree.root
    if node is None:
        return ""
    lines = (_SPACE.sub(" ", line).strip() for line in node.text(separator="\n").splitlines())
    kept = [line for line in lines if line]
    return "\n".join(kept) + "\n" if kept else ""


def flat(page_text: str) -> str:
    """The page text on one line: inline tags split a number from its word onto two lines."""
    return " ".join(page_text.split("\n"))
