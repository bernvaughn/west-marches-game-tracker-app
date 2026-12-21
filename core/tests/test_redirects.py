import pytest
from django.test import RequestFactory
from django.urls import reverse

from accounts.two_factor import safe_next
from core.redirects import safe_next_url
from items.views.views import _safe_next

pytestmark = pytest.mark.story("U401")

rf = RequestFactory()


@pytest.mark.parametrize("target", ["", "  ", None])
def test_blank_gives_none(target):
    assert safe_next_url(rf.get("/"), target) is None


def test_relative_path_comes_back():
    assert safe_next_url(rf.get("/"), "/a/b?x=1") == "/a/b?x=1"


def test_target_is_stripped():
    assert safe_next_url(rf.get("/"), "  /a/  ") == "/a/"


def test_same_host_plain_request():
    assert safe_next_url(rf.get("/"), "http://testserver/x") == "http://testserver/x"


def test_same_host_secure_request():
    assert safe_next_url(rf.get("/", secure=True), "https://testserver/x") == (
        "https://testserver/x"
    )


@pytest.mark.parametrize("target", ["https://evil.example/", "//evil.example"])
def test_other_host_gives_none(target):
    assert safe_next_url(rf.get("/"), target) is None


def test_http_on_secure_request_gives_none():
    assert safe_next_url(rf.get("/", secure=True), "http://testserver/x") is None


def test_javascript_gives_none():
    assert safe_next_url(rf.get("/"), "javascript:alert(1)") is None


def test_two_factor_safe_next_falls_back():
    request = rf.post("/", {"next": "https://evil.example/"})
    assert safe_next(request) == reverse("home")
    assert safe_next(request, default="site_clubs") == reverse("site_clubs")


def test_items_safe_next_rejects_off_site():
    assert _safe_next(rf.get("/", {"next": "https://evil.example/"})) is None
