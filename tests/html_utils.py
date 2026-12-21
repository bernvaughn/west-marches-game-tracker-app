"""Shared helpers for testing HTML responses without CSRF / nonce flakiness.

Every Django page renders a CSRF token at least twice (``<body hx-headers>``
and the logout form). A random 64-character token can contain any short text
by chance, so assertions that scan the whole page body for short strings are
flaky. These helpers strip the token sources so assertions look only at real
content.
"""

from bs4 import BeautifulSoup

from core.once import ONCE_FIELD

# Direct attribute names whose values hold CSRF tokens (random per-request text).
_CSRF_ATTRS = ("hx-headers", "data-csrf-token")


def _strip_attr_values(soup, attr_names):
    """Blank out the values of the given attributes on every tag in ``soup``."""
    for tag in soup.find_all(True):
        for attr in attr_names:
            if attr in tag.attrs:
                tag[attr] = ""


def strip_tokens(content):
    """Return HTML with CSRF tokens, once tokens, nonces, and script/style bodies removed.

    The markup is preserved; only values that can contain random text are
    blanked out. Accepts a response, bytes, or str.
    """
    if hasattr(content, "content"):
        content = content.content
    if isinstance(content, bytes):
        content = content.decode("utf-8")

    soup = BeautifulSoup(content, "html.parser")

    # Blank out CSRF token attribute values (direct attributes).
    _strip_attr_values(soup, _CSRF_ATTRS)

    # Blank out the value of csrfmiddlewaretoken inputs (name=csrfmiddlewaretoken).
    for tag in soup.find_all("input", attrs={"name": "csrfmiddlewaretoken"}):
        tag["value"] = ""

    # Blank out the value of once-token inputs (name=once_token). The one-time
    # form token is random per render, so it can hold a short word by chance.
    for tag in soup.find_all("input", attrs={"name": ONCE_FIELD}):
        tag["value"] = ""

    # Blank out nonce values.
    for tag in soup.find_all(True):
        if "nonce" in tag.attrs:
            tag["nonce"] = ""

    # Remove script and style bodies (keep the empty tags).
    for tag in soup(["script", "style"]):
        tag.clear()

    return str(soup)


def visible_text(content):
    """Return visible page text with script/style bodies and attributes removed.

    Use this when the test checks text a user sees (e.g. a badge label) and
    you want to avoid matching random CSRF token text anywhere on the page.
    Accepts a response, bytes, or str.
    """
    soup = BeautifulSoup(strip_tokens(content), "html.parser")
    # Remove script and style elements entirely so their text doesn't leak in
    for tag in soup(["script", "style"]):
        tag.decompose()
    return soup.get_text(" ", strip=True)
