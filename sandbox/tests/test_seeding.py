import io
import re

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from accounts.models import Club, Membership, User
from downtime.models import DowntimeAction
from player_characters.models import Character
from quests.models import Quest
from sandbox.models import DemoSandbox
from sandbox.seeding import KEEP_QUESTS, prepare_spare

pytestmark = [pytest.mark.django_db, pytest.mark.story("U343")]


@override_settings(DEMO_MODE=True, DEMO_MAX_SANDBOXES=3)
def test_spares_are_distinct_and_safe():
    a, b = prepare_spare(), prepare_spare()
    assert (a.slot, b.slot) == (1, 2)
    assert a.club.slug != b.club.slug
    assert re.fullmatch(r"s1-[0-9a-f]{16}", a.club.slug)
    assert not Club.objects.filter(slug="demo").exists()
    users_a = set(Membership.objects.filter(club=a.club).values_list("user_id", flat=True))
    users_b = set(Membership.objects.filter(club=b.club).values_list("user_id", flat=True))
    assert users_a.isdisjoint(users_b)
    assert not User.objects.filter(is_superuser=True).exists()
    for user in User.objects.all():
        assert not user.has_usable_password()
        assert not user.is_staff
        assert user.email.endswith("@sandbox.invalid")


@override_settings(DEMO_MODE=True)
def test_club_shape():
    box = prepare_spare()
    club = box.club
    assert set(club.disabled_features) == {"map", "sessions", "stats", "newsletter", "graveyard"}
    assert set(Quest.objects.filter(club=club).values_list("name", flat=True)) == set(KEEP_QUESTS)
    assert DowntimeAction.objects.filter(club=club).count() == 2
    membership = Membership.objects.get(user=box.visitor, club=club)
    assert not membership.is_club_admin
    assert not membership.is_game_master
    assert not Character.objects.filter(owner=membership).exists()
    assert box.claimed_at is None


@override_settings(DEMO_MODE=True, DEMO_MAX_SANDBOXES=1)
def test_full_and_off():
    DemoSandbox.objects.create(
        slot=1,
        club=Club.objects.create(slug="x", name="X"),
        visitor=User.objects.create_user("v@sandbox.invalid"),
    )
    assert prepare_spare() is None
    with override_settings(DEMO_MODE=False), pytest.raises(RuntimeError):
        prepare_spare()


@override_settings(DEMO_MODE=True, DEMO_SPARE_SANDBOXES=2, DEMO_MAX_SANDBOXES=3)
def test_demo_prepare_fills_pool_once():
    call_command("demo_prepare", stdout=io.StringIO())
    assert DemoSandbox.objects.count() == 2
    call_command("demo_prepare", stdout=io.StringIO())
    assert DemoSandbox.objects.count() == 2


@override_settings(DEMO_MODE=True, DEMO_SPARE_SANDBOXES=3, DEMO_MAX_SANDBOXES=2)
def test_demo_prepare_stops_at_cap():
    out = io.StringIO()
    call_command("demo_prepare", stdout=out)
    assert DemoSandbox.objects.count() == 2
    assert "No free slot." in out.getvalue()
    with override_settings(DEMO_MODE=False), pytest.raises(CommandError):
        call_command("demo_prepare")


def test_seed_demo_flags():
    call_command("seed_demo", unusable_passwords=True, no_site_admin=True, stdout=io.StringIO())
    assert not User.objects.filter(is_superuser=True).exists()
    assert User.objects.exists()
    assert not any(u.has_usable_password() for u in User.objects.all())
