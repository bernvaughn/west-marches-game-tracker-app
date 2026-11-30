"""Browser tests for OAuth consent page CSP form-action fix.

These tests verify that Approve and Deny buttons work correctly in Chromium
under the real CSP (not the permissive test settings). They start a stub
HTTP server on a different port (different origin) to serve as the redirect
target, register an OAuth app with that redirect URI, and click Approve/Deny
to verify the redirect happens without CSP violations.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import pytest
from django.test import Client
from oauth2_provider.models import get_application_model
from playwright.sync_api import expect


class _StubHandler(BaseHTTPRequestHandler):
    """HTTP handler that records the callback query params."""

    received = {}

    def do_GET(self):
        parsed = urlparse(self.path)
        _StubHandler.received = parse_qs(parsed.query)
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"OK")

    def log_message(self, format, *args):
        # Suppress default log messages
        pass


@pytest.fixture(scope="module")
def stub_server():
    """Start a stub HTTP server on a random port and return its URL."""
    server = HTTPServer(("127.0.0.1", 0), _StubHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}/cb"
    server.shutdown()
    server.server_close()


@pytest.fixture
def oauth_app(game_master, stub_server):
    """Register an OAuth app with the stub server as redirect_uri."""
    client = Client()
    client.force_login(game_master)
    body = {
        "client_name": "Browser Test Agent",
        "redirect_uris": [stub_server],
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
    }
    reg = client.post("/oauth/register/", json.dumps(body), content_type="application/json")
    assert reg.status_code == 201
    data = reg.json()
    app = get_application_model().objects.get(client_id=data["client_id"])
    return app


def _session_id(user):
    """Log in server-side and return the session cookie for Playwright."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


@pytest.fixture
def consent_page(game_master, oauth_app, club, stub_server, live_server):
    """Open the consent page in a logged-in browser page."""
    import base64
    import hashlib

    from playwright.sync_api import sync_playwright

    VERIFIER = "v" * 64
    CHALLENGE = (
        base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()
    )

    session_id = _session_id(game_master)
    params = {
        "response_type": "code",
        "client_id": oauth_app.client_id,
        "redirect_uri": stub_server,
        "scope": "mcp",
        "state": "xyz",
        "code_challenge": CHALLENGE,
        "code_challenge_method": "S256",
        "resource": "http://testserver/mcp",
    }
    from urllib.parse import urlencode

    url = live_server.url + "/oauth/authorize/?" + urlencode(params)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        contexts = []

        def open_page():
            context = browser.new_context(viewport={"width": 1280, "height": 800})
            contexts.append(context)
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()

            # Capture console messages for CSP violations
            page.on("console", lambda msg: print(f"CONSOLE: {msg.text}"))
            page.on("pageerror", lambda err: print(f"PAGE ERROR: {err}"))

            page.goto(url)
            page.wait_for_load_state("networkidle")
            return page

        try:
            yield open_page
        finally:
            for context in contexts:
                context.close()
            browser.close()


@pytest.mark.browser
def test_consent_approve_redirects_to_stub(consent_page, stub_server, oauth_app):
    """Clicking Approve redirects to the registered redirect_uri with code."""
    from urllib.parse import parse_qs, urlparse

    _StubHandler.received.clear()

    page = consent_page()

    # Click Approve button
    approve_btn = page.locator('button[name="allow"][value="true"]')
    expect(approve_btn).to_be_visible()
    approve_btn.click()

    # Wait for navigation to the stub server
    page.wait_for_url(f"{stub_server}?*")

    # Verify the stub received the code
    parsed = urlparse(page.url)
    assert parsed.scheme == "http"
    assert parsed.netloc == urlparse(stub_server).netloc
    params = parse_qs(parsed.query)
    assert "code" in params
    assert "state" in params
    assert params["state"] == ["xyz"]

    # Verify no CSP console error
    # (If there was a CSP violation, the navigation would be blocked)


@pytest.mark.browser
def test_consent_deny_redirects_to_stub_with_error(consent_page, stub_server, oauth_app):
    """Clicking Deny redirects to the registered redirect_uri with error."""
    from urllib.parse import parse_qs, urlparse

    _StubHandler.received.clear()

    page = consent_page()

    # Click Deny button
    deny_btn = page.locator('button:has-text("Deny")')
    expect(deny_btn).to_be_visible()
    deny_btn.click()

    # Wait for navigation to the stub server
    page.wait_for_url(f"{stub_server}?*")

    # Verify the stub received the error
    parsed = urlparse(page.url)
    assert parsed.scheme == "http"
    assert parsed.netloc == urlparse(stub_server).netloc
    params = parse_qs(parsed.query)
    assert "error" in params
    assert params["error"] == ["access_denied"]
    assert "state" in params
    assert params["state"] == ["xyz"]

    # Verify no CSP console error
