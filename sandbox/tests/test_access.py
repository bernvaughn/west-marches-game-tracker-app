import uuid

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from sandbox.models import DemoSandbox

NOT_IN_DEMO = "sandbox/not_in_demo.html"


@pytest.fixture
def demo(settings):
    settings.DEMO_MODE = True
    for name in ("DEMO_REQUESTS_PER_MINUTE", "DEMO_POSTS_PER_MINUTE"):
        setattr(settings, name, 100000)
    return settings


def _sandbox(slot, claimed=True):
    tag = uuid.uuid4().hex[:8]
    club = Club.objects.create(name=f"Demo {tag}", slug=f"demo-{tag}")
    visitor = User.objects.create_user(f"v{tag}@example.com", password="pw", display_name="V")
    Membership.objects.create(user=visitor, club=club)
    now = timezone.now()
    return DemoSandbox.objects.create(
        slot=slot,
        club=club,
        visitor=visitor,
        claimed_at=now if claimed else None,
        last_seen_at=now,
    )


def _templates(response):
    return [t.name for t in response.templates]


BLOCKED = [
    ("admin:index", {}),
    ("mcp", {}),
    ("oauth2_provider:oauth-server-metadata", {}),
    ("oauth2_provider:authorize", {}),
    ("play_sessions_public:feed", {"token": "abc"}),
    ("characters:print_items", {"pk": 1}),
    ("play_sessions:report_csv", {}),
    ("feedback_new", {}),
    ("accounts:message_new", {}),
    ("accounts:stock_request_new", {}),
    ("newsletter:archive", {}),
    ("login", {}),
    ("password_change", {}),
    ("mail_public:forgot_password", {}),
    ("mail:change_email", {}),
    ("mail:preferences", {}),
    ("accounts:club_settings", {}),
    ("accounts:index", {}),
    ("site_clubs", {}),
    ("agent_access:index", {}),
]


def _url(name, extra, club):
    try:
        return reverse(name, kwargs=dict(extra))
    except Exception:
        return reverse(name, kwargs={"club_slug": club.slug, **extra})


@pytest.mark.story("U344")
@pytest.mark.django_db
@pytest.mark.parametrize("name,extra", BLOCKED)
def test_blocked_pages_answer_404(client, demo, name, extra):
    sandbox = _sandbox(1)
    client.force_login(sandbox.visitor)
    response = client.get(_url(name, extra, sandbox.club))
    assert response.status_code == 404
    assert NOT_IN_DEMO in _templates(response)


@pytest.mark.story("U344")
@pytest.mark.django_db
def test_allowed_pages_are_not_blocked(client, demo):
    sandbox = _sandbox(1)
    client.force_login(sandbox.visitor)
    for name in ("club_home", "accounts:player_dashboard"):
        response = client.get(reverse(name, kwargs={"club_slug": sandbox.club.slug}))
        assert NOT_IN_DEMO not in _templates(response)


@pytest.mark.story("U344")
@pytest.mark.django_db
@pytest.mark.parametrize("name", ["club_home", "shops:index"])
def test_visitor_cannot_reach_another_visitors_club(client, demo, name):
    a, b = _sandbox(1), _sandbox(2)
    client.force_login(a.visitor)
    response = client.get(reverse(name, kwargs={"club_slug": b.club.slug}))
    assert response.status_code == 404


@pytest.mark.story("U344")
@pytest.mark.django_db
def test_robots_txt(client, demo):
    response = client.get("/robots.txt")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/plain")
    assert response.content.decode() == "User-agent: *\nDisallow: /\n"
    assert response["X-Robots-Tag"] == "noindex, nofollow"


@pytest.mark.story("U344")
@pytest.mark.django_db
def test_robots_txt_for_visitor(client, demo):
    sandbox = _sandbox(1)
    client.force_login(sandbox.visitor)
    response = client.get("/robots.txt")
    assert response.status_code == 200
    assert response.content.decode() == "User-agent: *\nDisallow: /\n"


@pytest.mark.story("U344")
@pytest.mark.django_db
def test_noindex_header_on_allowed_and_blocked(client, demo):
    sandbox = _sandbox(1)
    client.force_login(sandbox.visitor)
    allowed = client.get(reverse("club_home", kwargs={"club_slug": sandbox.club.slug}))
    blocked = client.get(reverse("accounts:index", kwargs={"club_slug": sandbox.club.slug}))
    assert allowed["X-Robots-Tag"] == "noindex, nofollow"
    assert blocked["X-Robots-Tag"] == "noindex, nofollow"


@pytest.mark.story("U344")
def test_demo_off_changes_nothing(client, club, player, settings):
    assert settings.DEMO_MODE is False
    robots = client.get("/robots.txt")
    assert robots.status_code == 404
    assert "X-Robots-Tag" not in robots
    login = client.get(reverse("login"))
    assert login.status_code == 200
    assert "X-Robots-Tag" not in login
    client.force_login(player)
    dash = client.get(reverse("accounts:player_dashboard", kwargs={"club_slug": club.slug}))
    assert dash.status_code == 200
    assert NOT_IN_DEMO not in _templates(dash)
