"""Tests of the Spells section of the character sheet."""

import pytest
from django.template.loader import render_to_string
from django.test import RequestFactory
from django.urls import resolve

from accounts.models import Membership
from character_build import adjustments
from core import request_memo
from spells import casting, panel_spells
from spells.models import CharacterSpell, Spell
from spells.tests import factories

pytestmark = pytest.mark.django_db


@pytest.fixture
def club_x(club):
    return club


@pytest.fixture
def owner_m(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def gm_m(club, game_master):
    return Membership.objects.get(user=game_master, club=club)


def _request(user):
    request = RequestFactory().get("/")
    request.user = user
    return request


def _cleric(club):
    cleric = factories._class(club, "Cleric", "2024")
    table = {
        "columns": ["Cantrips", "Prepared Spells"],
        "rows": [{"level": 1, "values": ["3", "4"]}],
    }
    factories._spellcasting(club, cleric, "wisdom", "full_caster", table, edition="2024")
    return cleric


def _wizard5(club, owner, **scores):
    wizard = factories.wizard_class(club)
    return wizard, factories.caster(club, owner, [(wizard, 5)], **scores)


@pytest.mark.story("U752")
def test_wizard_5_has_one_attack_and_dc(club_x, owner_m, player):
    _wizard, character = _wizard5(club_x, owner_m, intelligence=18)
    ctx = panel_spells.context(_request(player), character)
    (block,) = ctx["blocks"]
    assert block["attack"]["total_text"] == "7"
    assert block["dc"]["total_text"] == "15"


@pytest.mark.story("U752")
def test_cleric_wizard_has_a_pair_each(club_x, owner_m, player):
    wizard = factories.wizard_class(club_x)
    character = factories.caster(club_x, owner_m, [(_cleric(club_x), 3), (wizard, 2)])
    ctx = panel_spells.context(_request(player), character)
    assert [b["label"] for b in ctx["blocks"]] == ["Wizard", "Cleric"]
    assert all(b["attack"] and b["dc"] for b in ctx["blocks"])


@pytest.mark.story("U752")
def test_fighter_has_no_section(club_x, owner_m, player):
    fighter = factories._class(club_x, "Fighter", "2024")
    character = factories.caster(club_x, owner_m, [(fighter, 3)])
    assert panel_spells.context(_request(player), character) is None


@pytest.mark.story("U752")
def test_adjust_urls(login, club_x, owner_m, gm_m, player, game_master, other_player):
    wizard, character = _wizard5(club_x, owner_m, intelligence=18)
    for user in (player, game_master):
        ctx = panel_spells.context(_request(user), character)
        url = ctx["blocks"][0]["attack"]["adjust_url"]
        match = resolve(url)
        assert match.view_name == "character_build:number_adjust_key"
        assert match.kwargs["key"] == f"class-{wizard.pk}"
    ctx = panel_spells.context(_request(other_player), character)
    assert ctx["blocks"][0]["attack"]["adjust_url"] == ""
    assert login(player).get(url, HTTP_HX_REQUEST="true").status_code == 200


@pytest.mark.story("U753")
def test_multiclass_slots_and_pact(club_x, owner_m, player):
    wizard = factories.wizard_class(club_x)
    paladin = factories.paladin_class(club_x)
    character = factories.caster(club_x, owner_m, [(wizard, 3), (paladin, 2)])
    ctx = panel_spells.context(_request(player), character)
    assert [(r["level"], r["total"]) for r in ctx["slot_rows"]] == [(1, 4), (2, 3)]
    assert "caster level 4" in ctx["slot_working"]
    assert ctx["pact"] is None
    warlock = factories.warlock_class(club_x)
    lock = factories.caster(club_x, owner_m, [(warlock, 3)])
    ctx = panel_spells.context(_request(player), lock)
    assert ctx["pact"]["level"] == 2


@pytest.mark.story("U753")
def test_counts_and_adjustment(club_x, owner_m, player):
    wizard, character = _wizard5(club_x, owner_m)
    key = f"class-{wizard.pk}"
    CharacterSpell.objects.create(
        character=character, spell=factories.fire_bolt(club_x), source_key=key, list="cantrip"
    )
    rows = panel_spells.context(_request(player), character)["blocks"][0]["rows"]
    assert [r["text"] for r in rows] == ["Cantrips 1 of 4", "Prepared 0 of 9"]
    adjustments.set_adjustment(character, "cantrips_known", key, 1, "Feat", by=owner_m)
    character = type(character).objects.get(pk=character.pk)
    rows = panel_spells.context(_request(player), character)["blocks"][0]["rows"]
    assert rows[0]["text"] == "Cantrips 1 of 5"


@pytest.mark.story("U753")
def test_no_cantrip_column_means_no_limit(club_x, owner_m, player):
    character = factories.caster(club_x, owner_m, [(factories.paladin_class(club_x), 3)])
    rows = panel_spells.context(_request(player), character)["blocks"][0]["rows"]
    assert rows[0]["text"] == "Cantrips 0, no limit"
    assert rows[0]["working"] is not None


@pytest.mark.story("U754")
def test_own_numbers_and_orphans(club_x, owner_m, player):
    wizard, character = _wizard5(club_x, owner_m, intelligence=18)
    key = f"class-{wizard.pk}"
    plain = Spell.objects.create(club=club_x, name="Light", level=0)
    for spell in (factories.fire_bolt(club_x), plain):
        CharacterSpell.objects.create(
            character=character, spell=spell, source_key=key, list="cantrip"
        )
    CharacterSpell.objects.create(
        character=character, spell=factories.fireball(club_x), source_key=key, list="spell"
    )
    gone = Spell.objects.create(club=club_x, name="Orphan", level=1)
    CharacterSpell.objects.create(
        character=character, spell=gone, source_key="class-0", list="spell"
    )
    ctx = panel_spells.context(_request(player), character)
    cantrips, spells = ctx["blocks"][0]["rows"]
    assert [(p["spell"].name, p["own"]) for p in cantrips["picks"]] == [
        ("Fire Bolt", "+7 to hit"),
        ("Light", ""),
    ]
    assert spells["picks"][0]["own"] == "DC 15 Dexterity save"
    assert [i["spell"].name for i in ctx["orphans"]] == ["Orphan"]


@pytest.mark.story("U752")
def test_query_pin_and_render(club_x, owner_m, player, other_player, django_assert_num_queries):
    _wizard, character = _wizard5(club_x, owner_m, intelligence=18)
    request = _request(player)
    token = request_memo._store.set({})
    try:
        from accounts.permissions import membership_in
        from character_build import numbers

        numbers.sheet_numbers(character)
        membership_in(player, character.club_id)
        _ = character.club
        with django_assert_num_queries(1):
            ctx = panel_spells.context(request, character)
        html = render_to_string("spells/_panel_spells.html", ctx)
        assert "Spell attack" in html
        assert "Choose spells" in html
        other = panel_spells.context(_request(other_player), character)
        assert "Choose spells" not in render_to_string("spells/_panel_spells.html", other)
    finally:
        request_memo._store.reset(token)


@pytest.mark.story("U1558")
def test_own_chips_and_rows(club_x, owner_m, player):
    wizard, character = _wizard5(club_x, owner_m, intelligence=18)
    key = f"class-{wizard.pk}"
    bolt, ball = factories.fire_bolt(club_x), factories.fireball(club_x)
    for spell, list_name in ((bolt, "cantrip"), (ball, "spell")):
        CharacterSpell.objects.create(
            character=character, spell=spell, source_key=key, list=list_name
        )
    ctx = panel_spells.context(_request(player), character)
    cantrips, spells = ctx["blocks"][0]["rows"]
    assert cantrips["picks"][0]["chips"][0] == "+7 to hit"
    assert spells["picks"][0]["chips"][0] == "DC 15 Dex"
    assert ctx["blocks"][0]["attack_text"] == "+7"
    assert ctx["blocks"][0]["ability"] == "Intelligence"
    assert ctx["slot_rows"][0]["label"] == "1st"
    assert len(ctx["slot_rows"][0]["pips"]) == ctx["slot_rows"][0]["total"]
    html = render_to_string("spells/_panel_spells.html", ctx)
    assert '<details class="wm-sheet-spell"' in html
    assert "Fire Bolt" in html and "Spell attack" in html


@pytest.mark.story("U1558")
def test_own_chips_damage_and_no_source(club_x):
    ball = factories.fireball(club_x)
    assert casting.own_chips(ball, None, {}, 5) == [f"{ball.damage_dice} {ball.damage_type}"]
    bolt = factories.fire_bolt(club_x)
    bolt.scaling_table = {
        "columns": ["Damage"],
        "rows": [{"level": 1, "values": ["1d10"]}, {"level": 5, "values": ["2d10"]}],
    }
    assert casting.own_chips(bolt, None, {}, 5) == ["2d10 fire"]
    assert casting.own_chips(bolt, None, {}, 4) == ["1d10 fire"]


def _picked(club_x, owner_m, specs):
    wizard, character = _wizard5(club_x, owner_m, intelligence=18)
    key = f"class-{wizard.pk}"
    for i, (level, extra) in enumerate(specs):
        spell = Spell.objects.create(club=club_x, name=f"Spell {i}", level=level, **extra)
        CharacterSpell.objects.create(
            character=character,
            spell=spell,
            source_key=key,
            list="cantrip" if level == 0 else "spell",
        )
    return character


@pytest.mark.story("U1559")
def test_five_spells_have_no_filter_row(club_x, owner_m, player):
    character = _picked(club_x, owner_m, [(1, {})] * 5)
    ctx = panel_spells.context(_request(player), character)
    assert ctx["spell_filters"] is None
    assert "data-spell-chips" not in render_to_string("spells/_panel_spells.html", ctx)


@pytest.mark.story("U1559")
def test_six_spells_have_filter_chips(club_x, owner_m, player):
    specs = [(0, {}), (1, {}), (1, {}), (3, {"concentration": True}), (3, {}), (0, {})]
    character = _picked(club_x, owner_m, specs)
    ctx = panel_spells.context(_request(player), character)
    filters = ctx["spell_filters"]
    assert [(lv["value"], lv["label"]) for lv in filters["levels"]] == [
        (0, "Cantrips"),
        (1, "1st"),
        (3, "3rd"),
    ]
    assert filters["concentration"] is True
    assert filters["ritual"] is False
    html = render_to_string("spells/_panel_spells.html", ctx)
    assert 'role="group" aria-label="Filter spells"' in html
    assert "no-print" in html
    assert 'aria-pressed="true" data-spell-filter="all"' in html
    assert 'data-spell-filter="ritual"' not in html
