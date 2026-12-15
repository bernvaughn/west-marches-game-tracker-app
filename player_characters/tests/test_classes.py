"""Tests for multiclass data and the class service."""

import pytest

from accounts.features import feature_enabled
from accounts.features_open_work import open_work_counts
from character_options.models import CharacterClass
from character_options.services import delete_blockers
from player_characters import classes
from player_characters.classes import ClassLevelError
from player_characters.models import Character, CharacterAddedClass, CharacterLevelChange

# Provisional: Round 57 ids ("Existing characters keep their class",
# "A club turns multiclassing off") are not in docs/USER_STORIES.md yet.
KEEP = pytest.mark.story("U326")
SWITCH = pytest.mark.story("U326")


@pytest.fixture
def gm(club, game_master):
    from accounts.models import Membership

    return Membership.objects.get(user=game_master, club=club)


@pytest.fixture
def wizard(club):
    return CharacterClass.objects.create(club=club, name="Wizard")


@pytest.fixture
def rogue(club):
    return CharacterClass.objects.create(club=club, name="Rogue")


@pytest.fixture
def fighter3(character, char_class):
    character.class_option = char_class
    character.char_class = "Fighter"
    character.level = 3
    character.save()
    return character


@pytest.fixture
def multi(fighter3, wizard):
    CharacterAddedClass.objects.create(character=fighter3, character_class=wizard, levels=2)
    fighter3.level = 5
    fighter3.save()
    return fighter3


def history(character):
    return CharacterLevelChange.objects.filter(character=character)


@KEEP
def test_no_class(character):
    assert classes.class_rows(character) == []
    assert classes.class_summary(character) == ""


@KEEP
def test_custom_class(character):
    character.char_class = "Homebrew"
    character.level = 4
    rows = classes.class_rows(character)
    assert [(r.name, r.level, r.is_first, r.character_class) for r in rows] == [
        ("Homebrew", 4, True, None)
    ]
    assert classes.class_summary(character) == "Homebrew"


@KEEP
def test_single_class_summary_is_char_class(fighter3):
    assert classes.class_summary(fighter3) == fighter3.char_class == "Fighter"
    assert fighter3.class_summary == "Fighter"


@KEEP
def test_multiclass_rows_and_summary(multi):
    assert [(r.name, r.level) for r in classes.class_rows(multi)] == [("Fighter", 3), ("Wizard", 2)]
    assert multi.class_summary == "Fighter 3 / Wizard 2"


@KEEP
def test_level_up_first_class(fighter3, gm):
    row = classes.level_up(fighter3, to_level=4, classes=[None], by=gm)
    fighter3.refresh_from_db()
    assert fighter3.level == 4
    assert not fighter3.added_classes.exists()
    assert (row.kind, row.total_before, row.total_after, row.class_name) == (
        "level_up",
        3,
        4,
        "Fighter",
    )
    assert history(fighter3).count() == 1


@SWITCH
def test_level_up_new_class_switch_on(fighter3, wizard, gm):
    row = classes.level_up(fighter3, to_level=5, classes=[wizard, wizard], by=gm)
    fighter3.refresh_from_db()
    assert fighter3.class_summary == "Fighter 3 / Wizard 2"
    assert fighter3.level == 5
    assert row.character_class == wizard
    assert history(fighter3).count() == 1


@SWITCH
def test_level_up_new_class_switch_off(fighter3, wizard, club, club_features_off, gm):
    club_features_off(club, "multiclassing")
    assert not feature_enabled(club, "multiclassing")
    fighter3.refresh_from_db()
    with pytest.raises(ClassLevelError):
        classes.level_up(fighter3, to_level=4, classes=[wizard], by=gm)
    assert not history(fighter3).exists()


@SWITCH
def test_level_up_existing_added_class_switch_off(multi, wizard, club, club_features_off, gm):
    club_features_off(club, "multiclassing")
    classes.level_up(multi, to_level=6, classes=[wizard], by=gm)
    assert multi.class_summary == "Fighter 3 / Wizard 3"


def test_level_up_rejects_bad_input(fighter3, wizard, gm):
    with pytest.raises(ClassLevelError):
        classes.level_up(fighter3, to_level=3, classes=[], by=gm)
    with pytest.raises(ClassLevelError):
        classes.level_up(fighter3, to_level=5, classes=[None], by=gm)
    with pytest.raises(ClassLevelError):
        classes.level_up(fighter3, to_level=21, classes=[None] * 18, by=gm)


def test_level_up_choices_without_switch_hides_new(fighter3, wizard, club, club_features_off):
    assert [r.name for r in classes.level_up_choices(fighter3)] == ["Fighter", "Wizard"]
    club_features_off(club, "multiclassing")
    fighter3.refresh_from_db()
    assert [r.name for r in classes.level_up_choices(fighter3)] == ["Fighter"]


@KEEP
def test_set_class_levels_add_move_remove(fighter3, wizard, rogue, gm):
    row = classes.set_class_levels(fighter3, {None: 2, wizard.pk: 1}, by=gm, note="fix")
    fighter3.refresh_from_db()
    assert row.kind == "corrected"
    assert row.note == "fix"
    assert fighter3.level == 3
    assert fighter3.class_summary == "Fighter 2 / Wizard 1"
    classes.set_class_levels(fighter3, {None: 1, wizard.pk: 3, rogue.pk: 1}, by=gm)
    fighter3.refresh_from_db()
    assert fighter3.class_summary == "Fighter 1 / Wizard 3 / Rogue 1"
    assert fighter3.level == 5
    classes.set_class_levels(fighter3, {wizard.pk: 0}, by=gm)
    fighter3.refresh_from_db()
    assert fighter3.class_summary == "Fighter 1 / Rogue 1"
    assert fighter3.level == 2
    assert history(fighter3).count() == 3


def test_set_class_levels_rejects(multi, rogue, gm):
    with pytest.raises(ClassLevelError):
        classes.set_class_levels(multi, {None: 0}, by=gm)
    with pytest.raises(ClassLevelError):
        classes.set_class_levels(multi, {None: 19}, by=gm)
    with pytest.raises(ClassLevelError):
        classes.set_class_levels(multi, {999999: 1}, by=gm)
    with pytest.raises(ClassLevelError):
        classes.set_class_levels(multi, {multi.class_option_id: 1}, by=gm)
    multi.refresh_from_db()
    assert multi.level == 5
    assert not history(multi).exists()


def test_set_class_levels_no_op(multi, wizard, gm):
    assert classes.set_class_levels(multi, {None: 3, wizard.pk: 2}, by=gm) is None
    assert not history(multi).exists()


def test_set_class_levels_new_class_needs_switch(fighter3, wizard, club, club_features_off, gm):
    club_features_off(club, "multiclassing")
    fighter3.refresh_from_db()
    with pytest.raises(ClassLevelError):
        classes.set_class_levels(fighter3, {wizard.pk: 1}, by=gm)


@KEEP
def test_check_edit(multi, char_class, wizard, rogue):
    assert classes.check_edit(multi, 5, char_class) == []
    assert classes.check_edit(multi, None, char_class)
    assert classes.check_edit(multi, 5, None, "")
    assert classes.check_edit(multi, 5, wizard)
    assert classes.check_edit(multi, 2, char_class)
    assert classes.check_edit(multi, 5, rogue) == []


@KEEP
def test_check_edit_without_added_classes(fighter3):
    assert classes.check_edit(fighter3, None, None, "") == []


def test_record_edit_only_on_change(fighter3, gm):
    before = classes.edit_snapshot(fighter3)
    assert classes.record_edit(fighter3, before, by=gm) is None
    fighter3.level = 6
    row = classes.record_edit(fighter3, before, by=gm)
    assert (row.kind, row.total_before, row.total_after) == ("edited", 3, 6)
    assert history(fighter3).count() == 1


def test_prefetch_classes_fixed_queries(
    club, player, char_class, wizard, django_assert_num_queries
):
    from accounts.models import Membership

    owner = Membership.objects.get(user=player, club=club)

    def make(n):
        for i in range(n):
            c = Character.objects.create(
                club=club,
                owner=owner,
                name=f"C{i}",
                level=4,
                class_option=char_class,
                char_class="Fighter",
            )
            CharacterAddedClass.objects.create(character=c, character_class=wizard, levels=1)

    def run():
        return [classes.class_summary(c) for c in classes.prefetch_classes(Character.objects.all())]

    make(1)
    with django_assert_num_queries(2) as ctx:
        run()
    count = len(ctx.captured_queries)
    make(2)
    with django_assert_num_queries(count):
        assert len(run()) == 3


@SWITCH
def test_switch_defaults_on_and_open_work(multi, club):
    assert feature_enabled(club, "multiclassing")
    assert open_work_counts(club, "multiclassing") == [
        ("Characters with more than one class keep them", 1)
    ]


def test_delete_blockers_for_added_class(multi, wizard):
    assert "1 multiclass character" in delete_blockers("classes", wizard)
