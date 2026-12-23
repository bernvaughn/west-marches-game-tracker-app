import pytest
from django.urls import reverse

from character_ac.tests.factories import give, make_armor, make_shield, mark, set_method

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.story("U727"),
    pytest.mark.story("U728"),
    pytest.mark.story("U729"),
]


@pytest.fixture
def shielded(club, character):
    character.armor_class = 12
    character.dexterity = 10
    character.save()
    chain = make_armor(club, "Chain Mail", 16, "none")
    shield = make_shield(club)
    unheld = make_shield(club, "Buckler", 1)
    for item, role in ((chain, "armor"), (shield, "shield"), (unheld, "bonus")):
        if item is not unheld:
            give(character, item)
        mark(character, item, role)
    return character


def page(client, club, character):
    return client.get(reverse("characters:detail", args=[club.slug, character.pk])).content.decode()


def test_hand_mode_text_and_button(club, shielded, player, login):
    html = page(login(player), club, shielded)
    assert "Entered by hand: 12. Worked out: 18." in html
    assert "Work out my AC" in html
    assert "Go back to entered by hand" not in html
    worn_url = reverse(
        "character_ac:worn", args=[club.slug, shielded.pk, shielded.worn_items.first().item_id]
    )
    assert worn_url in html
    assert "not held" in html


def test_worked_mode_text(club, shielded, player, login):
    set_method(shielded, "worked")
    html = page(login(player), club, shielded)
    assert "Chain Mail: 16" in html
    assert "18 with shield, 16 without" in html
    assert "Not used. Wearing armor" in html
    assert "Go back to entered by hand" in html
    assert "Work out my AC" not in html


def test_owner_past_window_asks_a_gm(club, shielded, player, game_master, login):
    from datetime import timedelta

    from django.utils import timezone

    from character_ac.models import CharacterAc

    set_method(shielded, "worked")
    CharacterAc.objects.update(at=timezone.now() - timedelta(days=2))
    assert "Ask your game master to go back to entered by hand." in page(
        login(player), club, shielded
    )
    assert "Go back to entered by hand" in page(login(game_master), club, shielded)


@pytest.mark.story("U882")
def test_blank_ac_panel_works_out_and_points_to_the_button(club, shielded, player, login):
    shielded.armor_class = None
    shielded.save()
    html = page(login(player), club, shielded)
    assert "AC 18" in html
    assert "Chain Mail: 16" in html
    assert "No AC is entered by hand" in html
    assert "Work out my AC" in html
    assert "Go back to entered by hand" not in html
    assert "Ask your game master to go back" not in html
