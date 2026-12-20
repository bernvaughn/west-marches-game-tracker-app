"""Tests for the feature admin pages."""

import pytest
from django.urls import reverse

from character_build.models import CharacterChoice
from character_options.models import (
    Background,
    CharacterClass,
    FeatureOption,
    OptionFeature,
    Species,
    Subclass,
)
from items.spell_scrolls import SRD_ATTRIBUTION

HX = {"HTTP_HX_REQUEST": "true"}

KINDS = ["species", "classes", "subclasses", "backgrounds"]


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.fixture
def sources(club, fighter):
    return {
        "species": (Species.objects.create(club=club, name="Elf"), "species"),
        "classes": (fighter, "character_class"),
        "subclasses": (
            Subclass.objects.create(club=club, character_class=fighter, name="Champion"),
            "subclass",
        ),
        "backgrounds": (Background.objects.create(club=club, name="Sage"), "background"),
    }


def url(name, club, kind, source, *args):
    return reverse(f"character_options:feature_{name}", args=[club.slug, kind, source.pk, *args])


def post_data(**extra):
    data = {"name": "Second Wind", "level": "1", "description": "Heal", "choice_count": "0"}
    data.update(extra)
    return data


def make(club, field, source, name="Rage", **extra):
    return OptionFeature.objects.create(club=club, name=name, **{field: source}, **extra)


@pytest.mark.django_db
@pytest.mark.story("U333")
@pytest.mark.parametrize("kind", KINDS)
def test_crud_for_each_source(club, club_admin, login, sources, kind):
    source, field = sources[kind]
    c = login(club_admin)
    assert c.get(url("create", club, kind, source)).status_code == 200
    r = c.post(
        url("create", club, kind, source),
        post_data(level="3", grants_skills=["stealth"], grants_saves=["dexterity"]),
    )
    assert r.status_code == 302
    feature = OptionFeature.objects.get(**{field: source})
    assert (feature.club, feature.level, feature.sort_order) == (club, 3, 10)
    assert feature.grants_skills == ["stealth"]
    assert feature.grants_saves == ["dexterity"]
    c.post(url("edit", club, kind, source, feature.pk), post_data(name="Renamed", level="5"))
    feature.refresh_from_db()
    assert (feature.name, feature.level) == ("Renamed", 5)
    assert feature.grants_skills == []
    html = c.get(url("list", club, kind, source)).content.decode()
    assert "Level 5" in html
    assert "Renamed" in html
    c.post(url("archive", club, kind, source, feature.pk))
    feature.refresh_from_db()
    assert not feature.is_active
    c.post(url("restore", club, kind, source, feature.pk))
    feature.refresh_from_db()
    assert feature.is_active
    assert c.get(url("delete", club, kind, source, feature.pk), **HX).status_code == 200
    assert c.post(url("delete", club, kind, source, feature.pk), **HX).status_code == 204
    assert not OptionFeature.objects.filter(pk=feature.pk).exists()


@pytest.mark.django_db
@pytest.mark.story("U333")
def test_all_errors_show_together(club, club_admin, login, sources):
    source, field = sources["species"]
    make(club, field, source, name="Darkvision")
    c = login(club_admin)
    r = c.post(
        url("create", club, "species", source),
        post_data(name="darkvision", level="99", choice_from_skills=["stealth"]),
    )
    html = r.content.decode()
    assert r.status_code == 200
    assert "Level must be 1 to 20." in html
    assert "already has a feature with that name" in html
    assert "Choose from must be empty when there is no choice." in html
    assert OptionFeature.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.story("U333")
def test_subclass_kind_only_for_classes(club, club_admin, login, sources):
    species, _ = sources["species"]
    c = login(club_admin)
    page = c.get(url("create", club, "species", species)).content.decode()
    assert 'value="subclass"' not in page
    r = c.post(
        url("create", club, "species", species),
        post_data(choice_kind="subclass", choice_count="1"),
    )
    assert "A subclass choice is only on a class feature." in r.content.decode()
    fighter, field = sources["classes"]
    assert 'value="subclass"' in c.get(url("create", club, "classes", fighter)).content.decode()
    data = post_data(name="Archetype", choice_kind="subclass", choice_count="1")
    assert c.post(url("create", club, "classes", fighter), data).status_code == 302
    r = c.post(url("create", club, "classes", fighter), {**data, "name": "Archetype 2"})
    assert "already has an active subclass choice" in r.content.decode()
    first = OptionFeature.objects.get(name="Archetype")
    c.post(url("archive", club, "classes", fighter, first.pk))
    second = make(club, field, fighter, "Other", choice_kind="subclass", choice_count=1)
    c.post(url("restore", club, "classes", fighter, first.pk))
    first.refresh_from_db()
    assert not first.is_active
    assert second.is_active


@pytest.mark.django_db
@pytest.mark.story("U333")
def test_choice_from_saves_as_list(club, club_admin, login, sources):
    species, field = sources["species"]
    c = login(club_admin)
    c.post(
        url("create", club, "species", species),
        post_data(
            choice_kind="skill",
            choice_count="2",
            choice_from_skills=["stealth", "arcana"],
            choice_from_feats=["origin"],
        ),
    )
    f = OptionFeature.objects.get(**{field: species})
    assert (f.choice_kind, f.choice_count) == ("skill", 2)
    assert f.choice_from == ["stealth", "arcana"]
    c.post(
        url("edit", club, "species", species, f.pk),
        post_data(choice_kind="feat", choice_count="1", choice_from_feats=["origin"]),
    )
    f.refresh_from_db()
    assert f.choice_from == ["origin"]


@pytest.mark.django_db
@pytest.mark.story("U333")
def test_options_add_edit_archive_restore_remove(club, club_admin, login, sources):
    species, field = sources["species"]
    f = make(club, field, species, "Lineage", choice_kind="option", choice_count=1)
    c = login(club_admin)
    r = c.post(url("option_add", club, "species", species, f.pk), {"name": "Drow"}, **HX)
    assert r.status_code == 200
    assert 'id="feature-options"' in r.content.decode()
    opt = FeatureOption.objects.get(feature=f)
    r = c.post(url("option_add", club, "species", species, f.pk), {"name": "DROW"}, **HX)
    assert r.status_code == 400
    assert "already has an option" in r.content.decode()
    r = c.post(
        url("option_edit", club, "species", species, f.pk, opt.pk), {"name": "High Elf"}, **HX
    )
    assert r.status_code == 200
    opt.refresh_from_db()
    assert opt.name == "High Elf"
    r = c.post(url("option_archive", club, "species", species, f.pk, opt.pk), **HX)
    assert "Players cannot pick until one option is active." in r.content.decode()
    opt.refresh_from_db()
    assert not opt.is_active
    c.post(url("option_restore", club, "species", species, f.pk, opt.pk), **HX)
    opt.refresh_from_db()
    assert opt.is_active
    r = c.post(url("option_delete", club, "species", species, f.pk, opt.pk))
    assert r.status_code == 302
    assert not FeatureOption.objects.filter(pk=opt.pk).exists()
    r = c.post(url("option_add", club, "species", species, f.pk), {"name": "Wood"})
    assert r.status_code == 302
    assert FeatureOption.objects.filter(feature=f).count() == 1


@pytest.mark.django_db
@pytest.mark.story("U333")
def test_picked_option_cannot_be_removed(club, club_admin, login, sources, character):
    species, field = sources["species"]
    f = make(club, field, species, "Lineage", choice_kind="option", choice_count=1)
    opt = FeatureOption.objects.create(feature=f, name="Drow")
    CharacterChoice.objects.create(character=character, feature=f, option=opt)
    c = login(club_admin)
    r = c.post(url("option_delete", club, "species", species, f.pk, opt.pk), **HX)
    assert r.status_code == 400
    assert "recorded pick" in r.content.decode()
    assert FeatureOption.objects.filter(pk=opt.pk).exists()


@pytest.mark.django_db
@pytest.mark.story("U333")
def test_picked_feature_archives_but_does_not_delete(club, club_admin, login, sources, character):
    species, field = sources["species"]
    f = make(club, field, species, "Lineage", choice_kind="option", choice_count=1)
    opt = FeatureOption.objects.create(feature=f, name="Drow")
    CharacterChoice.objects.create(character=character, feature=f, option=opt)
    c = login(club_admin)
    assert c.post(url("delete", club, "species", species, f.pk), **HX).status_code == 400
    assert OptionFeature.objects.filter(pk=f.pk).exists()
    c.post(url("archive", club, "species", species, f.pk))
    f.refresh_from_db()
    assert not f.is_active


@pytest.mark.django_db
@pytest.mark.story("U333")
def test_only_admins_and_club_scoping(
    club, other_club, club_admin, game_master, player, login, sources
):
    species, field = sources["species"]
    f = make(club, field, species)
    foreign = Species.objects.create(club=other_club, name="Orc")
    foreign_f = make(other_club, "species", foreign, "Rage")
    routes = [("list", []), ("create", []), ("edit", [f.pk])]
    posts = ["archive", "restore", "delete", "move"]
    for user in (game_master, player):
        c = login(user)
        for name, extra in routes:
            assert c.get(url(name, club, "species", species, *extra)).status_code == 404
        for name in posts:
            assert c.post(url(name, club, "species", species, f.pk)).status_code == 404
        assert c.post(url("create", club, "species", species), post_data()).status_code == 404
    c = login(club_admin)
    assert c.get(url("list", club, "species", foreign)).status_code == 404
    assert c.get(url("edit", club, "species", species, foreign_f.pk)).status_code == 404
    assert c.get(url("edit", club, "species", foreign, foreign_f.pk)).status_code == 404
    assert c.get(url("list", club, "monsters", species)).status_code == 404


@pytest.mark.django_db
@pytest.mark.story("U333")
def test_get_writes_nothing(club, club_admin, login, sources):
    species, field = sources["species"]
    f = make(club, field, species, choice_kind="option", choice_count=1)
    c = login(club_admin)
    for name, extra in (("list", []), ("create", []), ("edit", [f.pk]), ("delete", [f.pk])):
        assert c.get(url(name, club, "species", species, *extra)).status_code == 200
    assert c.get(url("archive", club, "species", species, f.pk)).status_code == 405
    assert OptionFeature.objects.count() == 1
    assert FeatureOption.objects.count() == 0


@pytest.mark.django_db
@pytest.mark.story("U333")
def test_move_stays_inside_a_level(club, club_admin, login, sources):
    species, field = sources["species"]
    a = make(club, field, species, "A", level=1, sort_order=10)
    b = make(club, field, species, "B", level=1, sort_order=20)
    other = make(club, field, species, "C", level=2, sort_order=5)
    c = login(club_admin)
    c.post(url("move", club, "species", species, b.pk), {"direction": "up"})
    for obj in (a, b, other):
        obj.refresh_from_db()
    assert b.sort_order < a.sort_order
    assert other.sort_order == 5
    assert (
        c.post(url("move", club, "species", species, b.pk), {"direction": "x"}).status_code == 400
    )


@pytest.mark.django_db
@pytest.mark.story("U335")
def test_links_srd_credit_and_layout_markup(club, club_admin, login, sources):
    c = login(club_admin)
    for kind in ("species", "classes", "backgrounds"):
        source, field = sources[kind]
        make(club, field, source, "One")
        page = c.get(reverse("character_options:list", args=[club.slug, kind])).content.decode()
        assert "Features (1)" in page
    fighter, _ = sources["classes"]
    page = c.get(reverse("character_options:subclass_list", args=[club.slug, fighter.pk]))
    assert "Features (0)" in page.content.decode()
    species, field = sources["species"]
    html = c.get(url("list", club, "species", species)).content.decode()
    assert "System Reference Document" not in html
    assert "wm-table-scroll" in html
    make(club, field, species, "Srd", is_srd=True, level=4)
    html = c.get(url("list", club, "species", species)).content.decode()
    assert SRD_ATTRIBUTION.split(" available")[0][:20] in html
    assert 'aria-label="Move Srd up"' in html


@pytest.mark.django_db
@pytest.mark.story("U455")
def test_class_feature_list_names_active_subclasses(club, club_admin, login, fighter):
    make(club, "character_class", fighter, name="Archetype", choice_kind="subclass", choice_count=1)
    Subclass.objects.create(club=club, character_class=fighter, name="Champion", sort_order=1)
    Subclass.objects.create(club=club, character_class=fighter, name="Hidden", is_active=False)
    Subclass.objects.create(club=club, character_class=fighter, name="Old", edition="2014")
    c = login(club_admin)
    html = c.get(url("list", club, "classes", fighter)).content.decode()
    assert "Subclasses: Old, Champion" in html
    assert "Hidden" not in html
    Subclass.objects.all().delete()
    html = c.get(url("list", club, "classes", fighter)).content.decode()
    assert "No active subclass for this edition yet" in html


@pytest.mark.django_db
@pytest.mark.story("U455")
def test_class_feature_list_subclass_queries_stay_flat(
    club, club_admin, login, fighter, django_assert_max_num_queries
):
    c = login(club_admin)
    Subclass.objects.create(club=club, character_class=fighter, name="Champion")
    make(club, "character_class", fighter, name="A0", choice_kind="subclass", choice_count=1)
    link = url("list", club, "classes", fighter)
    c.get(link)
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    with CaptureQueriesContext(connection) as one:
        c.get(link)
    for i in range(1, 6):
        make(club, "character_class", fighter, name=f"A{i}", level=i + 1, choice_kind="subclass")
    with CaptureQueriesContext(connection) as many:
        c.get(link)
    assert len(many) == len(one)


@pytest.mark.django_db
@pytest.mark.story("U333")
def test_tools_save_show_in_list_and_clear(club, club_admin, login, sources):
    source, field = sources["backgrounds"]
    c = login(club_admin)
    assert b"Herbalism Kit" in c.get(url("create", club, "backgrounds", source)).content
    r = c.post(
        url("create", club, "backgrounds", source),
        post_data(grants_tools=["herbalism_kit", "lute"]),
    )
    assert r.status_code == 302
    feature = OptionFeature.objects.get(**{field: source})
    assert feature.grants_tools == ["herbalism_kit", "lute"]
    html = c.get(url("list", club, "backgrounds", source)).content.decode()
    assert "Tools: Herbalism Kit, Lute (Musical Instrument)" in html
    c.post(url("edit", club, "backgrounds", source, feature.pk), post_data())
    feature.refresh_from_db()
    assert feature.grants_tools == []


@pytest.mark.django_db
@pytest.mark.story("U333")
def test_unknown_tool_is_refused(club, club_admin, login, sources):
    source, field = sources["backgrounds"]
    c = login(club_admin)
    r = c.post(url("create", club, "backgrounds", source), post_data(grants_tools=["nope"]))
    assert r.status_code == 200
    assert not OptionFeature.objects.filter(**{field: source}).exists()
