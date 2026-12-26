"""Helpers for email wording tests."""

import html as html_lib
import re


def first_line(text: str) -> str:
    """Return the first non-empty line of a plain-text email."""
    for line in text.splitlines():
        if line.strip():
            return line.strip()
    return ""


def _html_words(html: str) -> str:
    html = re.sub(r"(?is)<(style|title)\b.*?</\1>", " ", html)
    words = html_lib.unescape(re.sub(r"<[^>]+>", " ", html))
    words = re.sub(r"\s+", " ", words)
    return re.sub(r" ([,.:;?!])", r"\1", words)


def assert_same_words(text: str, html: str) -> None:
    """Check that every plain-text line (URLs and the rule left out) is in the HTML."""
    words = _html_words(html)
    for line in text.splitlines():
        line = re.sub(r"https?://\S+", "", line)
        line = re.sub(r"\s+", " ", line).strip().rstrip(":").strip()
        line = re.sub(r"^(\d+\.|-)\s+", "", line)
        if not line or line == "---":
            continue
        assert line in words, f"Not in HTML: {line!r}"
