from unittest import mock

import pytest
from django.core.exceptions import PermissionDenied, SuspiciousOperation
from django.db import OperationalError
from django.http import HttpResponse
from django.test import Client, RequestFactory
from django.urls import path
from django.views.defaults import server_error

from config import urls as root_urls


def _raise(exc):
    def view(request):
        raise exc

    return view


def _ok(request):
    return HttpResponse("ok")


urlpatterns = [
    path("test-errors/400/", _raise(SuspiciousOperation("bad"))),
    path("test-errors/403/", _raise(PermissionDenied())),
    path("test-errors/500/", _raise(RuntimeError("boom"))),
    path("test-errors/post/", _ok),
] + root_urls.urlpatterns

pytestmark = [
    pytest.mark.story("U444"),
    pytest.mark.urls("config.tests.test_error_pages"),
    pytest.mark.django_db,
]

CASES = [
    ("/test-errors/400/", 400, "400.html", "That request did not make sense."),
    ("/test-errors/403/", 403, "403.html", "You do not have access to this page."),
    ("/no-such-page-xyz/", 404, "404.html", "We could not find that page."),
]
SERVER_TEXT = "Something broke on our side. Try again in a minute."


@pytest.mark.parametrize(("url", "status", "template", "text"), CASES)
def test_error_page_renders_with_home_link(client, settings, url, status, template, text):
    settings.DEBUG = False
    response = client.get(url)
    assert response.status_code == status
    assert template in [t.name for t in response.templates]
    body = response.content.decode()
    assert text in body
    assert 'href="/"' in body


def test_csrf_failure_uses_themed_page(settings):
    settings.DEBUG = False
    client = Client(enforce_csrf_checks=True)
    response = client.post("/test-errors/post/")
    assert response.status_code == 403
    assert "403_csrf.html" in [t.name for t in response.templates]
    body = response.content.decode()
    assert "This form expired." in body
    assert 'href="/"' in body


def test_500_through_client(settings):
    settings.DEBUG = False
    client = Client(raise_request_exception=False)
    response = client.get("/test-errors/500/")
    assert response.status_code == 500
    body = response.content.decode()
    assert SERVER_TEXT in body
    assert 'href="/"' in body


def test_500_renders_without_database(django_assert_num_queries):
    request = RequestFactory().get("/")
    with (
        django_assert_num_queries(0),
        mock.patch(
            "django.db.backends.base.base.BaseDatabaseWrapper.cursor",
            side_effect=OperationalError,
        ),
    ):
        response = server_error(request)
    assert response.status_code == 500
    body = response.content.decode()
    assert SERVER_TEXT in body
    assert 'href="/"' in body
    assert "bootstrap.min.css" in body
