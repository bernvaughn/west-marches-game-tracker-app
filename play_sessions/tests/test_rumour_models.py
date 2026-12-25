import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from accounts.models import Membership
from map.models import HexMap, Location, Tile
from play_sessions import core
from play_sessions.models import Rumour, RumourInterest
from quests.models import Quest

pytestmark = pytest.mark.django_db


def _location(club, name="Inn"):
    hex_map = HexMap.objects.create(club=club, name=f"Map {name}")
    tile = Tile.objects.filter(map=hex_map).first() or Tile.objects.create(map=hex_map, q=0, r=0)
    return Location.objects.create(tile=tile, name=name)


def _member(user, club):
    return Membership.objects.get(user=user, club=club)


@pytest.mark.story("U521")
def test_for_club_excludes_other_club(club, other_club):
    mine = Rumour.objects.create(club=club, text="Mine")
    Rumour.objects.create(club=other_club, text="Theirs")
    assert list(Rumour.objects.for_club(club)) == [mine]


@pytest.mark.story("U521")
def test_new_rumour_is_open_and_newest_first(club):
    first = Rumour.objects.create(club=club, text="First")
    second = Rumour.objects.create(club=club, text="Second")
    assert first.closed is False
    assert list(Rumour.objects.filter(club=club)) == [second, first]


@pytest.mark.story("U521")
def test_clean_accepts_same_club_location_and_quest(club):
    quest = Quest.objects.create(club=club, name="Q")
    rumour = Rumour(club=club, text="Ok", location=_location(club), quest=quest)
    rumour.full_clean()


@pytest.mark.story("U521")
def test_clean_rejects_other_club_location(club, other_club):
    rumour = Rumour(club=club, text="Bad", location=_location(other_club))
    with pytest.raises(ValidationError) as exc:
        rumour.full_clean()
    assert "location" in exc.value.error_dict


@pytest.mark.story("U521")
def test_clean_rejects_other_club_quest(club, other_club):
    quest = Quest.objects.create(club=other_club, name="Q")
    rumour = Rumour(club=club, text="Bad", quest=quest)
    with pytest.raises(ValidationError) as exc:
        rumour.full_clean()
    assert "quest" in exc.value.error_dict


@pytest.mark.story("U521")
def test_deleting_links_keeps_rumour(club, game_master):
    location = _location(club)
    quest = Quest.objects.create(club=club, name="Q")
    rumour = Rumour.objects.create(
        club=club, text="Hook", location=location, quest=quest, created_by=game_master
    )
    location.delete()
    quest.delete()
    game_master.delete()
    rumour.refresh_from_db()
    assert rumour.location is None
    assert rumour.quest is None
    assert rumour.created_by is None


@pytest.mark.story("U521")
def test_features_include_rumours_and_lineup():
    assert "rumours" in core.FEATURES
    assert "lineup" in core.FEATURES


@pytest.mark.story("U522")
def test_member_marks_rumour_only_once(club, player):
    rumour = Rumour.objects.create(club=club, text="Hook")
    member = _member(player, club)
    RumourInterest.objects.create(rumour=rumour, membership=member)
    with pytest.raises(IntegrityError), transaction.atomic():
        RumourInterest.objects.create(rumour=rumour, membership=member)


@pytest.mark.story("U522")
def test_two_members_can_mark_same_rumour(club, player, other_player):
    rumour = Rumour.objects.create(club=club, text="Hook")
    RumourInterest.objects.create(rumour=rumour, membership=_member(player, club))
    RumourInterest.objects.create(rumour=rumour, membership=_member(other_player, club))
    assert rumour.interests.count() == 2


@pytest.mark.story("U522")
def test_interest_for_club_excludes_other_club(club, other_club, player):
    mine = Rumour.objects.create(club=club, text="Mine")
    theirs = Rumour.objects.create(club=other_club, text="Theirs")
    member = _member(player, club)
    kept = RumourInterest.objects.create(rumour=mine, membership=member)
    RumourInterest.objects.create(rumour=theirs, membership=member)
    assert list(RumourInterest.objects.for_club(club)) == [kept]


@pytest.mark.story("U522")
def test_deleting_rumour_deletes_interests(club, player):
    rumour = Rumour.objects.create(club=club, text="Hook")
    RumourInterest.objects.create(rumour=rumour, membership=_member(player, club))
    rumour.delete()
    assert RumourInterest.objects.count() == 0


@pytest.mark.story("U521")
def test_admin_names_are_american():
    assert Rumour._meta.verbose_name_plural == "rumors"
    assert RumourInterest._meta.verbose_name_plural == "rumor interests"
