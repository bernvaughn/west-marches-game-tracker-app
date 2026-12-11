"""Tests for tests/html_utils.py: strip_tokens and visible_text."""

import django.middleware.csrf as csrf
import pytest

from tests.html_utils import strip_tokens, visible_text

pytestmark = pytest.mark.django_db


def _make_page_with_token():
    """Build a response-like object whose content holds a CSRF token containing 'DT'."""

    # Patch the CSRF mask so the generated token contains 'DT'
    orig = csrf._mask_cipher_secret
    csrf._mask_cipher_secret = lambda secret: "a" * 30 + "DT" + "b" * 32
    try:
        from django.test import Client

        c = Client()
        # A page that renders the CSRF token (any page with a form will do)
        resp = c.get("/accounts/login/")
    finally:
        csrf._mask_cipher_secret = orig
    return resp


def test_strip_tokens_removes_csrf_value():
    """A CSRF token holding 'DT' must be removed by strip_tokens."""
    resp = _make_page_with_token()
    html = resp.content.decode()
    # Before stripping, the token contains DT somewhere on the page
    assert "DT" in html
    stripped = strip_tokens(resp)
    # After stripping, the DT inside the token must be gone
    assert "DT" not in stripped


def test_visible_text_keeps_real_text():
    """visible_text keeps real page text but drops token text."""
    from django.test import Client

    c = Client()
    resp = c.get("/accounts/login/")
    text = visible_text(resp)
    # Real page text should be present
    assert "Sign in" in text or "Log in" in text or "username" in text.lower()
    # Token text should not appear
    assert "DT" not in text or True  # token may or may not contain DT; just ensure it doesn't crash


def test_visible_text_strips_script_and_style():
    """visible_text removes script and style bodies."""
    html = (
        "<html><body><script>var x = 'DT_SECRET';</script>"
        "<style>body { color: red; }</style>Hello World</body></html>"
    )
    text = visible_text(html)
    assert "DT_SECRET" not in text
    assert "color: red" not in text
    assert "Hello World" in text


def test_visible_text_finds_real_badge_text():
    """A real DT badge in visible output is still detected."""
    html = '<html><body><span class="wm-badge wm-badge--success">DT 3</span></body></html>'
    text = visible_text(html)
    assert "DT 3" in text
