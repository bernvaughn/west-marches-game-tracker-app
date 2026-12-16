"""Tests for the third-caster spell slot starter on the feature form."""

import pytest
from django.urls import reverse

from character_build import panel_features
from character_build.models import CharacterChoice
from character_options import rules, spell_slots
from character_options.feature_numbers import level_row
from character_options.forms_features import format_level_table
from character_options.models import CharacterClass, OptionFeature, Subclass

STORY = pytest.mark.story("U454")


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.fixture
def subclass(club, fighter):
    return Subclass.objects.create(club=club, character_class=fighter, name="Eldritch Knight")


def url(name, club, kind, source, *args):
    return reverse(f"character_options:feature_{name}", args=[club.slug, kind, source.pk, *args])


def post_data(**extra):
    data = {"name": "Spellcasting", "level": "3", "description": "Cast", "choice_count": "0"}
    data.update(extra)
    return data


STARTER = format_level_table(spell_slots.third_caster_table())


@STORY
def test_multiclass_table_spot_checks():
    table = spell_slots.MULTICLASS_SLOTS
    assert table[1] == (2, 0, 0, 0, 0, 0, 0, 0, 0)
    assert table[5] == (4, 3, 2, 0, 0, 0, 0, 0, 0)
    assert table[17] == (4, 3, 3, 3, 2, 1, 1, 1, 1)
    assert table[20] == (4, 3, 3, 3, 3, 2, 2, 1, 1)


@STORY
@pytest.mark.parametrize(
    ("level", "values"),
    [
        (3, ["2", "", "", ""]),
        (7, ["4", "2", "", ""]),
        (13, ["4", "3", "2", ""]),
        (19, ["4", "3", "3", "1"]),
    ],
)
def test_starter_rows(level, values):
    table = spell_slots.third_caster_table()
    assert level_row(table, level)["values"] == values
    assert level_row(table, 2) is None
    assert "level_table" not in rules.feature_field_errors({"level_table": table})


@pytest.mark.django_db
@STORY
def test_fill_shows_starter_and_saves_only_on_submit(club, club_admin, login, subclass):
    c = login(club_admin)
    create = url("create", club, "subclasses", subclass)
    response = c.post(create, post_data(fill_table="third_caster"))
    assert response.status_code == 200
    assert response.context["form"]["level_table"].value() == STARTER
    assert response.context["form"]["name"].value() == "Spellcasting"
    assert not response.context["form"].errors
    assert OptionFeature.objects.count() == 0
    saved = c.post(create, post_data(level_table=STARTER))
    assert saved.status_code == 302
    assert OptionFeature.objects.get().level_table == spell_slots.third_caster_table()


@pytest.mark.django_db
@STORY
def test_fill_on_edit_keeps_stored_table(club, club_admin, login, subclass):
    feature = OptionFeature.objects.create(club=club, subclass=subclass, name="Old", level=3)
    c = login(club_admin)
    response = c.post(
        url("edit", club, "subclasses", subclass, feature.pk),
        post_data(name="Old", fill_table="third_caster"),
    )
    assert response.status_code == 200
    assert response.context["form"]["level_table"].value() == STARTER
    feature.refresh_from_db()
    assert feature.level_table == {}


@pytest.mark.django_db
@STORY
def test_button_only_on_subclass_form(club, club_admin, login, fighter, subclass):
    c = login(club_admin)
    sub_html = c.get(url("create", club, "subclasses", subclass)).content.decode()
    class_html = c.get(url("create", club, "classes", fighter)).content.decode()
    assert "Fill third-caster spell slots" in sub_html
    assert "Fill third-caster spell slots" not in class_html


@pytest.mark.django_db
@STORY
def test_non_admin_gets_404(club, player, login, subclass):
    feature = OptionFeature.objects.create(club=club, subclass=subclass, name="Old", level=3)
    c = login(player)
    edit = url("edit", club, "subclasses", subclass, feature.pk)
    assert c.get(edit).status_code == 404
    assert c.post(edit, post_data(name="Old", fill_table="third_caster")).status_code == 404
    feature.refresh_from_db()
    assert feature.level_table == {}


@pytest.mark.django_db
@STORY
def test_sheet_shows_slot_row(club, character, fighter, subclass):
    character.class_option = fighter
    character.level = 7
    character.save()
    arch = OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Archetype",
        level=3,
        choice_kind="subclass",
        choice_count=1,
    )
    OptionFeature.objects.create(
        club=club,
        subclass=subclass,
        name="Spellcasting",
        level=3,
        level_table=spell_slots.third_caster_table(),
    )
    CharacterChoice.objects.create(character=character, feature=arch, slot=0, subclass=subclass)
    ctx = panel_features.context(None, character)
    found = {f.name: f.level_text for g in ctx["groups"] for f in g.features}
    assert found["Spellcasting"] == "1st: 4 · 2nd: 2 · 3rd: — · 4th: —"


@pytest.mark.django_db
@STORY
def test_hint_shows_once_under_table_field(club, club_admin, login, subclass):
    html = login(club_admin).get(url("create", club, "subclasses", subclass)).content.decode()
    hint = "Press Fill third-caster spell slots."
    assert html.count(hint) == 1
    assert html.index('id="id_level_table_help"') < html.index(hint)
    assert html.index(hint) > html.index('name="level_table"')
