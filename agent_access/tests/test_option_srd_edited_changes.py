"""Approved agent updates set srd_edited on SRD species, classes, backgrounds (U878)."""

import pytest

from accounts.models import Membership, User
from agent_access.services import changes
from agent_access.tokens import create_token
from character_options.models import Background, CharacterClass, Species
from character_options.services import seed_default_options

pytestmark = [pytest.mark.django_db, pytest.mark.story("U878")]


@pytest.fixture
def admin_user(club):
    user = User.objects.create_user("agent-admin@example.com", password="pw", display_name="AA")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return user


@pytest.fixture
def connection(admin_user, club):
    return create_token(admin_user, club, "Admin agent")[0]


def approve(connection, admin_user, raw):
    change, _ = changes.propose(connection, "character_option_update", raw)
    changes.approve(change, admin_user)
    return change


def _raw(slug, row, **extra):
    return {"option_type": slug, "option_id": row.pk, **extra}


def test_rename_sets_flag_and_undo_keeps_it(club, connection, admin_user):
    row = Species.objects.create(club=club, name="Elf", is_srd=True, speed=30)
    change = approve(connection, admin_user, _raw("species", row, name="Elvish"))
    row.refresh_from_db()
    assert row.srd_edited
    changes.undo(change, admin_user)
    row.refresh_from_db()
    assert row.name == "Elf" and row.srd_edited


def test_speed_and_hit_die_set_flag(club, connection, admin_user):
    sp = Species.objects.create(club=club, name="Elf", is_srd=True, speed=30)
    cls = CharacterClass.objects.create(club=club, name="Fighter", is_srd=True, hit_die=10)
    approve(connection, admin_user, _raw("species", sp, speed=35))
    approve(connection, admin_user, _raw("classes", cls, hit_die=12))
    sp.refresh_from_db()
    cls.refresh_from_db()
    assert sp.srd_edited and cls.srd_edited


def test_background_edition_sets_flag(club, connection, admin_user):
    bg = Background.objects.create(club=club, name="Sage", is_srd=True)
    approve(connection, admin_user, _raw("backgrounds", bg, edition="2024"))
    bg.refresh_from_db()
    assert bg.srd_edited


def test_sort_order_and_same_value_keep_flag_off(club, connection, admin_user):
    sp = Species.objects.create(club=club, name="Elf", is_srd=True, speed=30)
    approve(connection, admin_user, _raw("species", sp, sort_order=7))
    sp.refresh_from_db()
    assert sp.sort_order == 7 and not sp.srd_edited


def test_list_returns_srd_edited(call, club, connection, admin_user):
    seed_default_options(club)
    row = Species.objects.for_club(club).get(name="Elf", is_srd=True)
    approve(connection, admin_user, _raw("species", row, speed=35))
    secret = create_token(admin_user, club, "Reader")[1]
    _, res = call(secret, "list_character_options", limit=100)
    marks = {o["name"]: o["srd_edited"] for o in res["structuredContent"]["options"]}
    assert marks["Elf"] is True
    assert marks["Dwarf"] is False
