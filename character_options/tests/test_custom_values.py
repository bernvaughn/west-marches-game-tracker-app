"""Tests for linking custom species, class and background text to options."""

import pytest

from accounts.models import Membership
from character_build.build import load_build
from character_options import custom_values as cv
from character_options.models import (
    CharacterClass,
    CustomValueReview,
    OptionFeature,
    Species,
)
from player_characters.models import Character, CharacterAddedClass
from player_items.models import PlayerNotice

pytestmark = pytest.mark.story("U517")


def _char(club, player, name, **kw):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(club=club, owner=owner, name=name, **kw)


@pytest.mark.django_db
def test_pending_groups_group_spellings_and_skip_linked_and_kept(club, player, club_admin):
    a = _char(club, player, "A", species="Elfish")
    b = _char(club, player, "B", species="  elfish ")
    c = _char(club, player, "C", species="Elfish")
    linked = Species.objects.create(club=club, name="Human")
    _char(club, player, "D", species="Human", species_option=linked)
    _char(club, player, "E", species="")
    cv.keep_custom(club, "species", c, club_admin)
    groups = cv.pending_groups(club)
    assert len(groups) == 1
    group = groups[0]
    assert group["kind"] == "species" and group["key"] == "elfish"
    assert set(group["characters"]) == {a, b}
    assert group["display"] == "elfish" or group["display"] == "Elfish"
    assert group["suggested"] is None
    assert cv.pending_total(club) == 1


@pytest.mark.django_db
def test_add_and_link_renames_and_links_without_resave(club, player, club_admin):
    a = _char(club, player, "A", species="elfish")
    b = _char(club, player, "B", species="Elfish ")
    option, (linked, skipped) = cv.add_and_link(
        club, "species", "elfish", "Elf-kin", "", club_admin
    )
    OptionFeature.objects.create(club=club, species=option, name="Elf Sight", level=1)
    assert {c.pk for c in linked} == {a.pk, b.pk} and skipped == []
    for ch in (a, b):
        ch.refresh_from_db()
        assert ch.species_option == option and ch.species == "Elf-kin"
    assert [f.name for f in load_build(a).features] == ["Elf Sight"]
    assert PlayerNotice.objects.filter(character=a, text__contains="Elf-kin").count() == 1
    assert CustomValueReview.objects.filter(outcome="added", species=option).count() == 2
    again = cv.link_group(club, "species", "elfish", option, "added", club_admin)
    assert again == ([], [])


@pytest.mark.django_db
def test_match_and_link_other_club_untouched(club, other_club, player, club_admin):
    a = _char(club, player, "A", species="Dwarfy")
    option = Species.objects.create(club=club, name="Dwarf")
    linked, _ = cv.match_and_link(club, "species", "dwarfy", option, club_admin)
    assert linked == [a]
    a.refresh_from_db()
    assert a.species_option == option
    assert CustomValueReview.objects.get().outcome == "matched"


@pytest.mark.django_db
def test_class_clash_is_skipped_and_level_change_recorded(club, player, club_admin):
    option = CharacterClass.objects.create(club=club, name="Bard")
    clash = _char(club, player, "Clash", char_class="Bardic", level=5)
    ok = _char(club, player, "Ok", char_class="bardic", level=3)
    CharacterAddedClass.objects.create(character=clash, character_class=option, levels=2)
    linked, skipped = cv.match_and_link(club, "classes", "bardic", option, club_admin)
    assert linked == [ok] and skipped == [clash]
    clash.refresh_from_db()
    assert clash.class_option is None and clash.char_class == "Bardic"
    ok.refresh_from_db()
    assert ok.class_option == option and ok.char_class == "Bard"
    assert ok.level_changes.filter(kind="edited").count() == 1


@pytest.mark.django_db
def test_keep_custom_leaves_sheet_and_returns_when_text_changes(club, player, club_admin):
    a = _char(club, player, "A", species="Elfish")
    b = _char(club, player, "B", species="Elfish")
    cv.keep_custom(club, "species", a, club_admin)
    assert cv.review_states(a)["species"] == "kept"
    assert cv.review_states(b)["species"] == "pending"
    a.refresh_from_db()
    assert a.species == "Elfish" and a.species_option is None
    assert cv.pending_groups(club)[0]["characters"] == [b]
    a.species = "Other"
    a.save()
    assert cv.review_states(a)["species"] == "pending"
    assert PlayerNotice.objects.filter(character=a).count() == 1


@pytest.mark.django_db
def test_options_needing_features_and_dismiss(club, player, club_admin):
    _char(club, player, "A", char_class="Wizzy")
    option, _ = cv.add_and_link(club, "classes", "wizzy", "Wizzy", "", club_admin)
    assert OptionFeature.objects.filter(character_class=option, choice_kind="subclass").exists()
    assert [x["option"] for x in cv.options_needing_features(club)] == [option]
    assert cv.pending_total(club) == 1
    cv.dismiss_features_prompt(club, "classes", option)
    assert cv.options_needing_features(club) == []
    other, _ = cv.add_and_link(club, "species", "none", "Nothing", "", club_admin)
    OptionFeature.objects.create(club=club, species=other, name="X", level=1)
    assert [x["option"] for x in cv.options_needing_features(club)] == []
