"""Tests for generated items in inventory ledger, notes, and junk marks (U212)."""

import pytest
from django.urls import reverse

from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item
from ledger.services import Line, record as record_ledger
from player_characters.junk import set_junk, reduce_junk
from player_characters.models import Character
from player_characters.sheet import inventory_rows

pytestmark = [pytest.mark.django_db]


def test_generated_item_awarded_via_ledger(login, club, game_master, character):
    """Generated item can be awarded via ledger and appears in held_items."""
    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    # Award via ledger
    record_ledger(
        character=character,
        kind="award",
        lines=[Line(item=gen, quantity=1)],
        note="Found in dungeon",
        actor=game_master,
    )

    # Check it appears in inventory
    rows = inventory_rows(character)
    found = any(r.item.pk == gen.pk for r in rows)
    assert found

    # Check item notes work (ItemNote model) - use character owner
    from player_characters.models import ItemNote
    from player_characters.notes import set_note
    owner = character.owner.user
    set_note(character, gen, "Found in dragon hoard", owner)
    note = ItemNote.objects.filter(character=character, item=gen).first()
    assert note is not None
    assert note.text == "Found in dragon hoard"


def test_generated_item_junk_mark(login, club, game_master, character):
    """Generated item can be marked as junk and unmarked."""
    base = Item.objects.create(club=club, name="Dagger", value_cp=200)
    enchantment = make_enchantment(club)
    gen = make_generated_item(base, enchantment)

    # Award first
    record_ledger(
        character=character,
        kind="award",
        lines=[Line(item=gen, quantity=1)],
        note="Loot",
        actor=game_master,
    )

    # Mark as junk
    set_junk(character, gen, 1, game_master)
    character.refresh_from_db()
    # Check junk status via junk property or query
    from player_characters.models import JunkMark
    junk = JunkMark.objects.filter(character=character, item=gen).first()
    assert junk is not None

    # Reduce junk - takes dict of item -> quantity
    reduce_junk(character, {gen: 1})
    character.refresh_from_db()
    junk = JunkMark.objects.filter(character=character, item=gen).first()
    assert junk is None


def test_generated_item_inventory_print_render(login, club, game_master, character):
    """Character print view renders generated item with merged fields."""
    base = Item.objects.create(
        club=club,
        name="Longsword",
        value_cp=1500,
        description="A fine blade.",
        traits="Versatile",
    )
    enchantment = make_enchantment(
        club,
        name_pattern="{base} +1",
        traits="Magical",
    )
    gen = make_generated_item(base, enchantment)

    record_ledger(
        character=character,
        kind="award",
        lines=[Line(item=gen, quantity=1)],
        note="Quest reward",
        actor=game_master,
    )

    # Get the character print view (HTML)
    from django.test import Client
    client = Client()
    client.force_login(game_master)
    url = reverse("characters:print_items", args=[club.slug, character.pk])
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert gen.name in content
    assert "Versatile" in content
    assert "Magical" in content


def test_generated_stacked_item_ledger_units(login, club, game_master, character):
    """Generated stacked item ledger tracks units correctly."""
    base = Item.objects.create(
        club=club,
        name="Arrows",
        value_cp=100,
        value_units=20,
        is_stacked=True,
        unit_name="arrow",
    )
    enchantment = make_enchantment(club, flat_cp=5)
    gen = make_generated_item(base, enchantment)

    # Award 40 arrows
    record_ledger(
        character=character,
        kind="award",
        lines=[Line(item=gen, quantity=40)],
        note="Bought from shop",
        actor=game_master,
    )

    rows = inventory_rows(character)
    row = next(r for r in rows if r.item.pk == gen.pk)
    assert row.owned == 40
    # Value should be per 20 units
    assert row.item.value_cp == 200
    assert row.item.value_units == 20