import sys
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from accounts.models import Club
from items.models import Enchantment

pytestmark = pytest.mark.django_db


def _capture(cmd, *args, **kwargs):
    out = StringIO()
    old = sys.stdout
    sys.stdout = out
    try:
        call_command(cmd, *args, stdout=out, **kwargs)
    finally:
        sys.stdout = old
    return out.getvalue()


def test_seed_enchantments_command_dry_run():
    club = Club.objects.create(slug="testclub", name="Test Club")
    output = _capture("seed_enchantments", "--club", club.slug)
    assert "DRY RUN" in output
    assert "Dry run complete - rolled back" in output
    assert Enchantment.objects.filter(club=club).count() == 0


def test_seed_enchantments_command_apply():
    club = Club.objects.create(slug="testclub", name="Test Club")
    output = _capture("seed_enchantments", "--club", club.slug, "--apply")
    assert "Done." in output
    assert Enchantment.objects.filter(club=club).count() > 0


def test_seed_enchantments_command_exactly_one_flag():
    club = Club.objects.create(slug="testclub", name="Test Club")

    # Neither flag -> error
    with pytest.raises(CommandError):
        call_command("seed_enchantments", stdout=StringIO())

    # Both flags -> error
    with pytest.raises(CommandError):
        call_command("seed_enchantments", "--club", club.slug, "--all", stdout=StringIO())

    # Only --club works
    _capture("seed_enchantments", "--club", club.slug, "--apply")


def test_seed_enchantments_command_unknown_club():
    with pytest.raises(CommandError):
        _capture("seed_enchantments", "--club", "no-such-club", "--apply")


def test_seed_enchantments_command_all_clubs():
    club1 = Club.objects.create(slug="club-one", name="Club One")
    club2 = Club.objects.create(slug="club-two", name="Club Two")
    _capture("seed_enchantments", "--all", "--apply")
    assert Enchantment.objects.filter(club=club1).count() > 0
    assert Enchantment.objects.filter(club=club2).count() > 0


def test_seed_enchantments_command_admin_untouched():
    club = Club.objects.create(slug="testclub", name="Test Club")
    Enchantment.objects.create(
        club=club,
        name_pattern="{BASE} +1",
        flat_cp=1,
        rarity="common",
    )
    _capture("seed_enchantments", "--club", club.slug, "--apply")
    admin = Enchantment.objects.get(club=club, name_pattern__iexact="{base} +1")
    assert admin.flat_cp == 1
