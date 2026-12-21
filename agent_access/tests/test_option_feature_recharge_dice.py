"""Agents read and propose the long-rest dice recharge of a feature (A118)."""

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import get as get_kind
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.tokens import create_token
from character_options.models import OptionFeature, Species

pytestmark = [pytest.mark.django_db, pytest.mark.story("A118")]

USES = {"uses_kind": "fixed", "uses_count": 1}


@pytest.fixture
def admin_pair(club):
    user = User.objects.create_user("dice-admin@example.com", display_name="Admin")
    Membership.objects.create(user=user, club=club, is_club_admin=True, is_game_master=True)
    return create_token(user, club, "Dice agent")


@pytest.fixture
def species(club):
    return Species.objects.create(club=club, name="Khoravar")


def _rows(change):
    return {r.label: (r.before, r.after) for r in get_kind(change.kind).diff(change)}


def _approve(admin_pair):
    return changes.approve(ProposedChange.objects.latest("pk"), admin_pair[0].user)


def _create(call, admin_pair, species, **extra):
    return call(
        admin_pair[1],
        "propose_option_feature",
        source_type="species",
        source_id=species.pk,
        name="Lethargy Resilience",
        **USES,
        **extra,
    )


def test_create_long_dice_applies(call, admin_pair, species):
    err, result = _create(call, admin_pair, species, recharge="long_dice", recharge_dice=" 1D4 ")
    assert not err, result
    assert _rows(ProposedChange.objects.get())["Uses"][1] == "1 use, after 1d4 long rests"
    _approve(admin_pair)
    feature = OptionFeature.objects.get(name="Lethargy Resilience")
    assert (feature.recharge, feature.recharge_dice) == ("long_dice", "1d4")


def test_create_long_dice_without_dice_is_refused(call, admin_pair, species):
    err, result = _create(call, admin_pair, species, recharge="long_dice")
    assert err
    assert "Type the dice" in str(result)


def test_create_dice_with_long_is_refused(call, admin_pair, species):
    err, result = _create(call, admin_pair, species, recharge="long", recharge_dice="1d4")
    assert err
    assert "only for recharge after a number of long rests" in str(result)


def test_update_without_dice_keeps_them(call, admin_pair, species, club):
    feature = OptionFeature.objects.create(
        club=club,
        species=species,
        name="Lethargy Resilience",
        recharge="long_dice",
        recharge_dice="1d4",
        **USES,
    )
    err, result = call(
        admin_pair[1], "propose_option_feature_update", feature_id=feature.pk, description="New."
    )
    assert not err, result
    _approve(admin_pair)
    feature.refresh_from_db()
    assert (feature.recharge, feature.recharge_dice, feature.description) == (
        "long_dice",
        "1d4",
        "New.",
    )


def test_update_dice_shows_in_diff(call, admin_pair, species, club):
    feature = OptionFeature.objects.create(
        club=club,
        species=species,
        name="Lethargy Resilience",
        recharge="long_dice",
        recharge_dice="1d4",
        **USES,
    )
    err, result = call(
        admin_pair[1], "propose_option_feature_update", feature_id=feature.pk, recharge_dice="1d6"
    )
    assert not err, result
    assert _rows(ProposedChange.objects.get())["Uses"] == (
        "1 use, after 1d4 long rests",
        "1 use, after 1d6 long rests",
    )


def test_build_read_returns_recharge_dice(call, admin_pair, species, club):
    OptionFeature.objects.create(
        club=club,
        species=species,
        name="Lethargy Resilience",
        recharge="long_dice",
        recharge_dice="1d4",
        **USES,
    )
    err, result = call(
        admin_pair[1], "list_option_features", source_type="species", source_id=species.pk
    )
    assert not err, result
    assert '"recharge_dice": "1d4"' in str(result).replace("'", '"')
