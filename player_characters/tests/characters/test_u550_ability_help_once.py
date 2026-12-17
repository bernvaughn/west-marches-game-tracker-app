"""Tests for U550: ability help appears once."""

import pytest
from django.urls import reverse

from player_characters.character_forms import CharacterForm

# Define ABILITY_NAMES directly to avoid import issues
ABILITY_NAMES = ["strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"]


@pytest.mark.story("U550")
@pytest.mark.django_db
def test_create_page_shows_help_once(club, login, player):
    """Create page shows help text once and sets aria-describedby."""
    # Create a character with some data
    data = {"name": "Test", "level": 1}
    for ability in ABILITY_NAMES:
        data[ability] = 10
    response = login(player).post(
        reverse("characters:create", kwargs={"club_slug": club.slug}), data=data, follow=True
    )
    assert response.status_code == 200
    html = response.content.decode()
    # Help text should appear exactly once
    assert html.count('id="ability-help"') == 1
    assert html.count("Whole number from 1 to 30. Leave blank until you choose.") == 1
    # No per-field help text
    form = CharacterForm(club=club)
    for ability in ABILITY_NAMES:
        assert form.fields[ability].help_text == ""
        assert "ability-help" in form.fields[ability].widget.attrs.get("aria-describedby", "")

    # Old model help text should not be present
    old_help = "Optional. Whole number from 1 to 30. Blank until the player chooses a score."
    assert old_help not in html


@pytest.mark.story("U550")
@pytest.mark.django_db
def test_edit_page_shows_help_once(club, login, player, character):
    """Edit page shows help text once and sets aria-describedby."""
    # Set character abilities
    character.strength = 12
    for ability in ABILITY_NAMES[1:]:
        setattr(character, ability, 10)
    character.save()
    response = login(player).get(
        reverse("characters:edit", kwargs={"club_slug": club.slug, "pk": character.pk})
    )
    assert response.status_code == 200
    html = response.content.decode()
    # Help text should appear exactly once
    assert html.count('id="ability-help"') == 1
    assert html.count("Whole number from 1 to 30. Leave blank until you choose.") == 1
    # No per-field help text
    form = CharacterForm(instance=character, club=club)
    for ability in ABILITY_NAMES:
        assert form.fields[ability].help_text == ""
        assert "ability-help" in form.fields[ability].widget.attrs.get("aria-describedby", "")
    # Old model help text should not be present
    old_help = "Optional. Whole number from 1 to 30. Blank until the player chooses a score."
    assert old_help not in html
