import uuid
from datetime import timedelta

import pytest
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from sandbox.models import DemoSandbox

HOME = "/"


def _sandbox(slot=1, claimed_ago=timedelta(minutes=5), seen_ago=timedelta(seconds=5), **kw):
    tag = uuid.uuid4().hex[:8]
    club = Club.objects.create(name=f"Demo {tag}", slug=f"demo-{tag}")
    visitor = User.objects.create_user(f"v{tag}@example.com", password="pw", display_name="V")
    Membership.objects.create(user=visitor, club=club)
    now = timezone.now()
    kw.setdefault("claimed_at", now - claimed_ago)
    kw.setdefault("last_seen_at", now - seen_ago)
    return DemoSandbox.objects.create(slot=slot, club=club, visitor=visitor, **kw)


def _client(client, sandbox):
    client.force_login(sandbox.visitor)
    return client


@pytest.fixture
def demo():
    with override_settings(DEMO_MODE=True):
        yield


@pytest.mark.story("U340")
@pytest.mark.django_db
def test_demo_off_changes_nothing(client, player):
    sandbox = _sandbox(seen_ago=timedelta(hours=3))
    seen = sandbox.last_seen_at
    assert client.get(HOME).status_code == 302
    assert "/accounts/login" in client.get(HOME)["Location"]
    client.force_login(player)
    response = client.get(HOME, follow=True)
    assert response.status_code == 200
    assert response.context["demo_sandbox"] is None
    assert b"End demo now" not in response.content
    client.force_login(sandbox.visitor)
    client.get(HOME)
    sandbox.refresh_from_db()
    assert sandbox.last_seen_at == seen
    assert sandbox.ended_at is None


@pytest.mark.story("U342")
@pytest.mark.django_db
@pytest.mark.parametrize(
    "claimed,seen",
    [
        (timedelta(minutes=90), timedelta(minutes=61)),
        (timedelta(hours=24, minutes=1), timedelta(seconds=1)),
    ],
)
def test_expired_sandbox_logs_out(client, demo, claimed, seen):
    sandbox = _sandbox(claimed_ago=claimed, seen_ago=seen)
    response = _client(client, sandbox).get(HOME)
    assert response.status_code == 200
    assert "sandbox/expired.html" in [t.name for t in response.templates]
    assert b"Start a new demo" in response.content
    assert "_auth_user_id" not in client.session
    sandbox.refresh_from_db()
    assert sandbox.ended_at is not None


@pytest.mark.story("U342")
@pytest.mark.django_db
def test_last_seen_updates_once_a_minute(client, demo):
    sandbox = _sandbox(seen_ago=timedelta(seconds=30))
    seen = sandbox.last_seen_at
    _client(client, sandbox).get(HOME)
    sandbox.refresh_from_db()
    assert sandbox.last_seen_at == seen
    DemoSandbox.objects.filter(pk=sandbox.pk).update(
        last_seen_at=timezone.now() - timedelta(minutes=2)
    )
    client.get(HOME)
    sandbox.refresh_from_db()
    assert timezone.now() - sandbox.last_seen_at < timedelta(seconds=10)


@pytest.mark.story("U340")
@pytest.mark.django_db
def test_live_sandbox_shows_banner(client, demo):
    sandbox = _sandbox()
    response = _client(client, sandbox).get(HOME, follow=True)
    assert response.context["demo_sandbox"] == sandbox
    html = response.content.decode()
    assert "This is a demo" in html
    assert "1 hour" in html
    assert "End demo now" in html
    ends = sandbox.claimed_at + timedelta(hours=24)
    assert response.context["demo_ends_at"] == ends


@pytest.mark.story("U342")
@pytest.mark.django_db
def test_end_demo(client, demo):
    sandbox = _sandbox()
    _client(client, sandbox)
    assert client.get(reverse("sandbox:end")).status_code == 405
    response = client.post(reverse("sandbox:end"))
    assert response.status_code == 302
    assert response["Location"] == reverse("sandbox:landing")
    sandbox.refresh_from_db()
    assert sandbox.ended_at is not None
    assert "_auth_user_id" not in client.session
    assert client.get(HOME)["Location"] == reverse("sandbox:landing")


@pytest.mark.story("U342")
@pytest.mark.django_db
def test_end_404_when_off(client):
    assert client.post(reverse("sandbox:end")).status_code == 404


@pytest.mark.story("U340")
@pytest.mark.django_db
@pytest.mark.parametrize("path", [HOME, "/accounts/login/", "/nowhere/at/all/"])
@pytest.mark.parametrize("who", ["anon", "player"])
def test_no_sandbox_redirects(client, demo, player, path, who):
    if who == "player":
        client.force_login(player)
    response = client.get(path)
    assert response.status_code == 302
    assert response["Location"] == reverse("sandbox:landing")
    assert "_auth_user_id" not in client.session


@pytest.mark.story("U340")
@pytest.mark.django_db
def test_no_sandbox_redirects_club_home(client, demo, club):
    response = client.get(f"/{club.slug}/")
    assert response["Location"] == reverse("sandbox:landing")


@pytest.mark.story("U340")
@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/healthz", "/favicon.ico", "/static/nothing.css", "/robots.txt"])
def test_anonymous_paths_not_redirected(client, demo, path):
    response = client.get(path)
    assert response.get("Location") != reverse("sandbox:landing")


@pytest.mark.story("U340")
@pytest.mark.django_db
def test_landing_not_redirected(client, demo):
    assert client.get(reverse("sandbox:landing")).status_code == 200


@pytest.mark.story("U340")
@pytest.mark.django_db
def test_htmx_gets_hx_redirect(client, demo):
    response = client.get(HOME, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert response["HX-Redirect"] == reverse("sandbox:landing")


@pytest.mark.story("U340")
@pytest.mark.django_db
def test_cookies_have_no_domain(client, demo, settings):
    settings.SESSION_COOKIE_DOMAIN = None
    settings.CSRF_COOKIE_DOMAIN = None
    sandbox = _sandbox()
    response = _client(client, sandbox).get(HOME, follow=True)
    assert response.cookies[settings.CSRF_COOKIE_NAME]["domain"] == ""
    response = client.post(reverse("sandbox:end"))
    assert response.cookies[settings.SESSION_COOKIE_NAME]["domain"] == ""
