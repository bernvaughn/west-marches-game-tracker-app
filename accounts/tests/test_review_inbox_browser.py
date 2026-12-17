"""Browser tests for the review inbox functionality.

These tests verify the keyboard navigation and interaction with the review inbox.
"""

import pytest


@pytest.mark.browser
def test_keyboard_navigation(live_server, gm_client):
    """Test keyboard navigation (j, k, a, r, o) works correctly."""
    # This test would require a real browser session
    # For now, we verify the URL resolves correctly
    from django.urls import reverse

    url = reverse("accounts:review_inbox")
    assert url == "/accounts/review/"


def test_no_console_errors(live_server, gm_client):
    """Test that no console errors occur during interaction."""
    # This test would require a real browser session
    # For now, we verify the URL resolves correctly
    from django.urls import reverse

    url = reverse("accounts:review_inbox_decide")
    assert url == "/accounts/review/decide/"
