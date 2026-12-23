"""in_place_or_redirect answers htmx in place and falls back to a redirect (U962)."""

import json

import pytest
from django.contrib.messages import get_messages
from django.contrib.messages.storage.fallback import FallbackStorage
from django.test import RequestFactory

from accounts.htmx import in_place_or_redirect

pytestmark = pytest.mark.story("U962")


def _request(htmx):
    request = RequestFactory().post("/x/", HTTP_HX_REQUEST="true" if htmx else None)
    request.session = {}
    request._messages = FallbackStorage(request)
    return request


def test_htmx_answers_204_with_triggers():
    request = _request(True)
    response = in_place_or_redirect(
        request, "/next/", message="Bought a rope.", events=("shopStockChanged", "walletChanged")
    )
    assert response.status_code == 204
    assert "Location" not in response
    assert "HX-Redirect" not in response
    assert json.loads(response["HX-Trigger"]) == {
        "appModalClose": True,
        "toast": {"message": "Bought a rope.", "type": "success"},
        "shopStockChanged": True,
        "walletChanged": True,
    }
    assert list(get_messages(request)) == []


def test_htmx_error_level_uses_danger_toast():
    response = in_place_or_redirect(_request(True), "/next/", message="No.", level="error")
    assert json.loads(response["HX-Trigger"])["toast"] == {"message": "No.", "type": "danger"}


def test_plain_request_flashes_and_redirects():
    request = _request(False)
    response = in_place_or_redirect(request, "/next/", message="Sold.", level="warning")
    assert response.status_code == 302
    assert response["Location"] == "/next/"
    assert "HX-Trigger" not in response
    stored = list(get_messages(request))
    assert [(m.level_tag, m.message) for m in stored] == [("warning", "Sold.")]


def test_unknown_level_raises():
    with pytest.raises(ValueError):
        in_place_or_redirect(_request(True), "/next/", message="x", level="loud")
