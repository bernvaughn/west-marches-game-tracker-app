import datetime
from pathlib import Path

import pytest
from django.test import override_settings
from django.urls import reverse

from accounts.views import public
from core import changelog as cl

pytestmark = pytest.mark.story("U316")


def _write(root: Path, past="", entries=None, stamp=None):
    (root / "entries").mkdir(parents=True, exist_ok=True)
    (root / "past_releases.toml").write_text(past)
    for slug, body in (entries or {}).items():
        (root / "entries" / f"{slug}.toml").write_text(body)


PAST = """
[[release]]
version = "v1.0.0"
date = 2026-11-01

[[release.entries]]
summary = "First thing."

[[release]]
version = "v1.1.0"
date = 2026-11-08

[[release.entries]]
summary = "GM thing."
audience = "gm"

[[release.entries]]
summary = "Admin thing."
audience = "admin"
"""


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(public, "load_changelog", lambda: cl.load_changelog(tmp_path))
    return tmp_path


def _main(resp):
    html = resp.content.decode()
    return html[html.index("<main") : html.index("</main>")]


@pytest.mark.django_db
def test_anonymous_and_signed_in_can_read(root, client, player, login):
    _write(root, PAST)
    assert client.get(reverse("changelog")).status_code == 200
    assert login(player).get(reverse("changelog")).status_code == 200


@pytest.mark.django_db
def test_newest_first_with_dates(root, client):
    _write(root, PAST)
    html = client.get(reverse("changelog")).content.decode()
    assert html.index("v1.1.0") < html.index("v1.0.0")
    assert "Nov 8, 2026" in html
    assert "Not released yet" not in html


@pytest.mark.django_db
def test_unreleased_group_shows_with_entries(root, client):
    _write(root, PAST, {"soon": 'summary = "Coming soon."\n'})
    html = client.get(reverse("changelog")).content.decode()
    assert html.index("Not released yet") < html.index("v1.1.0")
    assert "Coming soon." in html


@pytest.mark.django_db
@override_settings(APP_VERSION="v1.0.0")
def test_running_version_is_marked(root, client):
    _write(root, PAST)
    main = _main(client.get(reverse("changelog")))
    assert main.count("You are on this version") == 1
    assert main.index("You are on this version") > main.index("v1.0.0")
    assert main.index("You are on this version") < main.index("First thing.")


@pytest.mark.django_db
def test_audience_badges(root, client):
    _write(root, PAST)
    main = _main(client.get(reverse("changelog")))
    assert main.count("Game masters") == 1
    assert main.count("Club admins") == 1


@pytest.mark.django_db
def test_summary_is_escaped(root, client):
    _write(root, PAST, {"x": 'summary = "<script>alert(1)</script>"\n'})
    html = client.get(reverse("changelog")).content.decode()
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


@pytest.mark.django_db
def test_bad_changelog_renders_error_line(root, client):
    _write(root, PAST, {"Bad_Slug": 'summary = "x"\n'})
    resp = client.get(reverse("changelog"))
    assert resp.status_code == 200
    assert "cannot be shown right now" in resp.content.decode()


@pytest.mark.django_db
@override_settings(APP_VERSION="v9.9.9")
def test_footer_version_links_to_changelog(client):
    html = client.get(reverse("about")).content.decode()
    assert f'<a href="{reverse("changelog")}" aria-label="What\'s new in v9.9.9">v9.9.9</a>' in html


@pytest.mark.django_db
@override_settings(APP_VERSION="")
def test_footer_without_version_links_whats_new(client):
    html = client.get(reverse("about")).content.decode()
    assert f'<a href="{reverse("changelog")}">What\'s new</a>' in html


@pytest.mark.django_db
def test_page_shows_no_club_data(root, club, player, login):
    _write(root, PAST)
    main = _main(login(player).get(reverse("changelog")))
    assert club.name not in main
    assert player.email not in main


@pytest.mark.django_db
def test_real_changelog_directory_renders(client):
    releases = cl.load_changelog()
    versions = [r.version for r in releases if r.version]
    assert "v0.1.1" in versions
    assert any(r.date == datetime.date(2026, 11, 21) for r in releases if r.version)
    resp = client.get(reverse("changelog"))
    assert resp.status_code == 200
    assert "v1.7.0" in resp.content.decode()
