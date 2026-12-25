import datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts import approvals
from accounts.models import Membership
from player_characters.models import Character

pytestmark = pytest.mark.django_db


def _leave(club, user, reason="left"):
    Membership.objects.filter(user=user, club=club).update(
        deactivated_at=timezone.now(), deactivated_reason=reason
    )


def _chars(club, user, *names):
    owner = Membership.objects.get(user=user, club=club)
    return [Character.objects.create(club=club, owner=owner, name=n) for n in names]


def _count(rf, user, club):
    request = rf.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.filter(user=user, club=club).first()
    rows = {a.label: a.count for a in approvals.pending_approvals(request)}
    return rows.get("Characters of people who left")


@pytest.mark.story("U1400")
@pytest.mark.parametrize("reason", ["left", "removed"])
def test_admin_sees_count(rf, club, club_admin, player, reason):
    _chars(club, player, "Aria", "Bram")
    _leave(club, player, reason)
    assert _count(rf, club_admin, club) == 2


@pytest.mark.story("U1400")
def test_not_counted(rf, club, club_admin, game_master, player, other_player):
    dead, archived, _ = _chars(club, player, "Dead", "Old", "Fine")
    Character.objects.filter(pk=dead.pk).update(died_on=datetime.date(2024, 1, 1))
    Character.objects.filter(pk=archived.pk).update(archived_at=timezone.now())
    _chars(club, other_player, "Current")
    _leave(club, player)
    assert _count(rf, club_admin, club) == 1
    assert _count(rf, game_master, club) is None
    assert _count(rf, other_player, club) is None


@pytest.mark.story("U1401")
def test_people_filter_and_button(club, club_admin_client, player, other_player):
    _chars(club, player, "Aria", "Bram")
    _leave(club, player)
    url = reverse("accounts:index", args=[club.slug])
    html = club_admin_client.get(url + "?status=deactivated").content.decode()
    assert "Archive their characters (2)" in html
    assert "other@example.com" not in html and "Other" not in html.split("<tbody>")[1]


@pytest.mark.story("U1401")
def test_filter_ignored_for_non_admin(club, login, game_master, player):
    _leave(club, player)
    page = login(game_master).get(
        reverse("accounts:index", args=[club.slug]) + "?status=deactivated"
    )
    assert page.status_code == 200
    assert "Showing people who left" not in page.content.decode()


@pytest.mark.story("U1402")
def test_confirm_and_archive(rf, club, club_admin, club_admin_client, player):
    a, b = _chars(club, player, "Aria", "Bram")
    Character.objects.filter(pk=a.pk).update(shop_open=True)
    _leave(club, player)
    m = Membership.objects.get(user=player, club=club)
    url = reverse("accounts:member_archive_characters", args=[club.slug, m.pk])
    page = club_admin_client.get(url).content.decode()
    assert "Aria" in page and "Bram" in page
    resp = club_admin_client.post(url)
    assert resp.status_code == 302
    a.refresh_from_db()
    b.refresh_from_db()
    assert a.archived_at and b.archived_at and not a.shop_open
    assert _count(rf, club_admin, club) is None  # a zero row is hidden


@pytest.mark.story("U1402")
def test_archive_permissions(club, login, game_master, club_admin_client, player, other_player):
    _chars(club, player, "Aria")
    m = Membership.objects.get(user=player, club=club)
    url = reverse("accounts:member_archive_characters", args=[club.slug, m.pk])
    assert club_admin_client.get(url).status_code == 404  # still active
    _leave(club, player)
    assert login(game_master).get(url).status_code == 403


@pytest.mark.story("U1403")
def test_deactivate_message_links(club, club_admin_client, player, other_player):
    _chars(club, player, "Aria")
    for user, expect in ((player, True), (other_player, False)):
        m = Membership.objects.get(user=user, club=club)
        resp = club_admin_client.post(
            reverse("accounts:member_deactivate", args=[club.slug, m.pk]),
            {"reason": "removed", "note": ""},
            follow=True,
        )
        archive_url = reverse("accounts:member_archive_characters", args=[club.slug, m.pk])
        assert (archive_url in resp.content.decode()) is expect
