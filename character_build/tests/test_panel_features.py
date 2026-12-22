"""Tests for the features panel on the sheet."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from character_build import panel_features
from character_build.models import CharacterChoice
from character_options.models import (
    Background,
    CharacterClass,
    Feat,
    FeatureOption,
    OptionFeature,
    Species,
    Subclass,
)


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.fixture
def hero(character, fighter):
    character.class_option = fighter
    character.level = 5
    character.armor_class = 15
    character.save()
    return character


def feature(club, **kwargs):
    kwargs.setdefault("level", 1)
    return OptionFeature.objects.create(club=club, **kwargs)


def names(ctx):
    return [f.name for f in ctx["features"]]


def render(hero, club, login, player):
    url = reverse("characters:detail", args=[club.slug, hero.pk])
    response = login(player).get(url)
    assert response.status_code == 200
    return response.content.decode()


@pytest.mark.django_db
@pytest.mark.story("U865")
def test_one_list_newest_level_first_with_sources(club, hero, fighter):
    species = Species.objects.create(club=club, name="Elf")
    bg = Background.objects.create(club=club, name="Sage")
    feature(club, character_class=fighter, name="Second Wind", level=1)
    feature(club, character_class=fighter, name="Action Surge", level=2)
    feature(club, character_class=fighter, name="Extra Attack", level=5)
    feature(club, character_class=fighter, name="Fighting Style", level=1)
    feature(club, species=species, name="Trance")
    feature(club, background=bg, name="Researcher")
    hero.species_option = species
    hero.background_option = bg
    hero.save()
    ctx = panel_features.context(None, hero)
    assert names(ctx) == [
        "Extra Attack",
        "Action Surge",
        "Fighting Style",
        "Researcher",
        "Second Wind",
        "Trance",
    ]
    labels = {f.name: f.source_label for f in ctx["features"]}
    assert labels["Extra Attack"] == "Fighter (Class)"
    assert labels["Trance"] == "Elf (Species)"
    assert labels["Researcher"] == "Sage (Background)"


@pytest.mark.django_db
@pytest.mark.story("U865")
def test_equal_levels_sort_ignoring_case(club, hero, fighter):
    for name in ("cleave", "Bow", "axe"):
        feature(club, character_class=fighter, name=name, level=3)
    assert names(panel_features.context(None, hero)) == ["axe", "Bow", "cleave"]


@pytest.mark.django_db
@pytest.mark.story("U865")
def test_subclass_feature_appears_at_its_level_after_pick(club, hero, fighter):
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Champion")
    arch = feature(club, character_class=fighter, name="Archetype", level=3)
    arch.choice_kind = "subclass"
    arch.choice_count = 1
    arch.save()
    feature(club, character_class=fighter, name="Base", level=1)
    feature(club, subclass=sub, name="Crit", level=3)
    feature(club, subclass=sub, name="Survivor", level=7)
    assert "Crit" not in names(panel_features.context(None, hero))
    CharacterChoice.objects.create(character=hero, feature=arch, slot=0, subclass=sub)
    ctx = panel_features.context(None, hero)
    assert names(ctx) == ["Archetype", "Crit", "Base"]
    assert ctx["features"][1].source_label == "Champion (Subclass)"


def _view(name, level, kind=""):
    return panel_features.FeatureView(
        name=name, level=level, description="", is_srd=False, source_kind=kind
    )


@pytest.mark.story("U865")
def test_sort_puts_missing_level_last_and_traits_at_level_one():
    views = [
        _view("zeta", None, "class"),
        _view("Alpha", None, "class"),
        _view("Trait", None, "species"),
        _view("Bg", 1, "background"),
        _view("Top", 5, "class"),
        _view("Base", 1, "class"),
    ]
    result = [v.name for v in panel_features.sort_features(views)]
    assert result == ["Top", "Base", "Bg", "Trait", "Alpha", "zeta"]


@pytest.mark.django_db
@pytest.mark.story("U865")
def test_rendered_tab_has_no_group_headings(club, hero, fighter, login, player):
    feature(club, character_class=fighter, name="Second Wind", level=1)
    html = render(hero, club, login, player)
    assert "wm-build-group-title" not in html
    assert "Level 1 · Fighter (Class)" in html


@pytest.mark.django_db
@pytest.mark.story("U326")
def test_picks_notes_and_not_chosen_yet(club, hero, fighter, login, player):
    skills = feature(
        club,
        character_class=fighter,
        name="Skill Training",
        choice_kind="skill",
        choice_count=2,
        choice_from=["athletics", "history"],
    )
    exp = feature(club, character_class=fighter, name="Mastery", choice_kind="expertise")
    exp.choice_count = 1
    exp.choice_from = ["athletics"]
    exp.save()
    feat_slot = feature(club, character_class=fighter, name="Boost", choice_kind="feat")
    feat_slot.choice_count = 1
    feat_slot.save()
    opt = feature(club, character_class=fighter, name="Style", choice_kind="option")
    opt.choice_count = 1
    opt.save()
    FeatureOption.objects.create(feature=opt, name="Archery")
    alert = Feat.objects.create(club=club, name="Alert", category="origin", description="Be alert.")
    CharacterChoice.objects.create(
        character=hero, feature=skills, slot=0, skill="history", note="from tutor"
    )
    CharacterChoice.objects.create(character=hero, feature=exp, slot=0, skill="athletics")
    CharacterChoice.objects.create(character=hero, feature=feat_slot, slot=0, feat=alert)
    CharacterChoice.objects.create(
        character=hero, feature=opt, slot=0, option=opt.options.get(), note="bow"
    )
    html = render(hero, club, login, player)
    for text in ("History", "from tutor", "Athletics", "Alert", "Archery", "bow", "Origin"):
        assert text in html
    assert html.count("Not chosen yet") == 1  # the second skill slot


@pytest.mark.django_db
@pytest.mark.story("U326")
def test_srd_credit_only_with_srd_entries(club, hero, fighter, login, player):
    feature(club, character_class=fighter, name="Plain")
    assert "Wizards of the Coast" not in render(hero, club, login, player)
    feature(club, character_class=fighter, name="Srd Thing", is_srd=True)
    html = render(hero, club, login, player)
    assert "Wizards of the Coast" in html and "legalcode" in html


@pytest.mark.django_db
@pytest.mark.story("U326")
def test_nothing_for_custom_class(club, character, login, player):
    assert panel_features.context(None, character) is None
    assert 'id="sheet-features"' not in render(character, club, login, player)


@pytest.mark.django_db
@pytest.mark.story("U335")
def test_sheet_has_details_and_print_copy(club, hero, fighter, login, player):
    feature(club, character_class=fighter, name="Second Wind", description="Heal yourself.")
    html = render(hero, club, login, player)
    assert 'id="sheet-features"' in html
    assert '<details class="no-print' in html
    assert "d-none d-print-block" in html
    assert html.count("Heal yourself.") == 2


@pytest.mark.django_db
@pytest.mark.story("U326")
def test_query_count_stays_flat(club, hero, fighter):
    feature(club, character_class=fighter, name="A")
    feature(club, character_class=fighter, name="B")

    def count():
        with CaptureQueriesContext(connection) as ctx:
            panel_features.context(None, hero)
        return len(ctx)

    count()  # the first call loads the AC method once
    few = count()
    feat = Feat.objects.create(club=club, name="Alert")
    for i in range(28):
        f = feature(club, character_class=fighter, name=f"F{i}", choice_kind="feat")
        f.choice_count = 1
        f.save()
        CharacterChoice.objects.create(character=hero, feature=f, slot=0, feat=feat)
    assert count() == few


def _choice(club, fighter):
    return feature(
        club, character_class=fighter, name="Martial Archetype", choice_kind="subclass", level=3
    )


def _line(hero):
    ctx = panel_features.context(None, hero)
    return ctx["features"][0].subclass_line


@pytest.mark.django_db
@pytest.mark.story("U455")
def test_subclass_line_follows_the_club_list(club, hero, fighter):
    _choice(club, fighter)
    champ = Subclass.objects.create(
        club=club, character_class=fighter, name="Champion", sort_order=2
    )
    Subclass.objects.create(club=club, character_class=fighter, name="Battle Master", sort_order=1)
    assert _line(hero) == "Subclasses in your club: Battle Master, Champion."
    champ.name = "Gladiator"
    champ.save()
    assert _line(hero) == "Subclasses in your club: Battle Master, Gladiator."
    champ.is_active = False
    champ.save()
    assert _line(hero) == "Subclasses in your club: Battle Master."


@pytest.mark.django_db
@pytest.mark.story("U455")
def test_subclass_line_says_none_when_the_picked_subclass_is_off(club, hero, fighter):
    choice = _choice(club, fighter)
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Champion")
    CharacterChoice.objects.create(character=hero, feature=choice, slot=0, subclass=sub)
    sub.is_active = False
    sub.save()
    assert _line(hero) == "Your club has no Fighter subclass yet. Ask your club admin to add one."


@pytest.mark.django_db
@pytest.mark.story("U455")
def test_subclass_line_hides_other_edition(club, hero, fighter):
    _choice(club, fighter)
    hero.rules_edition = "2014"
    hero.save()
    Subclass.objects.create(club=club, character_class=fighter, name="Old", edition="2014")
    Subclass.objects.create(club=club, character_class=fighter, name="New", edition="2024")
    assert _line(hero) == "Subclasses in your club: Old."


@pytest.mark.django_db
@pytest.mark.story("U455")
def test_subclass_line_adds_no_query(club, hero, fighter):
    feature(club, character_class=fighter, name="A")
    Subclass.objects.create(club=club, character_class=fighter, name="Champion")

    def count():
        with CaptureQueriesContext(connection) as ctx:
            panel_features.context(None, hero)
        return len(ctx)

    count()  # the first call loads the AC method once
    before = count()
    for i in range(5):
        _choice(club, fighter).__class__.objects.filter(pk=OptionFeature.objects.last().pk).update(
            name=f"Choice {i}"
        )
    assert count() == before


@pytest.mark.django_db
@pytest.mark.story("U334")
def test_2014_srd_feature_shows_srd_51_credit(club, hero, fighter, login, player):
    hero.rules_edition = "2014"
    hero.save()
    feature(club, character_class=fighter, name="Old Thing", is_srd=True, edition="2014")
    html = render(hero, club, login, player)
    assert "System Reference Document 5.1" in html
    assert "System Reference Document 5.2.1" not in html


@pytest.mark.django_db
@pytest.mark.story("U334")
def test_srd_credit_wrap_class_on_sheet(club, hero, fighter, login, player):
    # create an SRD entry to ensure credit is rendered
    feature(club, character_class=fighter, name="Srd Feature", is_srd=True)
    html = render(hero, club, login, player)
    # check that the wrap class is present on both credit lines
    assert "wm-sheet-note wm-build-credit text-break" in html
    # ensure the legalcode token is still present
    assert "legalcode" in html
