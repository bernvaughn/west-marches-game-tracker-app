"""The preview page for players: player scope, What if? and the Try a build first link."""

import pytest
from django.db import connection
from django.http import QueryDict
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import Membership
from character_ac.models import CharacterAc
from character_build.hit_points import fixed_value
from character_build.models import ClubAbilityRules, HitPointLevel
from character_build.preview import Scope, from_character, from_params, preview_sheet, saved_sheet
from character_options.models import CharacterClass
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from spells.tests.factories import caster

pytestmark = pytest.mark.django_db

URL = "character_build:preview"
ARRAY = {"str": 15, "dex": 14, "con": 13, "int": 12, "wis": 10, "cha": 8}


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    seed_srd_features(club, editions=("2024",))
    return club


def _get(client, club, **params):
    return client.get(reverse(URL, args=[club.slug]), params)


def _cls(club, name):
    return CharacterClass.objects.get(club=club, name=name)


@pytest.fixture
def fighter(seeded, club, player):
    cls = _cls(club, "Fighter")
    character = caster(
        club,
        Membership.objects.get(user=player, club=club),
        [(cls, 3)],
        ability_method="array",
        strength=15,
        dexterity=14,
        constitution=13,
        intelligence=12,
        wisdom=10,
        charisma=8,
    )
    CharacterAc.objects.create(character=character, method="worked")
    for n in range(2, 4):
        HitPointLevel.objects.create(
            character=character,
            character_class=cls,
            class_level=n,
            die=cls.hit_die,
            method="fixed",
            value=fixed_value(cls.hit_die),
        )
    return character


@pytest.mark.story("U827")
def test_player_gets_player_scope_and_archived_class_is_left_out(seeded, club, player, login):
    old = CharacterClass.objects.create(club=club, name="Zzz Old", edition="2024", hit_die=8)
    old.is_active = False
    old.save()
    cleric = _cls(club, "Cleric")
    query = {"class": [f"{old.pk}:1", f"{cleric.pk}:1"], "method": "free"}
    response = _get(login(player), club, **query)
    assert response.status_code == 200
    assert "Zzz Old is archived and was left out." in response.content.decode()
    assert ">Zzz Old</option>" not in response.content.decode()


@pytest.mark.story("U827")
def test_other_edition_rows_are_not_listed(seeded, club, player, login):
    CharacterClass.objects.create(club=club, name="Legacy", edition="2014", hit_die=8)
    html = _get(login(player), club).content.decode()
    assert "Legacy" not in html
    assert "Cleric" in html


@pytest.mark.story("U827")
def test_multiclassing_switch(seeded, club, player, login, monkeypatch):
    cleric, wizard = _cls(club, "Cleric"), _cls(club, "Wizard")
    query = {"class": [f"{cleric.pk}:2", f"{wizard.pk}:1"], "method": "free"}
    monkeypatch.setattr("character_build.preview.multiclassing_enabled", lambda c: False)
    monkeypatch.setattr("character_build.views_preview.multiclassing_enabled", lambda c: False)
    html = _get(login(player), club, **query).content.decode()
    assert "Add a class" not in html
    assert "Multiclassing is disabled" in html
    monkeypatch.setattr("character_build.preview.multiclassing_enabled", lambda c: True)
    monkeypatch.setattr("character_build.views_preview.multiclassing_enabled", lambda c: True)
    html = _get(login(player), club, **query).content.decode()
    assert "Add a class" in html
    assert "Multiclassing is disabled" not in html


@pytest.mark.story("U827")
def test_score_methods_follow_club_switches(seeded, club, player, login):
    cleric = _cls(club, "Cleric")
    base = {"class": f"{cleric.pk}:1"}
    client = login(player)
    ok = _get(client, club, **base, method="array", **ARRAY)
    assert "alert-danger" not in ok.content.decode()
    bad = _get(client, club, **base, method="array", **{**ARRAY, "str": 18})
    assert "alert-danger" in bad.content.decode()
    over = _get(client, club, **base, method="point_buy", **dict.fromkeys(ARRAY, 15))
    assert "You spent" in over.content.decode()
    both = _get(client, club, **base, method="roll", **dict.fromkeys(ARRAY, 18))
    assert "alert-danger" not in both.content.decode()
    ClubAbilityRules.objects.create(club=club, array_on=False, point_buy_on=False, free_on=False)
    html = _get(client, club, **base, method="roll", **{**ARRAY, "str": 18}).content.decode()
    assert "alert-danger" not in html
    html = _get(client, club, **base, method="roll", **{**ARRAY, "str": 19}).content.decode()
    assert "3 to 18" in html
    form = _get(client, club).content.decode()
    assert 'min="3"' in form and 'max="18"' in form
    assert 'value="free"' not in form


@pytest.mark.story("U827")
def test_what_if_redirects_and_matches_the_sheet(fighter, club, player, login):
    client = login(player)
    response = _get(client, club, **{"from": fighter.pk})
    assert response.status_code == 302
    assert response.url.endswith(f"&from={fighter.pk}")
    page = client.get(response.url)
    assert f"Starting from {fighter.name}. Changes here are not saved." in page.content.decode()
    query = QueryDict(response.url.split("?", 1)[1])
    assert preview_sheet(club, from_params(query), scope=Scope.PLAYER) == saved_sheet(fighter)
    assert preview_sheet(club, from_character(fighter), scope=Scope.PLAYER) == saved_sheet(fighter)


@pytest.mark.story("U827")
def test_what_if_refuses_another_players_character(fighter, club, other_player, login):
    html = _get(login(other_player), club, **{"from": fighter.pk}).content.decode()
    assert "No such character." in html
    assert fighter.name not in html


@pytest.mark.story("U827")
def test_what_if_button_visibility(
    fighter, club, player, other_player, game_master, club_admin, login
):
    url = reverse("characters:detail", args=[club.slug, fighter.pk])
    for user, shown in (
        (player, True),
        (game_master, True),
        (club_admin, True),
        (other_player, False),
    ):
        html = login(user).get(url).content.decode()
        assert ("What if?" in html) is shown, user
        if shown:
            assert f"?from={fighter.pk}" in html


@pytest.mark.story("U828")
def test_try_a_build_first_link(seeded, club, player, login):
    client = login(player)
    link = reverse(URL, args=[club.slug])
    step = client.get(reverse("characters:guided_details", args=[club.slug]), {"name": "Ann"})
    assert "Try a build first" in step.content.decode()
    assert link in step.content.decode()
    form = client.get(reverse("characters:create", args=[club.slug]))
    assert "Try a build first" in form.content.decode()


@pytest.mark.story("U828")
def test_edit_form_has_no_try_a_build_link(fighter, club, player, login):
    html = login(player).get(reverse("characters:edit", args=[club.slug, fighter.pk]))
    assert "Try a build first" not in html.content.decode()


@pytest.mark.story("U827")
def test_player_get_writes_nothing(fighter, club, player, login):
    client = login(player)
    url = _get(client, club, **{"from": fighter.pk}).url
    with CaptureQueriesContext(connection) as queries:
        assert client.get(url).status_code == 200
    writes = [
        q["sql"]
        for q in queries
        if q["sql"].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))
        and "django_session" not in q["sql"]
        and "accounts_sitesettings" not in q["sql"]
    ]
    assert writes == []
