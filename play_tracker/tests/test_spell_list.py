"""Tests for the spell list on the play copy and the table sheet."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from play_tracker import printing
from play_tracker.models import PlayCopy
from play_tracker.tests import factories
from play_tracker.tracker import Tracker, snapshot, spell_levels, tracker_for
from spells.models import CharacterSpell
from spells.tests import factories as spell_factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U775")]


def _pick(character, spell, cls, list):
    return CharacterSpell.objects.create(
        character=character, spell=spell, source_key=f"class-{cls.pk}", list=list
    )


@pytest.fixture
def wiz(club, player):
    owner = Membership.objects.get(user=player, club=club)
    character = factories.wizard(club, owner)
    cls = character.class_option
    _pick(character, spell_factories.fireball(club), cls, "spell")
    _pick(character, spell_factories.fire_bolt(club), cls, "cantrip")
    return character


def test_rows_run_in_level_order_with_own_numbers(wiz):
    rows = tracker_for(wiz).spells
    assert [r.name for r in rows] == ["Fire Bolt", "Fireball"]
    assert "to hit" in rows[0].own and "DC" in rows[1].own
    levels, show_source = spell_levels(tracker_for(wiz))
    assert [t for t, _ in levels] == ["Cantrips", "3rd level"]
    assert not show_source


def test_multiclass_names_the_source(club, player):
    owner = Membership.objects.get(user=player, club=club)
    wizard = spell_factories.wizard_class(club)
    paladin = spell_factories.paladin_class(club)
    character = spell_factories.caster(
        club, owner, [(wizard, 3), (paladin, 5)], intelligence=16, charisma=14
    )
    _pick(character, spell_factories.fire_bolt(club), wizard, "cantrip")
    _pick(character, spell_factories.fireball(club), paladin, "spell")
    tracker = tracker_for(character)
    assert {r.source for r in tracker.spells} == {wizard.name, paladin.name}
    assert spell_levels(tracker)[1] is True


def test_orphan_pick_and_plain_character_have_no_rows(club, character, wiz):
    spell = CharacterSpell.objects.filter(character=wiz).first().spell
    CharacterSpell.objects.create(character=wiz, spell=spell, source_key="class-0", list="spell")
    assert [r.name for r in tracker_for(wiz).spells] == ["Fire Bolt", "Fireball"]
    assert tracker_for(character).spells == ()


def test_snapshot_round_trip_and_old_snapshot(wiz):
    tracker = tracker_for(wiz)
    snap = snapshot(tracker)
    assert Tracker.from_snapshot(snap).spells == tracker.spells
    del snap["spells"]
    assert Tracker.from_snapshot(snap).spells == ()


def test_play_copy_page_shows_spells_after_slots(login, club, player, wiz):
    copy = factories.make_play_copy(wiz)
    html = (
        login(player)
        .get(reverse("play_tracker:play_copy", args=[club.slug, copy.pk]) + "?tab=spells")
        .content.decode()
    )
    assert html.index("pc-group-spell_slots") < html.index("pc-spells-title")
    assert "Fireball" in html and "3rd level" in html


def test_old_copy_opens_without_a_spell_section(login, club, player, wiz):
    copy = factories.make_play_copy(wiz)
    del copy.snapshot["spells"]
    PlayCopy.objects.filter(pk=copy.pk).update(snapshot=copy.snapshot)
    response = login(player).get(reverse("play_tracker:play_copy", args=[club.slug, copy.pk]))
    assert response.status_code == 200
    assert "pc-spells-title" not in response.content.decode()


def test_table_sheet_prints_the_spells(login, club, player, wiz):
    html = (
        login(player)
        .get(reverse("play_tracker:table_sheet", args=[club.slug, wiz.pk]))
        .content.decode()
    )
    assert "wm-ts-spells" in html and "Fire Bolt" in html and "3rd level</span>" in html
    assert printing.sheet_context(tracker_for(wiz), None)["spell_levels"]
