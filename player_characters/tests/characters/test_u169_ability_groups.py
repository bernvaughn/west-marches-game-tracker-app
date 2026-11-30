"""Tests for U169: group the six abilities into Physical and Mental."""

from pathlib import Path

import pytest
from django.contrib import admin as django_admin
from django.core.management import call_command
from django.test import RequestFactory
from django.urls import reverse

from player_characters import sheet as sh
from player_characters.character_forms import CharacterForm
from player_characters.models import ABILITIES, ABILITY_GROUPS, Character

pytestmark = [pytest.mark.story("U169"), pytest.mark.django_db]

ABILITY_NAMES = ["strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"]


def u(name, club, pk=None):
    kw = {"club_slug": club.slug}
    if pk is not None:
        kw["pk"] = pk
    return reverse(name, kwargs=kw)


def pack_url(club, character):
    return reverse("characters:print_session_pack", args=[club.slug, character.pk])


def slips_print_url(club, *chars):
    q = "&".join(f"characters={c.pk}" for c in chars)
    return reverse("characters:slips_print", args=[club.slug]) + "?" + q


# ---------------------------------------------------------------------------
# ABILITY_GROUPS: one source of truth
# ---------------------------------------------------------------------------


def test_ability_groups_flattens_to_abilities_order():
    """ABILITY_GROUPS flattens to the ABILITIES order with no extra or missing fields."""
    flattened = [field for _name, fields in ABILITY_GROUPS for field in fields]
    assert flattened == [name for name, _abbr, _label in ABILITIES]
    assert set(flattened) == {name for name, _abbr, _label in ABILITIES}


def test_ability_groups_output(club, player, character):
    """ability_groups returns Physical then Mental, each with its three rows in order."""
    character.strength = 8
    character.dexterity = 14
    character.constitution = 12
    character.intelligence = 20
    character.wisdom = 11
    character.charisma = 30
    character.save()
    groups = sh.ability_groups(character)
    assert [g["name"] for g in groups] == ["Physical", "Mental"]
    assert [a["field"] for a in groups[0]["abilities"]] == [
        "strength",
        "dexterity",
        "constitution",
    ]
    assert [a["field"] for a in groups[1]["abilities"]] == [
        "intelligence",
        "wisdom",
        "charisma",
    ]
    assert groups[0]["abilities"][0]["score"] == 8
    assert groups[0]["abilities"][0]["modifier"] == "−1"
    assert groups[1]["abilities"][2]["score"] == 30
    assert groups[1]["abilities"][2]["modifier"] == "+10"


# ---------------------------------------------------------------------------
# Form: field order and group rendering
# ---------------------------------------------------------------------------


def test_form_fields_ability_order_unchanged(club):
    """Meta.fields keeps the six abilities in the unchanged tab order."""
    form = CharacterForm(club=club)
    ability_fields = [name for name in form.fields if name in {n for n, _, _ in ABILITIES}]
    assert ability_fields == ABILITY_NAMES


def test_edit_form_renders_physical_then_mental(club, login, player, character):
    """Edit page shows Physical before Mental legends; inputs stay in tab order."""
    character.strength = 8
    character.dexterity = 14
    character.constitution = 12
    character.save()
    html = login(player).get(u("characters:edit", club, character.pk)).content.decode()
    physical = '<legend class="wm-ability-group-title">Physical</legend>'
    mental = '<legend class="wm-ability-group-title">Mental</legend>'
    assert physical in html and mental in html
    assert html.index(physical) < html.index(mental)
    positions = [html.index(f'name="{name}"') for name in ABILITY_NAMES]
    assert positions == sorted(positions)
    # The three Physical inputs sit between the two legends.
    assert html.index(physical) < html.index('name="strength"')
    assert html.index('name="constitution"') < html.index(mental)


def test_create_form_renders_physical_then_mental(club, login, player):
    """New character form shows Physical before Mental legends in tab order."""
    html = login(player).get(u("characters:create", club)).content.decode()
    physical = '<legend class="wm-ability-group-title">Physical</legend>'
    mental = '<legend class="wm-ability-group-title">Mental</legend>'
    assert physical in html and mental in html
    assert html.index(physical) < html.index(mental)
    positions = [html.index(f'name="{name}"') for name in ABILITY_NAMES]
    assert positions == sorted(positions)


# ---------------------------------------------------------------------------
# Sheet
# ---------------------------------------------------------------------------


def test_sheet_detail_shows_groups(club, login, player, character):
    """Detail sheet shows Physical and Mental headings with the right scores in each."""
    character.strength = 8
    character.dexterity = 14
    character.constitution = 12
    character.intelligence = 20
    character.wisdom = 11
    character.charisma = 30
    character.save()
    html = login(player).get(u("characters:detail", club, character.pk)).content.decode()
    physical = 'id="sheet-abilities-physical"'
    mental = 'id="sheet-abilities-mental"'
    assert physical in html and mental in html
    assert html.index(physical) < html.index(mental)
    # Physical group holds 8 / 14 / 12; Mental group holds 20 / 11 / 30.
    phys_slice = html[html.index(physical) : html.index(mental)]
    for score in ("8", "14", "12"):
        assert f">{score}</span>" in phys_slice, f"Physical score {score} missing"
    mental_slice = html[html.index(mental) :]
    for score in ("20", "11", "30"):
        assert f">{score}</span>" in mental_slice, f"Mental score {score} missing"


# ---------------------------------------------------------------------------
# Print pack
# ---------------------------------------------------------------------------


def test_print_pack_shows_groups(club, login, player, funded):
    """Print session pack shows both headings and all six ability scores."""
    funded.strength = 8
    funded.dexterity = 14
    funded.constitution = 12
    funded.intelligence = 20
    funded.wisdom = 11
    funded.charisma = 30
    funded.save()
    html = login(player).get(pack_url(club, funded)).content.decode()
    physical = 'id="sheet-abilities-physical"'
    mental = 'id="sheet-abilities-mental"'
    assert physical in html and mental in html
    assert html.index(physical) < html.index(mental)
    assert html.count('<li class="wm-sheet-ability">') == 6


# ---------------------------------------------------------------------------
# Slip
# ---------------------------------------------------------------------------


def test_slip_six_in_order(club, login, player, character):
    """Slip still shows six abilities in order STR DEX CON INT WIS CHA."""
    character.strength = 8
    character.dexterity = 14
    character.constitution = 12
    character.intelligence = 20
    character.wisdom = 11
    character.charisma = 30
    character.save()
    body = login(player).get(slips_print_url(club, character)).content.decode()
    assert body.count('class="wm-slip-ability">') == 6
    abbrs = ["STR", "DEX", "CON", "INT", "WIS", "CHA"]
    positions = [body.index(f">{abbr}</span>") for abbr in abbrs]
    assert positions == sorted(positions)


def test_slip_css_groups_by_column():
    """Slip CSS groups by spacing only: grid-auto-flow: column."""
    css = Path("static/css/areas/characters.css").read_text()
    assert "grid-auto-flow: column" in css


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------


def test_admin_physical_mental_fieldsets(character):
    """CharacterAdmin uses Physical and Mental fieldsets with the right fields."""
    model_admin = django_admin.site._registry[Character]
    names = [name for name, _opts in model_admin.fieldsets]
    assert "Physical" in names and "Mental" in names
    physical_fields = [
        field
        for name, opts in model_admin.fieldsets
        if name == "Physical"
        for field in opts["fields"]
    ]
    mental_fields = [
        field
        for name, opts in model_admin.fieldsets
        if name == "Mental"
        for field in opts["fields"]
    ]
    assert physical_fields == ["strength", "dexterity", "constitution"]
    assert mental_fields == ["intelligence", "wisdom", "charisma"]


def test_admin_fieldsets_cover_ability_fields(site_admin):
    """get_form still exposes every ability field through the fieldsets."""
    factory = RequestFactory()
    request = factory.get("/")
    request.user = site_admin
    form = django_admin.site._registry[Character].get_form(request)
    for name in ABILITY_NAMES:
        assert name in form.base_fields


# ---------------------------------------------------------------------------
# No migration
# ---------------------------------------------------------------------------


def test_no_migration_detected():
    """No model field changed, so makemigrations --check --dry-run reports no changes."""
    call_command("makemigrations", "--check", "--dry-run")
