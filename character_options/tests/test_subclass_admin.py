"""Tests for the subclass admin pages."""

import pytest
from django.urls import reverse

from character_build.models import CharacterChoice
from character_options.models import CharacterClass, OptionFeature, Subclass
from items.spell_scrolls import SRD_ATTRIBUTION

HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter", sort_order=10)


@pytest.fixture
def wizard(club):
    return CharacterClass.objects.create(club=club, name="Wizard", sort_order=20)


def url(name, club, *args):
    return reverse(f"character_options:subclass_{name}", args=[club.slug, *args])


def make(club, cls, name, **extra):
    return Subclass.objects.create(club=club, character_class=cls, name=name, **extra)


@pytest.mark.django_db
@pytest.mark.story("U331")
def test_create_edit_over_plain_post(club, club_admin, login, fighter):
    c = login(club_admin)
    r = c.post(url("create", club, fighter.pk), {"name": " Champion ", "description": "Crits"})
    assert r.status_code == 302
    sub = Subclass.objects.get(character_class=fighter)
    assert (sub.name, sub.club, sub.sort_order) == ("Champion", club, 10)
    c.post(url("edit", club, fighter.pk, sub.pk), {"name": "Champ", "description": "x"})
    sub.refresh_from_db()
    assert (sub.name, sub.description) == ("Champ", "x")


@pytest.mark.django_db
@pytest.mark.story("U331")
def test_create_over_htmx_and_invalid(club, club_admin, login, fighter):
    c = login(club_admin)
    assert c.get(url("create", club, fighter.pk), **HX).status_code == 200
    r = c.post(url("create", club, fighter.pk), {"name": "Battle Master"}, **HX)
    assert r.status_code == 204
    assert "optionsChanged" in r["HX-Trigger"]
    r = c.post(url("create", club, fighter.pk), {"name": ""}, **HX)
    assert r.status_code == 400


@pytest.mark.django_db
@pytest.mark.story("U331")
def test_names_unique_per_class_ignoring_case(club, club_admin, login, fighter, wizard):
    make(club, fighter, "Champion")
    c = login(club_admin)
    r = c.post(url("create", club, fighter.pk), {"name": "champion"})
    assert r.status_code == 200
    assert Subclass.objects.filter(character_class=fighter).count() == 1
    c.post(url("create", club, wizard.pk), {"name": "champion"})
    assert Subclass.objects.filter(character_class=wizard).count() == 1


@pytest.mark.django_db
@pytest.mark.story("U331")
def test_archive_restore(club, club_admin, login, fighter):
    sub = make(club, fighter, "Champion")
    c = login(club_admin)
    c.post(url("archive", club, fighter.pk, sub.pk))
    sub.refresh_from_db()
    assert not sub.is_active
    assert "Archived" in c.get(url("list", club, fighter.pk)).content.decode()
    c.post(url("restore", club, fighter.pk, sub.pk))
    sub.refresh_from_db()
    assert sub.is_active


@pytest.mark.django_db
@pytest.mark.story("U331")
def test_move_stays_within_class(club, club_admin, login, fighter, wizard):
    a = make(club, fighter, "A", sort_order=10)
    b = make(club, fighter, "B", sort_order=20)
    w = make(club, wizard, "W", sort_order=15)
    c = login(club_admin)
    c.post(url("move", club, fighter.pk, b.pk), {"direction": "up"})
    a.refresh_from_db()
    b.refresh_from_db()
    w.refresh_from_db()
    assert b.sort_order < a.sort_order
    assert w.sort_order == 15
    assert c.post(url("move", club, fighter.pk, b.pk), {"direction": "no"}).status_code == 400


@pytest.mark.django_db
@pytest.mark.story("U331")
def test_delete_unused_and_blocked_by_pick(club, club_admin, login, fighter, character):
    sub = make(club, fighter, "Champion")
    used = make(club, fighter, "Battle Master")
    feature = OptionFeature.objects.create(
        club=club, name="Subclass", character_class=fighter, choice_kind="subclass"
    )
    CharacterChoice.objects.create(character=character, feature=feature, subclass=used)
    c = login(club_admin)
    assert c.get(url("delete", club, fighter.pk, sub.pk), **HX).status_code == 200
    assert c.post(url("delete", club, fighter.pk, sub.pk), **HX).status_code == 204
    assert not Subclass.objects.filter(pk=sub.pk).exists()

    r = c.get(url("delete", club, fighter.pk, used.pk), **HX)
    assert "recorded pick" in r.content.decode()
    r = c.post(url("delete", club, fighter.pk, used.pk), **HX)
    assert r.status_code == 400
    assert Subclass.objects.filter(pk=used.pk).exists()
    c.post(url("archive", club, fighter.pk, used.pk))
    used.refresh_from_db()
    assert not used.is_active


@pytest.mark.django_db
@pytest.mark.story("U331")
def test_only_admins_and_club_scoping(
    club, other_club, club_admin, game_master, player, login, fighter
):
    sub = make(club, fighter, "Champion")
    foreign = CharacterClass.objects.create(club=other_club, name="Rogue")
    foreign_sub = make(other_club, foreign, "Thief")
    routes = [
        ("list", []),
        ("create", []),
        ("edit", [sub.pk]),
        ("archive", [sub.pk]),
        ("restore", [sub.pk]),
        ("delete", [sub.pk]),
        ("move", [sub.pk]),
    ]
    for user in (game_master, player):
        c = login(user)
        for name, extra in routes:
            u = url(name, club, fighter.pk, *extra)
            assert c.post(u).status_code == 404, name
        assert c.get(url("list", club, fighter.pk)).status_code == 404
    c = login(club_admin)
    assert c.get(url("list", club, foreign.pk)).status_code == 404
    assert c.get(url("edit", club, fighter.pk, foreign_sub.pk)).status_code == 404
    assert c.get(url("edit", club, foreign.pk, foreign_sub.pk)).status_code == 404
    assert "Thief" not in c.get(url("list", club, fighter.pk)).content.decode()


@pytest.mark.django_db
@pytest.mark.story("U331")
def test_get_writes_nothing(club, club_admin, login, fighter):
    sub = make(club, fighter, "Champion")
    c = login(club_admin)
    for name in ("list", "create"):
        c.get(url(name, club, fighter.pk))
    c.get(url("edit", club, fighter.pk, sub.pk))
    c.get(url("delete", club, fighter.pk, sub.pk))
    assert c.get(url("archive", club, fighter.pk, sub.pk)).status_code == 405
    assert Subclass.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.story("U335")
def test_srd_credit_and_classes_link(club, club_admin, login, fighter):
    make(club, fighter, "Champion")
    c = login(club_admin)
    assert "System Reference Document" not in c.get(url("list", club, fighter.pk)).content.decode()
    make(club, fighter, "Berserker", is_srd=True)
    html = c.get(url("list", club, fighter.pk)).content.decode()
    assert "System Reference Document 5.2.1" in html
    assert 'href="https://www.dndbeyond.com/srd"' in html
    assert SRD_ATTRIBUTION.split(" available")[0].split("(")[0][:20] in html
    classes = c.get(reverse("character_options:list", args=[club.slug, "classes"])).content.decode()
    assert "Subclasses (2)" in classes
    assert 'aria-current="page">Classes' in classes
    assert "Feats</a>" in classes


@pytest.mark.django_db
@pytest.mark.story("U776")
def test_set_and_clear_spell_list(club, club_admin, login, fighter, wizard):
    c = login(club_admin)
    data = {"name": "Eldritch Knight", "description": "", "spell_list_class": wizard.pk}
    assert c.post(url("create", club, fighter.pk), data).status_code == 302
    sub = Subclass.objects.get(character_class=fighter)
    assert sub.spell_list_class == wizard
    data["spell_list_class"] = ""
    c.post(url("edit", club, fighter.pk, sub.pk), data)
    sub.refresh_from_db()
    assert sub.spell_list_class is None


@pytest.mark.django_db
@pytest.mark.story("U776")
def test_spell_list_refuses_own_class(club, club_admin, login, fighter):
    c = login(club_admin)
    data = {"name": "Champion", "description": "", "spell_list_class": fighter.pk}
    assert c.post(url("create", club, fighter.pk), data).status_code == 200
    assert not Subclass.objects.exists()
