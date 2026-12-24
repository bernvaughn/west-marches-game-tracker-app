import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from player_characters.models import Character

pytestmark = pytest.mark.django_db

HOME = "/c/club-a/"


def _make(club, owner, levels, **extra):
    member = Membership.objects.get(user=owner, club=club)
    for i, level in enumerate(levels):
        Character.objects.create(
            club=club, owner=member, name=f"PC{i}{extra.get('tag', '')}", level=level
        )


def _dismiss():
    return reverse("accounts:dismiss_home_notice", args=["club-a", "starting_level"])


def _setup(club, player, levels):
    club.starting_level = 1
    club.save()
    _make(club, player, levels)


@pytest.mark.story("U1116")
def test_admin_sees_notice_with_typical_level(club, club_admin, player, login):
    _setup(club, player, [3, 3, 5, 1])
    html = login(club_admin).get(HOME).content.decode()
    assert 'id="starting-level-notice"' in html
    assert "typical character is level 3" in html
    assert "#starting-level" in html


@pytest.mark.story("U1116")
def test_hidden_at_exactly_half(club, club_admin, player, login):
    _setup(club, player, [3, 3, 1, 1])
    assert "starting-level-notice" not in login(club_admin).get(HOME).content.decode()


@pytest.mark.story("U1118")
def test_hidden_from_player_and_gm(club, game_master, player, login):
    _setup(club, player, [3, 3, 3])
    for user in (player, game_master):
        assert "starting-level-notice" not in login(user).get(HOME).content.decode()


@pytest.mark.story("U1116")
def test_archived_dead_and_deactivated_not_counted(club, club_admin, player, login):
    _setup(club, player, [1, 1, 5])
    Character.objects.filter(name="PC2").update(archived_at=timezone.now())
    _make(club, player, [5, 5], tag="x")
    Character.objects.filter(name__endswith="x").update(died_on=timezone.localdate())
    assert "starting-level-notice" not in login(club_admin).get(HOME).content.decode()


@pytest.mark.story("U1117")
def test_dismiss_stamps_club_once_and_hides(club, club_admin, player, login):
    _setup(club, player, [3, 3, 3])
    client = login(club_admin)
    assert client.post(_dismiss()).status_code == 302
    club.refresh_from_db()
    first = club.starting_level_notice_done_at
    assert first is not None
    client.post(_dismiss())
    club.refresh_from_db()
    assert club.starting_level_notice_done_at == first
    assert "starting-level-notice" not in client.get(HOME).content.decode()


@pytest.mark.story("U1118")
def test_player_dismiss_refused(club, player, login):
    assert login(player).post(_dismiss()).status_code == 403
    club.refresh_from_db()
    assert club.starting_level_notice_done_at is None


@pytest.mark.story("U1117")
def test_saving_starting_level_card_hides_notice(club, club_admin, player, login):
    _setup(club, player, [3, 3, 3])
    client = login(club_admin)
    url = reverse("accounts:club_settings", args=["club-a"])
    resp = client.post(url, {"form": "starting_level", "starting_level": 2})
    assert resp.status_code == 302
    club.refresh_from_db()
    assert club.starting_level == 2
    assert club.starting_level_notice_done_at is not None


@pytest.mark.story("U1116")
def test_characters_without_a_level_are_ignored(club, club_admin, player, login):
    _setup(club, player, [3, 3])
    _make(club, player, [None], tag="n")
    assert login(club_admin).get(HOME).status_code == 200
