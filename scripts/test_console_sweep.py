"""Browser guard: no page may log a console error. Run with `pytest -m browser`."""

import pytest


def test_parse_demo_password_valid():
    """Test that parse_demo_password extracts the password from seed_demo output."""
    from scripts.screenshots import parse_demo_password

    stdout = "Some output\nPassword for all: my-secret-password\nMore output"
    assert parse_demo_password(stdout) == "my-secret-password"


def test_parse_demo_password_missing():
    """Test that parse_demo_password raises when the password line is missing."""
    from scripts.screenshots import parse_demo_password

    stdout = "Some output\nNo password line here\nMore output"
    with pytest.raises(RuntimeError, match="Failed to extract demo password"):
        parse_demo_password(stdout)


@pytest.mark.browser
def test_no_console_errors_on_any_page():
    from scripts.console_sweep import sweep

    problems = sweep()
    assert not problems, "\n".join(problems)


@pytest.mark.browser
def test_sweep_starts_logs_in_and_resolves_pages():
    """Test that the sweep can start, log in, and resolve pages.

    Uses a club_admin page (accounts-index-club-admin) which requires login
    with the demo password. This exercises the full login and page resolution
    path for roles created by extra_fixtures(), whose password must match
    the demo password from seed_demo.
    """
    from scripts.console_sweep import sweep

    problems = sweep("accounts-index-club-admin", 1280)
    assert not problems, "\n".join(problems)


AXE_URL = "https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.10.2/axe.min.js"
AXE_CONTRAST_JS = (
    "() => axe.run(document, {runOnly: {type: 'rule', values: ['color-contrast']}})"
    ".then(r => r.violations)"
)


@pytest.mark.story("U502")
@pytest.mark.browser
@pytest.mark.parametrize("width", [1280, 390])
def test_design_page_axe_contrast(transactional_db, live_server, site_admin, width):
    """No inline <code> on /site/design/ fails axe color-contrast (B-08)."""
    from django.test import Client
    from playwright.sync_api import sync_playwright

    client = Client()
    client.force_login(site_admin)
    session_id = client.cookies["sessionid"].value

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            # bypass_csp lets the axe script load despite script-src 'self'.
            context = browser.new_context(viewport={"width": width, "height": 800}, bypass_csp=True)
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            response = page.goto(f"{live_server.url}/site/design/", wait_until="networkidle")
            assert response is not None and response.status == 200
            assert page.url.split("?")[0].endswith("/site/design/"), page.url
            page.add_script_tag(url=AXE_URL)
            violations = page.evaluate(AXE_CONTRAST_JS)
        finally:
            browser.close()

    code_nodes = [
        node["html"]
        for violation in violations
        for node in violation.get("nodes", [])
        if node.get("html", "").startswith("<code")
    ]
    assert not code_nodes, f"{len(code_nodes)} <code> contrast violations at {width}px:\n" + (
        "\n".join(code_nodes[:10])
    )
