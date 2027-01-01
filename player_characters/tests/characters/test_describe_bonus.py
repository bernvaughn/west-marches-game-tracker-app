import pytest
from django.contrib.messages import get_messages
from django.urls import reverse
from django.utils import timezone

from accounts.features import set_feature
from downtime.models import DowntimePointEntry
from play_sessions.models import SessionSettings
from player_characters.describe_bonus import club_points, grant, open_points, short_bonuses
from player_characters.models import PERSONALITY_FIELDS, Character

pytestmark = pytest.mark.story("U2419")

APPEARANCE = {"height_feet": "5", "weight_lb": "150", "physical_description": "x" * 20}
PERSONALITY = dict.fromkeys(PERSONALITY_FIELDS, "private123")


@pytest.fixture(params=["edit", "setup_about"])
def save(request, character, login, player):
    url = reverse(f"characters:{request.param}", args=[character.club.slug, character.pk])

    def post(user=player, **fields):
        response = login(user).post(url, {"name": character.name, **fields})
        assert response.status_code == 302
        character.refresh_from_db()
        return [str(message) for message in get_messages(response.wsgi_request)]

    return post


@pytest.mark.parametrize("missing", [*APPEARANCE, *PERSONALITY])
def test_owner_earns_once(save, character, player, missing):
    appearance = missing in APPEARANCE
    fields = APPEARANCE if appearance else PERSONALITY
    key = "appearance" if appearance else "personality"
    entries = DowntimePointEntry.objects.filter(character=character)
    messages = save(**{k: v for k, v in fields.items() if k != missing})
    assert not entries.exists()
    assert not any("downtime point" in message for message in messages)

    messages = save(**fields)
    note = "Described Aria" if appearance else "Filled in the personality of Aria"
    assert messages == [f"Saved Aria. +1 downtime point: {key}."]
    save()
    save(**fields)
    entry = entries.get()
    assert entry.delta == 1
    assert entry.created_by == player
    assert entry.note == note
    assert entry.source == f"describe_bonus:{key}:{character.pk}"
    assert character.appearance_bonus_given == appearance
    assert character.personality_bonus_given == (not appearance)


@pytest.mark.parametrize("field", ["physical_description", *PERSONALITY_FIELDS])
def test_short_text_saves_and_only_owner_gets_hint(save, character, game_master, field):
    fields = {**APPEARANCE, **PERSONALITY}
    fields[field] = "  " + fields[field][:-1] + "  "
    hint = "A little more and you earn 1 downtime point."
    assert not any(hint in m for m in save(game_master, **fields))
    assert not character.downtime_point_entries.exists()
    assert any(hint in m for m in save(**fields))
    assert getattr(character, field) == fields[field].strip()
    assert character.downtime_point_entries.count() == 1


@pytest.mark.parametrize("role", ["game_master", "club_admin"])
def test_staff_cannot_earn_for_owner(save, character, request, role):
    messages = save(request.getfixturevalue(role), **APPEARANCE, **PERSONALITY)
    assert not any("downtime point" in message for message in messages)
    assert not character.downtime_point_entries.exists()
    assert not character.appearance_bonus_given
    assert not character.personality_bonus_given


@pytest.mark.parametrize("state", ["dead", "archived", "disabled"])
def test_no_bonus_when_ineligible(save, character, club, state):
    if state == "dead":
        character.died_on = timezone.localdate()
    elif state == "archived":
        character.archived_at = timezone.now()
    else:
        set_feature(club, "downtime", False)
    character.save()
    save(**APPEARANCE, **PERSONALITY)
    assert open_points(character) == {}
    assert not character.downtime_point_entries.exists()


def test_setting_change_and_history(save, character, club, login, player):
    settings = SessionSettings.objects.create(
        club=club, appearance_bonus_points=2, personality_bonus_points=0
    )
    messages = save(**APPEARANCE, **PERSONALITY)
    assert messages == ["Saved Aria. +2 downtime points: appearance."]
    assert open_points(character) == {}
    assert list(character.downtime_point_entries.values_list("delta", flat=True)) == [2]
    settings.appearance_bonus_points = 5
    settings.personality_bonus_points = 2
    settings.save()
    assert open_points(character) == {"personality": 2}
    save(**APPEARANCE, **PERSONALITY)
    assert sorted(character.downtime_point_entries.values_list("delta", flat=True)) == [2, 2]
    url = reverse("ledger:character_history", args=[club.slug, character.pk])
    history = login(player).get(url).content.decode()
    assert "Described Aria" in history
    assert "Filled in the personality of Aria" in history
    assert "private123" not in history


def test_stale_flags_cannot_repeat_awards(character, player):
    for field, value in PERSONALITY.items():
        setattr(character, field, value)
    character.save()
    stale = Character.objects.get(pk=character.pk)
    assert grant(character, player) == [("personality", 1)]
    assert grant(stale, player) == []
    assert character.downtime_point_entries.count() == 1


def test_archived_club_and_prefetched_points(character, club):
    club.archived_at = timezone.now()
    assert club_points(club) == {"appearance": 0, "personality": 0}
    character.height_in = 60
    character.weight_lb = 150
    character.physical_description = "short"
    assert short_bonuses(character, {"appearance": 3}) == {"appearance": 3}
