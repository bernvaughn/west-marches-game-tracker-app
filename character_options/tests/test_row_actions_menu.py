"""The Actions menu on option list rows (the phone layout)."""

import re

import pytest
from django.urls import reverse

from character_options.models import CharacterClass, Feat, OptionFeature, Species, Subclass

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1766")]


def menus(html):
    """Return the item texts of each phone menu, in order."""
    out = []
    for m in re.findall(r'<div class="dropdown wm-option-row-menu.*?</ul>', html, re.S):
        out.append(
            [re.sub(r"<[^>]+>", "", i).strip() for i in re.findall(r"<li>.*?</li>", m, re.S)]
        )
    return out


def get(login, club_admin, name, *args):
    return login(club_admin).get(reverse(f"character_options:{name}", args=args))


def test_feature_list_menu(club, club_admin, login):
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    a = OptionFeature.objects.create(club=club, name="Rage", character_class=fighter)
    OptionFeature.objects.create(club=club, name="Surge", character_class=fighter)
    html = get(login, club_admin, "feature_list", club.slug, "classes", fighter.pk).content.decode()
    rows = menus(html)
    assert len(rows) == 2
    assert rows[0] == ["Edit", "Preview", "Move up", "Move down", "Archive", "", "Delete"]
    edit = reverse("character_options:feature_edit", args=[club.slug, "classes", fighter.pk, a.pk])
    assert f'<a href="{edit}">Rage</a>' in html
    assert html.count('class="dropdown-item" disabled') == 2


def test_species_and_classes_lists(club, club_admin, login):
    sp = Species.objects.create(club=club, name="Elf", is_active=False)
    CharacterClass.objects.create(club=club, name="Fighter")
    html = get(login, club_admin, "list", club.slug, "species").content.decode()
    assert menus(html)[0][4] == "Restore"
    edit = reverse("character_options:edit", args=[club.slug, "species", sp.pk])
    assert f'href="{edit}" hx-get="{edit}"' in html
    html = get(login, club_admin, "list", club.slug, "classes").content.decode()
    assert len(menus(html)) == 1


def test_feat_menu_has_no_preview(club, club_admin, login):
    Feat.objects.create(club=club, name="Alert")
    rows = menus(get(login, club_admin, "feat_list", club.slug).content.decode())
    assert rows == [["Edit", "Move up", "Move down", "Archive", "", "Delete"]]


def test_subclass_menu_has_preview(club, club_admin, login):
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    Subclass.objects.create(club=club, character_class=fighter, name="Champion")
    html = get(login, club_admin, "subclass_list", club.slug, fighter.pk).content.decode()
    assert menus(html)[0][:2] == ["Edit", "Preview"]


def test_menu_actions_work(club, club_admin, login):
    c = login(club_admin)
    a = Feat.objects.create(club=club, name="Alert", sort_order=10)
    b = Feat.objects.create(club=club, name="Lucky", sort_order=20)
    move = reverse("character_options:feat_move", args=[club.slug, b.pk])
    assert c.post(move, {"direction": "up"}).status_code == 302
    a.refresh_from_db()
    b.refresh_from_db()
    assert b.sort_order < a.sort_order
    c.post(reverse("character_options:feat_archive", args=[club.slug, a.pk]))
    a.refresh_from_db()
    assert not a.is_active
    c.post(reverse("character_options:feat_restore", args=[club.slug, a.pk]))
    a.refresh_from_db()
    assert a.is_active
    delete = reverse("character_options:feat_delete", args=[club.slug, a.pk])
    assert c.get(delete, HTTP_HX_REQUEST="true").status_code == 200
