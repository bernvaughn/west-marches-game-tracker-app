from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from core.models import ClubExport

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(club):
    user = User.objects.create_user("owner@example.com", password="pw", display_name="Owner")
    Membership.objects.create(user=user, club=club, is_club_admin=True)
    club.owner = user
    club.save(update_fields=["owner"])
    return user


def page(club):
    return reverse("accounts:club_export", args=[club.slug])


def download(club, export):
    return reverse("accounts:club_export_download", args=[club.slug, export.pk])


def ready(club, **kw):
    now = timezone.now()
    values = {
        "status": "ready",
        "content": b"PK-zip",
        "size_bytes": 6,
        "finished_at": now,
        "expires_at": now + timedelta(days=7),
    }
    values.update(kw)
    return ClubExport.objects.create(club=club, **values)


@pytest.mark.story("U594")
def test_owner_and_site_admin_reach_page(login, club, owner, site_admin):
    assert login(owner).get(page(club)).status_code == 200
    assert login(site_admin).get(page(club)).status_code == 200


@pytest.mark.story("U594")
def test_others_get_403(login, club, owner, club_admin, game_master, player):
    for user in (club_admin, game_master, player):
        client = login(user)
        assert client.get(page(club)).status_code == 403
        assert client.post(page(club)).status_code == 403
    export = ready(club)
    assert login(club_admin).get(download(club, export)).status_code == 403


@pytest.mark.story("U594")
def test_post_makes_one_export_at_a_time(login, club, owner):
    client = login(owner)
    assert client.post(page(club)).status_code == 302
    assert ClubExport.objects.filter(club=club).count() == 1
    response = client.post(page(club), follow=True)
    assert ClubExport.objects.filter(club=club).count() == 1
    assert "already waiting" in response.content.decode()
    body = response.content.decode()
    assert "hx-trigger" in body
    assert "disabled" in body


@pytest.mark.story("U594")
def test_idle_page_does_not_poll(login, club, owner):
    body = login(owner).get(page(club)).content.decode()
    assert "hx-trigger" not in body
    assert "No exports yet." in body


@pytest.mark.story("U594")
def test_download_ready_export(login, club, owner):
    export = ready(club)
    response = login(owner).get(download(club, export))
    assert response.status_code == 200
    assert response["Content-Type"] == "application/zip"
    day = timezone.localdate(export.finished_at).isoformat()
    assert response["Content-Disposition"] == (
        f'attachment; filename="{club.slug}-export-{day}.zip"'
    )
    assert response.content == b"PK-zip"
    assert download(club, export) in login(owner).get(page(club)).content.decode()


@pytest.mark.story("U596")
def test_download_404_when_expired_or_not_ready(login, club, owner):
    client = login(owner)
    past = timezone.now() - timedelta(minutes=1)
    cases = [
        ClubExport.objects.create(club=club),
        ready(club, status="expired", content=None),
        ready(club, expires_at=past),
    ]
    for export in cases:
        assert client.get(download(club, export)).status_code == 404
    assert download(club, cases[2]) not in client.get(page(club)).content.decode()


@pytest.mark.story("U596")
def test_download_404_for_other_club(login, club, owner):
    other = Club.objects.create(name="Other", slug="other-club")
    export = ready(other)
    assert login(owner).get(download(club, export)).status_code == 404


@pytest.mark.story("U594")
def test_settings_card_only_for_owner_and_site_admin(login, club, owner, club_admin, site_admin):
    url = reverse("accounts:club_settings", args=[club.slug])
    assert "Export this club" in login(owner).get(url).content.decode()
    assert "Export this club" in login(site_admin).get(url).content.decode()
    assert "Export this club" not in login(club_admin).get(url).content.decode()
