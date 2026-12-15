"""Tests for the feat admin pages."""

import pytest
from django.urls import reverse

from character_build.models import CharacterChoice
from character_options.models import CharacterClass, Feat, OptionFeature

HX = {"HTTP_HX_REQUEST": "true"}


def url(name, club, *args):
    return reverse(f"character_options:feat_{name}", args=[club.slug, *args])


def make(club, name, **extra):
    return Feat.objects.create(club=club, name=name, **extra)


@pytest.mark.django_db
@pytest.mark.story("U332")
def test_create_and_edit(club, club_admin, login):
    c = login(club_admin)
    data = {
        "name": " Alert ",
        "category": "origin",
        "prerequisite": "Level 4",
        "repeatable": "on",
        "description": "Initiative",
    }
    assert c.post(url("create", club), data).status_code == 302
    feat = Feat.objects.get()
    assert (feat.name, feat.category, feat.repeatable, feat.sort_order) == (
        "Alert",
        "origin",
        True,
        10,
    )
    data.update(name="Lucky", category="general")
    del data["repeatable"]
    c.post(url("edit", club, feat.pk), data, **HX)
    feat.refresh_from_db()
    assert (feat.name, feat.category, feat.repeatable) == ("Lucky", "general", False)
    assert c.post(url("create", club), {"name": "", "category": "bogus"}, **HX).status_code == 400


@pytest.mark.django_db
@pytest.mark.story("U332")
def test_names_unique_per_club(club, other_club, club_admin, login):
    make(club, "Alert")
    c = login(club_admin)
    r = c.post(url("create", club), {"name": "ALERT", "category": "general"})
    assert r.status_code == 200
    assert Feat.objects.filter(club=club).count() == 1
    make(other_club, "Alert")


@pytest.mark.django_db
@pytest.mark.story("U332")
def test_archive_restore_move(club, club_admin, login):
    a = make(club, "A", sort_order=10)
    b = make(club, "B", sort_order=20)
    c = login(club_admin)
    c.post(url("archive", club, a.pk))
    a.refresh_from_db()
    assert not a.is_active
    c.post(url("restore", club, a.pk))
    a.refresh_from_db()
    assert a.is_active
    c.post(url("move", club, b.pk), {"direction": "up"})
    a.refresh_from_db()
    b.refresh_from_db()
    assert b.sort_order < a.sort_order


@pytest.mark.django_db
@pytest.mark.story("U332")
def test_delete_blocked_by_pick(club, club_admin, login, character):
    free = make(club, "Free")
    used = make(club, "Used")
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    feature = OptionFeature.objects.create(
        club=club, name="Feat", character_class=fighter, choice_kind="feat"
    )
    CharacterChoice.objects.create(character=character, feature=feature, feat=used)
    c = login(club_admin)
    assert c.post(url("delete", club, free.pk)).status_code == 302
    assert not Feat.objects.filter(pk=free.pk).exists()
    assert "recorded pick" in c.get(url("delete", club, used.pk), **HX).content.decode()
    assert c.post(url("delete", club, used.pk), **HX).status_code == 400
    assert Feat.objects.filter(pk=used.pk).exists()


@pytest.mark.django_db
@pytest.mark.story("U332")
def test_category_filter_and_scoping(club, other_club, club_admin, login):
    make(club, "Alert", category="origin")
    make(club, "Archer", category="fighting_style")
    make(other_club, "Foreign")
    c = login(club_admin)
    html = c.get(url("list", club), {"category": "origin"}).content.decode()
    assert "Alert" in html
    assert "Archer" not in html
    html = c.get(url("list", club), {"category": "nope"}).content.decode()
    assert "Alert" in html
    assert "Archer" in html
    assert "Foreign" not in html


@pytest.mark.django_db
@pytest.mark.story("U332")
def test_only_admins_and_foreign_feat_404(club, other_club, club_admin, game_master, player, login):
    feat = make(club, "Alert")
    foreign = make(other_club, "Foreign")
    for user in (game_master, player):
        c = login(user)
        assert c.get(url("list", club)).status_code == 404
        for name in ("create", "edit", "archive", "restore", "delete", "move"):
            args = [] if name == "create" else [feat.pk]
            assert c.post(url(name, club, *args)).status_code == 404, name
    c = login(club_admin)
    for name in ("edit", "delete"):
        assert c.get(url(name, club, foreign.pk)).status_code == 404


@pytest.mark.django_db
@pytest.mark.story("U335")
def test_srd_credit_and_get_writes_nothing(club, club_admin, login):
    feat = make(club, "Alert")
    c = login(club_admin)
    assert "System Reference Document" not in c.get(url("list", club)).content.decode()
    make(club, "Grappler", is_srd=True)
    assert "System Reference Document 5.2.1" in c.get(url("list", club)).content.decode()
    c.get(url("create", club))
    c.get(url("edit", club, feat.pk))
    c.get(url("delete", club, feat.pk))
    assert Feat.objects.count() == 2
