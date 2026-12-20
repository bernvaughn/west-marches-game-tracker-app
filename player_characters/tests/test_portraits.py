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
    "Half-Elf",
    "Half-Orc",
    "Halfling",
    "Human",
    "Orc",
    "Tiefling",
}


@pytest.mark.story("U604")
@pytest.mark.story("U813")
def test_registry_uses_species_and_number_keys():
    entries = portraits.SILHOUETTES
    assert all(len(portraits.in_set(key)) == 5 for key, _ in portraits.SPECIES_SETS)
    keys = [s.key for s in entries]
    assert len(set(keys)) == len(entries)
    assert all(len(k) <= 32 for k in keys)
    assert all(name.casefold() not in key for name in DEFAULT_CLASSES for key in keys)
    assert SRD_SPECIES <= {s.species for s in entries}
    assert {s.species for s in entries} == {label for _, label in portraits.SPECIES_SETS}
    for s in entries:
        assert s.label == f"{s.species} {s.number}"
        assert s.key == f"{portraits.set_key_for_name(s.species)}_{s.number}"
    labels = [label for _, label in portraits.SPECIES_SETS]
    assert SRD_SPECIES <= set(labels)
    assert labels == sorted(labels, key=str.casefold)
    assert portraits.set_key_for_name("HALF-ELF") == "half_elf"
    assert portraits.set_key_for_name("Owlin") is None
    assert portraits.silhouette("dwarf_fighter") == portraits.silhouette("dwarf_1")
    assert portraits.canonical("nope") == ""
    assert portraits.silhouette("dwarf_1").species == "Dwarf"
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
    assert Character._meta.get_field("portrait").choices is None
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
    char = Character(name="Brunhild", portrait="dwarf_1", portrait_color="forest")
    html = render_to_string("components/portrait.html", {"character": char, "size": "lg"})
    assert re.search(r'<use href="[^"]*dwarf_1\.svg[^"]*#art"', html)
    assert "wm-portrait--lg" in html
    assert "wm-portrait--forest" in html
    assert "wm-portrait--initial" not in html
    assert 'aria-hidden="true"' in html
    assert "style=" not in html


@pytest.mark.story("U607")
def test_ordered_for_puts_matches_first():
    result = portraits.ordered_for("Dwarf")
    assert len(result) == len(portraits.SILHOUETTES)
    first = [s.key for s in result[:5]]
    assert first == [f"dwarf_{number}" for number in range(1, 6)]
    assert [s.key for s in portraits.ordered_for([])] == [s.key for s in portraits.SILHOUETTES]
