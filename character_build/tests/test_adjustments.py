"""Tests for adjustment lines: permission, set, change, clear and the history."""

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import Membership
from character_build import adjustments
from character_build.models import NumberAdjustment, NumberAdjustmentChange

ADJUST = "U628"


@pytest.fixture
def by(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.mark.django_db
@pytest.mark.story(ADJUST)
def test_who_can_adjust(character, player, other_player, game_master, club_admin):
    assert adjustments.can_adjust(player, character)
    assert adjustments.can_adjust(game_master, character)
    assert adjustments.can_adjust(club_admin, character)
    assert not adjustments.can_adjust(other_player, character)
    assert not adjustments.can_adjust(AnonymousUser(), character)


@pytest.mark.django_db
@pytest.mark.story(ADJUST)
def test_owner_of_an_archived_character_cannot_adjust(character, player):
    character.archived_at = timezone.now()
    character.save()
    assert not adjustments.can_adjust(player, character)


@pytest.mark.django_db
@pytest.mark.story(ADJUST)
def test_set_then_change_then_same(character, by):
    adjustments.set_adjustment(character, "ac", "", 1, " Ring ", by)
    adjustments.set_adjustment(character, "ac", "", 2, "Ring", by)
    adjustments.set_adjustment(character, "ac", "", 2, "Ring", by)
    actions = [c.action for c in NumberAdjustmentChange.objects.order_by("id")]
    assert actions == ["set", "changed"]
    row = NumberAdjustment.objects.get()
    assert (row.amount, row.note) == (2, "Ring")


@pytest.mark.django_db
@pytest.mark.story(ADJUST)
@pytest.mark.parametrize(
    ("target", "key", "amount", "note"),
    [
        ("nope", "", 1, "x"),
        ("ability", "luck", 1, "x"),
        ("ac", "", 0, "x"),
        ("ac", "", 100, "x"),
        ("ac", "", 1, " "),
        ("ac", "", 1, "x" * 201),
    ],
)
def test_bad_values_raise(character, by, target, key, amount, note):
    with pytest.raises(ValidationError):
        adjustments.set_adjustment(character, target, key, amount, note, by)
    assert not NumberAdjustment.objects.exists()
    assert not NumberAdjustmentChange.objects.exists()


@pytest.mark.django_db
@pytest.mark.story(ADJUST)
def test_clear_writes_a_history_row(character, by):
    adjustments.set_adjustment(character, "ac", "", 1, "Ring", by)
    adjustments.clear_adjustment(character, "ac", "", by)
    last = NumberAdjustmentChange.objects.order_by("-id").first()
    assert (last.action, last.old_amount, last.note) == ("cleared", 1, "Ring")
    assert not NumberAdjustment.objects.exists()
    with pytest.raises(ValidationError):
        adjustments.clear_adjustment(character, "ac", "", by)


@pytest.mark.django_db
@pytest.mark.story(ADJUST)
def test_history_is_append_only(character, by):
    adjustments.set_adjustment(character, "ac", "", 1, "Ring", by)
    change = NumberAdjustmentChange.objects.get()
    change.note = "other"
    with pytest.raises(Exception):  # noqa: B017
        change.save()
    with pytest.raises(Exception):  # noqa: B017
        change.delete()
