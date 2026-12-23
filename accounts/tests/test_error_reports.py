import logging
from datetime import UTC, datetime, timedelta
from unittest import mock

import pytest
from django.core import mail
from django.core.exceptions import PermissionDenied, SuspiciousOperation
from django.http import Http404
from django.test import Client, override_settings
from django.urls import include, path

from accounts.models import Club, SiteFeedback

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1015")]

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


def boom(request, **kwargs):
    raise ValueError("kaboom hunter2secret")


def boom_long(request):
    raise ValueError("x " * 95 + request.POST["password"])


def boom_other(request, n=0):
    raise KeyError("other")


def not_found(request):
    raise Http404()


def forbidden(request):
    raise PermissionDenied()


def bad(request):
    raise SuspiciousOperation("bad")


urlpatterns = [
    path("boom/", boom),
    path("boom/<str:token>/", boom),
    path("c/<slug:slug>/boom/", boom),
    path("long/", boom_long),
    path("other/<int:n>/", boom_other),
    path("nf/", not_found),
    path("forbidden/", forbidden),
    path("bad/", bad),
    path("", include("config.urls")),
]


@pytest.fixture(autouse=True)
def _urls_and_clock():
    with override_settings(ROOT_URLCONF=__name__):
        with mock.patch("accounts.error_reports.timezone.now", return_value=NOW):
            yield


@pytest.fixture
def client():
    return Client(raise_request_exception=False)


def rows():
    return SiteFeedback.objects.filter(source="error")


def test_view_error_files_one_bug_row(client):
    club = Club.objects.create(name="Hall", slug="hall")
    with override_settings(APP_VERSION="v1"):
        resp = client.get("/c/hall/boom/")
    assert resp.status_code == 500
    assert b"ValueError" not in resp.content
    assert b"kaboom" not in resp.content
    row = rows().get()
    assert row.kind == "bug"
    assert row.club == club
    assert row.user is None
    assert row.error_count == 1
    assert row.app_version == "v1"
    assert row.page_url == "/c/hall/boom/"
    assert "ValueError" in row.body
    assert "accounts/tests/test_error_reports.py:" in row.body
    assert "in boom" in row.body
    assert "GET /c/hall/boom/" in row.body
    assert "Version v1" in row.body


def test_no_secret_is_stored(client):
    secret_path = "A1b2C3d4E5f6G7h8I9j0K1l2"
    client.cookies["sessionid"] = "cookiesecret99"
    client.post(
        f"/boom/{secret_path}/?q=querysecret77",
        {"password": "hunter2secret", "email": "me@example.com"},
    )
    row = rows().get()
    for field in ("body", "page_url", "error_key", "app_version"):
        text = getattr(row, field)
        for secret in (secret_path, "hunter2secret", "querysecret77", "cookiesecret99"):
            assert secret not in text
        assert "me@example.com" not in text
    assert "[token]" in row.page_url
    assert "[removed]" in row.body
    assert row.user is None


def test_same_error_twice_bumps_count(client):
    client.get("/boom/")
    first = rows().get()
    later = NOW + timedelta(minutes=5)
    with mock.patch("accounts.error_reports.timezone.now", return_value=later):
        client.get("/boom/")
    row = rows().get()
    assert row.pk == first.pk
    assert row.error_count == 2
    assert row.last_seen == later


def test_closed_report_new_version_files_new_row_linked(client):
    with override_settings(APP_VERSION="v1"):
        client.get("/boom/")
    old = rows().get()
    old.status = "closed"
    old.save()
    with override_settings(APP_VERSION="v2"):
        client.get("/boom/")
    new = rows().exclude(pk=old.pk).get()
    assert new.previous_report == old
    assert new.error_count == 1
    old.refresh_from_db()
    assert old.error_count == 1


def test_closed_report_same_version_only_bumps(client):
    with override_settings(APP_VERSION="v1"):
        client.get("/boom/")
        old = rows().get()
        old.status = "closed"
        old.save()
        client.get("/boom/")
    assert rows().count() == 1
    old.refresh_from_db()
    assert old.error_count == 2


def test_hourly_limit_stops_new_rows_but_bumps_known(client):
    for i in range(20):
        SiteFeedback.objects.create(body="x", source="error", error_key=f"k{i}", error_count=1)
    resp = client.get("/boom/")
    assert resp.status_code == 500
    assert rows().count() == 20
    SiteFeedback.objects.filter(error_key="k0").update(error_key="known")
    # A repeat of a known error still bumps its count.
    with mock.patch("accounts.error_reports._place", return_value=("x.py", 1, "f")):
        import hashlib

        key = hashlib.sha256(b"ValueError|x.py|1").hexdigest()
        SiteFeedback.objects.filter(error_key="known").update(error_key=key)
        client.get("/boom/")
    assert rows().count() == 20
    assert SiteFeedback.objects.get(error_key=key).error_count == 2


@pytest.mark.parametrize("url", ["/nf/", "/forbidden/", "/bad/"])
def test_client_errors_make_no_row(client, url):
    resp = client.get(url)
    assert resp.status_code in (400, 403, 404)
    assert rows().count() == 0


def test_demo_mode_makes_no_row(client):
    from django.test import RequestFactory

    from accounts.error_reports import file_error_report

    with override_settings(DEMO_MODE=True):
        try:
            raise ValueError("demo")
        except ValueError:
            file_error_report(request=RequestFactory().get("/boom/"))
    assert rows().count() == 0


def test_failed_write_is_logged_and_page_is_normal(client, caplog):
    with mock.patch.object(SiteFeedback.objects, "create", side_effect=RuntimeError("db down")):
        with caplog.at_level(logging.ERROR, logger="accounts.error_reports"):
            resp = client.get("/boom/")
    assert resp.status_code == 500
    assert b"kaboom" not in resp.content
    assert any(r.name == "accounts.error_reports" for r in caplog.records)
    assert rows().count() == 0
    assert mail.outbox == []


@pytest.mark.story("U1017")
def test_value_crossing_the_cut_leaves_no_part_in_the_report(client):
    secret = "zq9 vw8 kk7 secret"
    resp = client.post("/long/", {"password": secret})
    assert resp.status_code == 500
    row = rows().get()
    assert "zq9" not in row.body
    assert secret not in row.body
