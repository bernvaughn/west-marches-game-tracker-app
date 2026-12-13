"""Tests for the SRD 5.2.1 spell data used by spell scroll imports."""

from items.spell_scrolls import (
    SCHOOLS,
    SPELLS,
    SRD_ATTRIBUTION,
    SRD_LICENSE_URL,
    SRD_SOURCE_URL,
)

EXPECTED_COUNTS = {0: 27, 1: 57, 2: 57, 3: 42, 4: 34, 5: 38, 6: 31, 7: 20, 8: 17, 9: 16}
EXPECTED_SCHOOLS = {
    "abjuration",
    "conjuration",
    "divination",
    "enchantment",
    "evocation",
    "illusion",
    "necromancy",
    "transmutation",
}


def _by_level():
    counts = {}
    for _name, level, _school in SPELLS:
        counts[level] = counts.get(level, 0) + 1
    return counts


def test_spell_count():
    assert len(SPELLS) == 339


def test_per_level_counts():
    assert _by_level() == EXPECTED_COUNTS


def test_no_duplicate_names():
    names = [name for name, _level, _school in SPELLS]
    assert len(names) == len(set(names))


def test_schools_exactly_the_eight_srd_schools():
    assert set(SCHOOLS) == EXPECTED_SCHOOLS
    assert len(SCHOOLS) == 8


def test_levels_zero_to_nine_only():
    assert set(level for _name, level, _school in SPELLS) == set(EXPECTED_COUNTS)


def test_no_curly_apostrophes():
    for name, _level, _school in SPELLS:
        assert "\u2019" not in name


def test_no_ocr_glitch_inside_a_word():
    # An OCR glitch such as "SplASh" creates a lowercase-uppercase run
    # inside a word (e.g. ``[a-z][A-Z]``).
    import re

    glitch = re.compile(r"[a-z][A-Z]")
    for name, _level, _school in SPELLS:
        assert not glitch.search(name), name


def test_spot_checks():
    by_name = {name: (level, school) for name, level, school in SPELLS}
    assert by_name["Fireball"] == (3, "evocation")
    assert by_name["Fire Bolt"] == (0, "evocation")
    assert by_name["Wish"] == (9, "conjuration")
    assert by_name["Acid Splash"] == (0, "evocation")
    assert by_name["Hunter's Mark"] == (1, "divination")


def test_attribution_is_named_constant_with_urls_and_ccby():
    assert SRD_ATTRIBUTION
    assert SRD_SOURCE_URL in SRD_ATTRIBUTION
    assert SRD_LICENSE_URL in SRD_ATTRIBUTION
    assert "Creative Commons Attribution 4.0" in SRD_ATTRIBUTION
