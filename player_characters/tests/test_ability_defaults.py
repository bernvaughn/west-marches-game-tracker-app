"""Ability scores start blank on a new character, and blank scores read safely on every page."""

import importlib

import pytest
from django.db.migrations.operations.fields import AlterField
from django.db.models import NOT_PROVIDED
from django.urls import reverse

from accounts.models import Membership
from player_characters.carrying import carrying_capacity, default_capacity, format_carrying_line
from player_characters.models import ABILITIES, Character
from tests.html_utils import strip_tokens

ABILITY_NAMES = [name for name, _abbr, _label in ABILITIES]


@pytest.mark.django_db
def test_new_character_abilities_are_blank(character):
    """A new character created without scores starts with all six abilities blank."""
    character.refresh_from_db()
    for name in ABILITY_NAMES:
        assert getattr(character, name) is None


@pytest.mark.django_db
def test_explicit_scores_including_all_tens_are_kept(club, player):
    """Existing characters keep their scores, including six 10s; nothing is backfilled."""
    owner = Membership.objects.get(user=player, club=club)
    scores = {name: 10 for name in ABILITY_NAMES}
    character = Character.objects.create(club=club, owner=owner, name="Scored", **scores)
    character.refresh_from_db()
    for name in ABILITY_NAMES:
        assert getattr(character, name) == 10


@pytest.mark.django_db
def test_migration_0019_only_alters_ability_defaults():
    """The migration changes the default only: one AlterField per ability, no data rewrite."""
    mod = importlib.import_module("player_characters.migrations.0019_blank_ability_defaults")
    migration = mod.Migration
    ops = migration.operations
    assert len(ops) == len(ABILITY_NAMES)
    seen = set()
    for op in ops:
        assert isinstance(op, AlterField), op
        assert op.model_name == "character"
        assert op.name in ABILITY_NAMES
        seen.add(op.name)
        # Default dropped; null and blank stay. Validators and help text unchanged.
        assert op.field.default is NOT_PROVIDED
        assert op.field.null is True
        assert op.field.blank is True
    assert seen == set(ABILITY_NAMES)


@pytest.mark.django_db
def test_blank_character_sheet_shows_dash_not_none(club, login, player, character):
    """The character sheet shows a dash for blank abilities and never "None"."""
    html = strip_tokens(
        login(player)
        .get(reverse("characters:detail", args=[club.slug, character.pk]))
        .content.decode()
    )
    assert "None" not in html
    assert "—" in html
    # All six abilities are blank, so each shows a dash score and no modifier.
    assert html.count('<span class="wm-sheet-ability-score">—</span>') == 6
    assert html.count('<span class="wm-sheet-ability-mod">—</span>') == 6


@pytest.mark.django_db
def test_blank_character_edit_form_no_none(club, login, player, character):
    """The edit form loads for a blank character and pre-fills no ability value."""
    html = strip_tokens(
        login(player)
        .get(reverse("characters:edit", args=[club.slug, character.pk]))
        .content.decode()
    )
    assert "None" not in html
    for name in ABILITY_NAMES:
        assert f'name="{name}" value="10"' not in html


@pytest.mark.django_db
def test_print_session_pack_blank_wisdom_shows_dash(club, login, player, character):
    """The session pack shows a dash for Passive Perception when wisdom is blank."""
    character.wisdom = None
    character.save(update_fields=["wisdom"])
    html = strip_tokens(
        login(player)
        .get(reverse("characters:print_session_pack", args=[club.slug, character.pk]))
        .content.decode()
    )
    assert "None" not in html
    assert "—" in html


@pytest.mark.django_db
def test_carrying_capacity_blank_strength(club, player):
    """Blank strength yields no capacity and the sheet carries no "of" capacity line."""
    owner = Membership.objects.get(user=player, club=club)
    character = Character.objects.create(club=club, owner=owner, name="Weak", strength=None)
    assert default_capacity(character) is None
    assert carrying_capacity(character) is None
    assert "of" not in format_carrying_line(0, carrying_capacity(character))


@pytest.mark.django_db
def test_score_ten_shows_plus_zero_modifier(club, player):
    """A score set to 10 still shows its modifier as before (+0)."""
    from player_characters.sheet import ability_modifier, format_modifier

    owner = Membership.objects.get(user=player, club=club)
    character = Character.objects.create(club=club, owner=owner, name="Ten", strength=10)
    assert ability_modifier(character.strength) == 0
    assert format_modifier(ability_modifier(character.strength)) == "+0"
