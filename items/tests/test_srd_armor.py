"""SRD armor numbers on seeded items and the catch-up command."""

from io import StringIO
from unittest import mock

import pytest
from django.core.management import call_command

from accounts.club_seeding import seed_new_club
from core.models import ClubCatchUp
from items.armor import armor_errors
from items.models import Item
from items.srd_armor import SRD_ARMOR, seed_srd_armor

pytestmark = [pytest.mark.django_db, pytest.mark.story("U732")]


def _fields(club, name):
    item = Item.objects.get(club=club, name=name)
    return item.armor_base_ac, item.armor_dex, item.ac_bonus


@pytest.mark.parametrize("name", sorted(SRD_ARMOR))
def test_every_row_is_valid(name):
    assert armor_errors(*SRD_ARMOR[name]) == {}


def test_fresh_club_has_the_srd_numbers(club):
    seed_new_club(club)
    assert _fields(club, "Chain Mail") == (16, "none", None)
    assert _fields(club, "Scale Mail") == (14, "max2", None)
    assert _fields(club, "Leather Armor") == (11, "full", None)
    assert _fields(club, "Shield") == (None, "", 2)


def test_fresh_club_item_names_do_not_change(club, django_user_model):
    from accounts.models import Club

    seed_new_club(club)
    with mock.patch("accounts.club_seeding.seed_srd_armor") as patched:
        other = Club.objects.create(name="Other Club", slug="other-club")
        seed_new_club(other)
    assert patched.called
    names = sorted(Item.objects.filter(club=club).values_list("name", flat=True))
    assert names == sorted(Item.objects.filter(club=other).values_list("name", flat=True))


def _blank(club, name):
    Item.objects.filter(club=club, name=name).update(
        armor_base_ac=None, armor_dex="", ac_bonus=None
    )


def _run(*args):
    out = StringIO()
    call_command("seed_item_armor", *args, stdout=out)
    return out.getvalue()


def test_dry_run_writes_nothing(club):
    seed_new_club(club)
    _blank(club, "Chain Mail")
    text = _run("--club", club.slug)
    assert '"Chain Mail": filled' in text
    assert _fields(club, "Chain Mail") == (None, "", None)
    assert not ClubCatchUp.objects.filter(club=club, key="srd_item_armor").exists()


def test_apply_fills_blank_and_records(club):
    seed_new_club(club)
    _blank(club, "Chain Mail")
    _run("--club", club.slug, "--apply")
    assert _fields(club, "Chain Mail") == (16, "none", None)
    assert ClubCatchUp.objects.filter(club=club, key="srd_item_armor").exists()


def test_edited_row_is_kept(club):
    seed_new_club(club)
    Item.objects.filter(club=club, name="Chain Mail").update(
        armor_base_ac=17, armor_dex="none", ac_bonus=None
    )
    text = _run("--club", club.slug, "--apply")
    assert '"Chain Mail": kept' in text
    assert _fields(club, "Chain Mail") == (17, "none", None)


def test_partly_set_row_is_kept(club):
    seed_new_club(club)
    Item.objects.filter(club=club, name="Shield").update(ac_bonus=3)
    seed_srd_armor(club)
    assert _fields(club, "Shield") == (None, "", 3)
