"""Tests for the ability scores page."""

import random
from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from character_build import ability_scores
from character_build.models import AbilityRoll, AbilityScoreChange
from character_build.tests.ability_factories import KEYS, ability_rules, assigned, owner_of, rolled

pytestmark = [pytest.mark.django_db, pytest.mark.story("U735")]

ARRAY = dict(zip(KEYS, (15, 14, 13, 12, 10, 8), strict=True))


@pytest.fixture
def blank(character):
    for key in KEYS:
        setattr(character, key, None)
    character.save(update_fields=list(KEYS))
    return character


def late(monkeypatch):
    """Move the clock of the ability services 25 hours on."""
    later = timezone.now() + timedelta(hours=25)
    monkeypatch.setattr(ability_scores, "timezone", SimpleNamespace(now=lambda: later))


def url(club, character, name="abilities", query=""):
    return reverse(f"character_build:{name}", args=[club.slug, character.pk]) + query


def post(client, club, character, method, scores, action="preview", note=""):
    data = {"method": method, "action": action, "note": note}
    data.update({k: str(v) for k, v in scores.items()})
    return client.post(url(club, character), data)


def test_tabs_show_only_allowed_methods(club, blank, player, login):
    ability_rules(club, point_buy_on=False)
    body = login(player).get(url(club, blank)).content.decode()
    assert "?method=array" in body and "?method=free" in body
    assert "?method=point_buy" not in body


def test_refused_method_gives_403_and_saves_nothing(club, blank, player, login):
    ability_rules(club, point_buy_on=False)
    scores = dict.fromkeys(KEYS, 8)
    response = post(login(player), club, blank, "point_buy", scores, action="confirm")
    assert response.status_code == 403
    blank.refresh_from_db()
    assert blank.strength is None and not AbilityScoreChange.objects.exists()


def test_array_previews_then_confirms(club, blank, player, login):
    client = login(player)
    preview = post(client, club, blank, "array", ARRAY)
    assert preview.status_code == 200
    body = preview.content.decode()
    assert "Strength 15 (+2)" in body and "How each score is worked out" in body
    blank.refresh_from_db()
    assert blank.strength is None
    done = post(client, club, blank, "array", ARRAY, action="confirm")
    assert done.status_code == 302
    blank.refresh_from_db()
    assert blank.strength == 15 and blank.ability_method == "array"
    assert AbilityScoreChange.objects.count() == 1


def test_array_reused_number_gives_400(club, blank, player, login):
    scores = {**ARRAY, "dexterity": 15}
    response = post(login(player), club, blank, "array", scores)
    assert response.status_code == 400
    assert "Use each of" in response.content.decode()


def test_point_buy_shows_points_and_refuses_over_budget(club, blank, player, login):
    client = login(player)
    ok = dict.fromkeys(KEYS, 8)
    ok["strength"] = 15
    response = post(client, club, blank, "point_buy", ok)
    assert response.status_code == 200
    assert "Points spent: 9 of 27. Points left: 18." in response.content.decode()
    over = post(client, club, blank, "point_buy", dict.fromkeys(KEYS, 15))
    assert over.status_code == 400
    assert "You spent 54 of 27 points." in over.content.decode()
    assert post(client, club, blank, "point_buy", ok, action="confirm").status_code == 302
    blank.refresh_from_db()
    assert blank.ability_method == "point_buy" and blank.strength == 15


def test_free_entry_limits(club, blank, player, login):
    client = login(player)
    bad = post(client, club, blank, "free", {**dict.fromkeys(KEYS, 10), "strength": 31})
    assert bad.status_code == 400
    good = {**dict.fromkeys(KEYS, 10), "strength": 18}
    assert post(client, club, blank, "free", good, action="confirm").status_code == 302
    blank.refresh_from_db()
    assert blank.strength == 18 and blank.ability_method == "free"


def test_roll_then_assign_its_numbers(club, blank, player, login):
    client = login(player)
    body = client.get(url(club, blank)).content.decode()
    assert "Roll" in body and url(club, blank, "abilities_roll") in body
    assert client.post(url(club, blank, "abilities_roll")).status_code == 302
    roll = AbilityRoll.objects.get()
    scores = dict(zip(KEYS, sorted(roll.totals, reverse=True), strict=True))
    wrong = dict.fromkeys(KEYS, 18)
    assert post(client, club, blank, "roll", wrong).status_code == 400
    assert post(client, club, blank, "roll", scores).status_code == 200
    assert post(client, club, blank, "roll", scores, action="confirm").status_code == 302
    blank.refresh_from_db()
    assert blank.ability_method == "roll"


def test_roll_once_and_double_post(club, blank, player, login):
    client = login(player)
    client.post(url(club, blank, "abilities_roll"))
    again = client.post(url(club, blank, "abilities_roll"))
    assert again.status_code == 403
    assert AbilityRoll.objects.count() == 1


def test_hand_base_owner_cannot_roll(club, character, player, login):
    for key in KEYS:
        setattr(character, key, 10)
    character.save(update_fields=list(KEYS))
    client = login(player)
    page = client.get(url(club, character)).content.decode()
    assert url(club, character, "abilities_roll") not in page
    assert client.post(url(club, character, "abilities_roll")).status_code == 403
    preview = post(client, club, character, "free", dict.fromkeys(KEYS, 12))
    assert "entered by hand" in preview.content.decode()


def test_gm_rolls_again_with_a_note(club, blank, game_master, login):
    rolled(blank, by=owner_of(blank))
    client = login(game_master)
    client.post(url(club, blank, "abilities_roll"))
    assert AbilityRoll.objects.count() == 1
    client.post(url(club, blank, "abilities_roll"), {"note": "Bad luck"})
    assert AbilityRoll.objects.count() == 2


def test_gm_change_needs_a_note(club, blank, game_master, login):
    client = login(game_master)
    assert post(client, club, blank, "array", ARRAY).status_code == 400
    assert post(client, club, blank, "array", ARRAY, note="Fix").status_code == 200
    done = post(client, club, blank, "array", ARRAY, action="confirm", note="Fix")
    assert done.status_code == 302
    assert AbilityScoreChange.objects.get().note == "Fix"


def test_owner_undo_inside_window(club, blank, player, login):
    assigned(blank, by=owner_of(blank))
    client = login(player)
    assert "Undo my scores" in client.get(url(club, blank)).content.decode()
    assert client.post(url(club, blank, "abilities_undo")).status_code == 302
    blank.refresh_from_db()
    assert blank.strength is None and blank.ability_method == ""
    assert AbilityScoreChange.objects.count() == 2


def test_owner_undo_after_24_hours_is_refused(club, blank, player, login, monkeypatch):
    assigned(blank, by=owner_of(blank))
    late(monkeypatch)
    client = login(player)
    assert "Undo my scores" not in client.get(url(club, blank)).content.decode()
    assert client.post(url(club, blank, "abilities_undo")).status_code == 403
    blank.refresh_from_db()
    assert blank.strength == 15


def test_gm_undo_needs_a_note(club, blank, game_master, login, monkeypatch):
    assigned(blank, by=owner_of(blank))
    late(monkeypatch)
    client = login(game_master)
    assert "Change back" in client.get(url(club, blank)).content.decode()
    client.post(url(club, blank, "abilities_undo"))
    blank.refresh_from_db()
    assert blank.strength == 15
    client.post(url(club, blank, "abilities_undo"), {"note": "Mistake"})
    blank.refresh_from_db()
    assert blank.strength is None


def test_other_player_has_no_access(club, blank, other_player, login):
    client = login(other_player)
    assert client.get(url(club, blank)).status_code == 403
    assert post(client, club, blank, "array", ARRAY, action="confirm").status_code == 403


def test_set_scores_page_explains_the_lock(club, blank, player, login):
    assigned(blank, by=owner_of(blank))
    body = login(player).get(url(club, blank)).content.decode()
    assert "You can undo for 24 hours" in body
    assert "?method=" not in body


def test_service_roll_is_used(club, blank, player):
    made = ability_scores.roll(blank, by=owner_of(blank), rng=random.Random(2))
    assert made.pk and Membership.objects.filter(pk=blank.owner_id).exists()


@pytest.mark.story("U937")
def test_pending_parts_link_opens_the_deck(login, club, character, monkeypatch):
    character.ability_method = "standard_array"
    character.save(update_fields=["ability_method"])
    monkeypatch.setattr("character_build.views_abilities.pending_parts", lambda *a, **k: [{"x": 1}])
    body = login(owner_of(character).user).get(url(club, character)).content.decode()
    deck = reverse("character_build:choices_deck", args=[club.slug, character.pk])
    assert deck in body
    assert "Make your choices" in body
