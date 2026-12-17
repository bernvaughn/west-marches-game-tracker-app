"""The shop, option and owner catch-up commands record their runs for each club they covered."""

from io import StringIO
from unittest import mock

import pytest
from django.core.management import call_command

from accounts.models import Club, User
from core.catch_up import ENTRIES
from core.models import ClubCatchUp
from sandbox.models import DemoSandbox
from shops.models import Shop

pytestmark = [pytest.mark.django_db, pytest.mark.story("U504")]


def _keys(club):
    return set(ClubCatchUp.objects.filter(club=club).values_list("key", flat=True))


def _expected(command):
    keys = {e.key for e in ENTRIES if e.command == command}
    assert keys
    return keys


def _run(*args):
    call_command(*args, stdout=StringIO())


def test_seed_general_store_records(club, other_club):
    _run("seed_general_store", "--club", club.slug)
    assert _keys(club) == _expected("seed_general_store")
    assert _keys(other_club) == set()
    _run("seed_general_store", "--club", club.slug)
    assert _keys(club) == _expected("seed_general_store")


def test_seed_general_store_shops_off_records_nothing(club):
    with mock.patch("shops.management.commands.seed_general_store.feature_enabled") as fe:
        fe.return_value = False
        _run("seed_general_store", "--club", club.slug)
    assert _keys(club) == set()


def test_seed_general_store_failed_run_records_nothing(club):
    with mock.patch(
        "shops.management.commands.seed_general_store.record_catch_up", side_effect=RuntimeError
    ):
        with pytest.raises(RuntimeError):
            _run("seed_general_store", "--club", club.slug)
    assert not Shop.objects.filter(club=club).exists()
    assert _keys(club) == set()


def test_seed_shop_departments(club, other_club):
    _run("seed_general_store", "--club", club.slug)
    ClubCatchUp.objects.all().delete()
    _run("seed_shop_departments", "--club", club.slug)
    assert _keys(club) == set()
    _run("seed_shop_departments", "--club", club.slug, "--apply")
    assert _keys(club) == _expected("seed_shop_departments")
    assert _keys(other_club) == set()


def test_seed_shop_departments_all_skips_club_without_store(club, other_club):
    _run("seed_general_store", "--club", club.slug)
    ClubCatchUp.objects.all().delete()
    _run("seed_shop_departments", "--all", "--apply")
    assert _keys(club) == _expected("seed_shop_departments")
    assert _keys(other_club) == set()


def test_seed_shop_departments_failed_run_records_nothing(club):
    _run("seed_general_store", "--club", club.slug)
    ClubCatchUp.objects.all().delete()
    with mock.patch(
        "shops.management.commands.seed_shop_departments.record_catch_up", side_effect=RuntimeError
    ):
        with pytest.raises(RuntimeError):
            _run("seed_shop_departments", "--club", club.slug, "--apply")
    assert _keys(club) == set()
    assert not Shop.objects.get(club=club).departments.exists()


def test_seed_srd_features_dry_run_then_all(club, other_club):
    _run("seed_srd_features", "--all")
    assert _keys(club) == set()
    assert _keys(other_club) == set()
    _run("seed_srd_features", "--all", "--apply")
    assert _keys(club) == _expected("seed_srd_features")
    assert _keys(other_club) == _expected("seed_srd_features")


def test_seed_srd_features_one_club(club, other_club):
    _run("seed_srd_features", "--club", club.slug, "--apply")
    assert _keys(club) == _expected("seed_srd_features")
    assert _keys(other_club) == set()


def test_assign_club_owners(club, other_club):
    owner = User.objects.create_user("site@example.com", password="pw", display_name="Site")
    holder = User.objects.create_user("h@example.com", password="pw", display_name="H")
    owned = Club.objects.create(name="Owned", slug="owned", owner=holder)
    sandbox = Club.objects.create(name="Sandbox", slug="sandbox")
    visitor = User.objects.create_user("v@example.com", password="pw", display_name="V")
    DemoSandbox.objects.create(slot=1, club=sandbox, visitor=visitor)

    _run("assign_club_owners", "--owner", owner.email)
    assert ClubCatchUp.objects.count() == 0
    _run("assign_club_owners", "--owner", owner.email, "--apply")
    assert _keys(club) == _expected("assign_club_owners")
    assert _keys(other_club) == _expected("assign_club_owners")
    assert _keys(owned) == set()
    assert _keys(sandbox) == set()


def test_seed_subclass_choices_dry_run_records_nothing(club):
    _run("seed_subclass_choices", "--club", club.slug)
    assert _keys(club) == set()


def test_seed_subclass_choices_one_club(club, other_club):
    _run("seed_subclass_choices", "--club", club.slug, "--apply")
    assert _keys(club) == _expected("seed_subclass_choices")
    assert _keys(other_club) == set()
    _run("seed_subclass_choices", "--club", club.slug, "--apply")
    assert _keys(club) == _expected("seed_subclass_choices")


def test_seed_subclass_choices_all(club, other_club):
    _run("seed_subclass_choices", "--all", "--apply")
    assert _keys(club) == _expected("seed_subclass_choices")
    assert _keys(other_club) == _expected("seed_subclass_choices")
