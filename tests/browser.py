"""Shared helpers for Playwright browser tests."""

from django.test import Client


def session_cookie(user):
    """Log ``user`` in and return the ``sessionid`` cookie value.

    Call this before ``sync_playwright()`` starts. Playwright's event loop
    blocks sync ORM calls, so ``force_login`` fails inside the ``with`` block.
    """
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


def new_page(pw, live_server, session, *, width=1280, height=800):
    """Launch Chromium and return ``(browser, page)`` logged in with ``session``.

    The page has not navigated yet, so a test can add listeners or routes
    first. The caller closes the browser.
    """
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": width, "height": height})
    context.add_cookies([{"name": "sessionid", "value": session, "url": live_server.url}])
    return browser, context.new_page()


def open_page(pw, live_server, session, path, *, width=1280, height=800):
    """Like ``new_page``, then open ``path`` and wait for ``networkidle``."""
    browser, page = new_page(pw, live_server, session, width=width, height=height)
    page.goto(live_server.url + path)
    page.wait_for_load_state("networkidle")
    return browser, page
