"""Tests for the hit die on the class admin form and list (U739)."""

import pytest
from django.urls import reverse

from character_options.models import Background, CharacterClass, Species

pytestmark = [pytest.mark.django_db, pytest.mark.story("U739")]

HX = {"HTTP_HX_REQUEST": "true"}


def url(name, club, kind, *args):
    return reverse(f"character_options:{name}", args=[club.slug, kind, *args])


def test_create_class_with_die(club, club_admin, login):
    c = login(club_admin)
    r = c.post(url("create", club, "classes"), {"name": "Fighter", "hit_die": "10"})
    assert r.status_code == 302
    assert CharacterClass.objects.get(club=club, name="Fighter").hit_die == 10


@pytest.mark.parametrize("extra", [{}, HX])
def test_edit_changes_and_clears_die(club, club_admin, login, extra):
    c = login(club_admin)
    cls = CharacterClass.objects.create(club=club, name="Fighter", hit_die=10)
    edit = url("edit", club, "classes", cls.pk)
    assert c.post(edit, {"name": "Fighter", "hit_die": "8"}, **extra).status_code in (204, 302)
    cls.refresh_from_db()
    assert cls.hit_die == 8
    c.post(edit, {"name": "Fighter", "hit_die": ""}, **extra)
    cls.refresh_from_db()
    assert cls.hit_die is None


def test_class_form_shows_die_field(club, club_admin, login):
    c = login(club_admin)
    assert 'name="hit_die"' in c.get(url("create", club, "classes")).content.decode()
    assert 'name="hit_die"' in c.get(url("create", club, "classes"), **HX).content.decode()


@pytest.mark.parametrize("kind,model", [("species", Species), ("backgrounds", Background)])
def test_other_kinds_have_no_die(club, club_admin, login, kind, model):
    c = login(club_admin)
    assert "hit_die" not in c.get(url("create", club, kind)).content.decode()
    obj = model.objects.create(club=club, name="Thing")
    assert "hit_die" not in c.get(url("edit", club, kind, obj.pk)).content.decode()
    c.post(url("edit", club, kind, obj.pk), {"name": "Thing", "hit_die": "8"})
    assert not hasattr(obj, "hit_die")


def test_list_shows_die_or_dash(club, club_admin, login):
    c = login(club_admin)
    CharacterClass.objects.create(club=club, name="Fighter", hit_die=10)
    CharacterClass.objects.create(club=club, name="Wizard")
    body = c.get(url("list", club, "classes")).content.decode()
    assert "Hit die</th>" in body
    assert "d10" in body
    assert "Not set" in body
    Species.objects.create(club=club, name="Elf")
    assert "Hit die" not in c.get(url("list", club, "species")).content.decode()


@pytest.mark.parametrize("who", ["game_master", "player"])
def test_non_admin_cannot_change_die(club, request, login, who):
    c = login(request.getfixturevalue(who))
    cls = CharacterClass.objects.create(club=club, name="Fighter", hit_die=10)
    edit = url("edit", club, "classes", cls.pk)
    assert c.get(edit).status_code == 404
    assert c.post(edit, {"name": "Fighter", "hit_die": "6"}).status_code == 404
    cls.refresh_from_db()
    assert cls.hit_die == 10
