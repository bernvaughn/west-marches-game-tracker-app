import re

import pytest
from django.contrib.staticfiles import finders
from django.template.loader import render_to_string

from accounts.design_tokens import contrast_ratio, read_tokens
from character_options.defaults import DEFAULT_CLASSES
from player_characters import portraits
from player_characters.models import Character

SRD_SPECIES = {
    "Dragonborn",
    "Dwarf",
    "Elf",
    "Gnome",
    "Goliath",
    "Halfling",
    "Human",
    "Orc",
    "Tiefling",
}


@pytest.mark.story("U604")
def test_registry_covers_srd_classes_and_species():
    entries = portraits.SILHOUETTES
    assert len(entries) == 16
    keys = [s.key for s in entries]
    assert len(set(keys)) == 16
    assert all(len(k) <= 32 for k in keys)
    assert {s.char_class for s in entries} == set(DEFAULT_CLASSES)
    assert {s.species for s in entries} == SRD_SPECIES
    for s in entries:
        assert s.label == f"{s.species} {s.char_class.lower()}"
    assert portraits.silhouette("dwarf_fighter").species == "Dwarf"
    assert portraits.silhouette("nope") is None


@pytest.mark.story("U604")
def test_colours_match_tokens_and_pass_contrast():
    tokens = read_tokens()
    assert len(portraits.COLORS) == 8
    assert portraits.DEFAULT_COLOR == "crimson"
    for c in portraits.COLORS:
        assert tokens[c.token] == c.hex
        assert contrast_ratio("#ffffff", c.hex) >= 4.5
        assert contrast_ratio(c.hex, tokens["--wm-surface"]) >= 3


@pytest.mark.story("U604")
def test_css_has_a_rule_per_colour():
    with open(finders.find("css/components.css"), encoding="utf-8") as fh:
        css = fh.read()
    for c in portraits.COLORS:
        assert re.search(rf"\.wm-portrait--{c.key}\s*\{{", css)


@pytest.mark.story("U605")
@pytest.mark.django_db
def test_new_character_has_no_portrait_and_crimson(character):
    character.refresh_from_db()
    assert character.portrait == ""
    assert character.portrait_color == "crimson"
    assert Character._meta.get_field("portrait").choices == portraits.SILHOUETTE_CHOICES
    assert Character._meta.get_field("portrait_color").choices == portraits.COLOR_CHOICES


@pytest.mark.story("U605")
def test_include_without_portrait_draws_initial():
    char = Character(name="brunhild")
    html = render_to_string("components/portrait.html", {"character": char})
    assert "wm-portrait--initial" in html
    assert ">B<" in html
    assert "<use" not in html
    assert "wm-portrait--md" in html
    assert "wm-portrait--crimson" in html
    assert "style=" not in html


@pytest.mark.story("U605")
def test_include_with_portrait_draws_silhouette():
    char = Character(name="Brunhild", portrait="dwarf_fighter", portrait_color="forest")
    html = render_to_string("components/portrait.html", {"character": char, "size": "lg"})
    assert re.search(r'<use href="[^"]*dwarf_fighter\.svg[^"]*#art"', html)
    assert "wm-portrait--lg" in html
    assert "wm-portrait--forest" in html
    assert "wm-portrait--initial" not in html
    assert 'aria-hidden="true"' in html
    assert "style=" not in html


@pytest.mark.story("U607")
def test_ordered_for_puts_matches_first():
    result = portraits.ordered_for("Dwarf", "fighter")
    assert len(result) == 16
    first = [s.key for s in result[:3]]
    assert first == ["dwarf_fighter", "goliath_fighter", "dwarf_cleric"]
    assert [s.key for s in portraits.ordered_for([], [])] == [s.key for s in portraits.SILHOUETTES]
