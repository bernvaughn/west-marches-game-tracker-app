"""Shared helpers for tests that read coin amounts from page HTML."""

import re

_COIN_UNIT = re.compile(
    r"<abbr\b[^>]*\bclass=\"wm-coin-unit\"[^>]*>\s*"
    r"<span\b[^>]*\baria-hidden=\"true\"[^>]*>(?P<unit>[^<]*)</span>"
    r".*?</abbr>",
    re.DOTALL,
)


def coin_plain(html: str) -> str:
    """Replace each coin unit mark-up with its short unit, e.g. "gp".

    Other HTML stays unchanged. Today's HTML has no such mark-up, so it comes back as it was.
    """
    return _COIN_UNIT.sub(lambda m: m.group("unit"), html)
