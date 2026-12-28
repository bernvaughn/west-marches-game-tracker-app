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


def context_page(
    browser,
    live_server,
    session,
    *,
    width=1280,
    height=800,
    color_scheme=None,
    java_script_enabled=True,
):
    """Open a new context in ``browser``, logged in with ``session``, and return its page."""
    options = {"viewport": {"width": width, "height": height}}
    if color_scheme is not None:
        options["color_scheme"] = color_scheme
    if not java_script_enabled:
        options["java_script_enabled"] = False
    context = browser.new_context(**options)
    context.add_cookies([{"name": "sessionid", "value": session, "url": live_server.url}])
    return context.new_page()


def new_page(
    pw,
    live_server,
    session,
    *,
    width=1280,
    height=800,
    color_scheme=None,
    java_script_enabled=True,
):
    """Launch Chromium and return ``(browser, page)`` logged in with ``session``.

    The page has not navigated yet, so a test can add listeners or routes
    first. The caller closes the browser.
    """
    browser = pw.chromium.launch()
    page = context_page(
        browser,
        live_server,
        session,
        width=width,
        height=height,
        color_scheme=color_scheme,
        java_script_enabled=java_script_enabled,
    )
    return browser, page


def open_page(
    pw,
    live_server,
    session,
    path,
    *,
    width=1280,
    height=800,
    color_scheme=None,
    java_script_enabled=True,
):
    """Like ``new_page``, then open ``path`` and wait for ``networkidle``."""
    browser, page = new_page(
        pw,
        live_server,
        session,
        width=width,
        height=height,
        color_scheme=color_scheme,
        java_script_enabled=java_script_enabled,
    )
    page.goto(live_server.url + path)
    page.wait_for_load_state("networkidle")
    return browser, page
