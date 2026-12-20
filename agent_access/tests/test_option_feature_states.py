"""Agents set the state name and choice timing of a feature (A116)."""

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.base import ChangeInvalid
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.tokens import create_token
from character_options.models import FeatureOption, OptionFeature, Species

pytestmark = [pytest.mark.django_db, pytest.mark.story("A116")]

WHILE_ON = [{"target": "ac", "amount": "fixed", "value": 1, "condition": "while_on"}]


@pytest.fixture
def admin_pair(club):
    user = User.objects.create_user("states-admin@example.com", display_name="Admin")
    Membership.objects.create(user=user, club=club, is_club_admin=True, is_game_master=True)
    return create_token(user, club, "State agent")


@pytest.fixture
def species(club):
    return Species.objects.create(club=club, name="Shifter")


def _rows(change):
    return {r.label: (r.before, r.after) for r in get_kind(change.kind).diff(change)}


def _approve(admin_pair):
    return changes.approve(ProposedChange.objects.latest("pk"), admin_pair[0].user)


def test_create_with_both_fields(call, admin_pair, species):
    err, result = call(
        admin_pair[1],
        "propose_option_feature",
        source_type="species",
        source_id=species.pk,
        name="Shifting",
        choice_kind="option",
        choice_count=1,
        options=[{"name": "Wings", "effects": WHILE_ON}],
        state_name=" Shifted ",
        choice_timing="use",
    )
    assert not err, result
    rows = _rows(ProposedChange.objects.get())
    assert rows["State name"][1] == "Shifted"
    assert rows["Choice timing"][1] == "At each use"
    _approve(admin_pair)
    feature = OptionFeature.objects.get(name="Shifting")
    assert (feature.state_name, feature.choice_timing) == ("Shifted", "use")


def test_while_on_option_without_state_name_is_refused(call, admin_pair, species):
    err, result = call(
        admin_pair[1],
        "propose_option_feature",
        source_type="species",
        source_id=species.pk,
        name="Shifting",
        choice_kind="option",
        choice_count=1,
        options=[{"name": "Wings", "effects": WHILE_ON}],
    )
    assert err
    assert "needs a feature with a state name" in str(result)


def test_update_sets_and_clears_them(call, admin_pair, species, club):
    feature = OptionFeature.objects.create(
        club=club, species=species, name="Shifting", choice_kind="option", choice_count=1
    )
    FeatureOption.objects.create(feature=feature, name="Wings")
    secret = admin_pair[1]
    err, result = call(
        secret,
        "propose_option_feature_update",
        feature_id=feature.pk,
        state_name="Withdrawn",
        choice_timing="long_rest",
    )
    assert not err, result
    rows = _rows(ProposedChange.objects.get())
    assert rows["State name"][1] == "Withdrawn"
    assert rows["Choice timing"] == ("When the character is built", "After each long rest")
    _approve(admin_pair)
    feature.refresh_from_db()
    assert (feature.state_name, feature.choice_timing) == ("Withdrawn", "long_rest")

    err, result = call(
        secret,
        "propose_option_feature_update",
        feature_id=feature.pk,
        state_name="",
        choice_timing="build",
    )
    assert not err, result
    _approve(admin_pair)
    feature.refresh_from_db()
    assert (feature.state_name, feature.choice_timing) == ("", "build")


def test_update_while_on_uses_sent_or_current_state_name(call, admin_pair, species, club):
    feature = OptionFeature.objects.create(
        club=club,
        species=species,
        name="Shifting",
        choice_kind="option",
        choice_count=1,
        state_name="Shifted",
    )
    options = [{"name": "Wings", "effects": WHILE_ON}]
    err, result = call(
        admin_pair[1], "propose_option_feature_update", feature_id=feature.pk, options=options
    )
    assert not err, result
    ProposedChange.objects.all().delete()
    feature.state_name = ""
    feature.save()
    err, result = call(
        admin_pair[1],
        "propose_option_feature_update",
        feature_id=feature.pk,
        options=options,
        state_name="Shifted",
    )
    assert not err, result
    assert ProposedChange.objects.get().payload["state_name"] == "Shifted"


def test_list_timing_is_refused_without_a_crash(admin_pair, species, club):
    feature = OptionFeature.objects.create(club=club, species=species, name="Shifting")
    kind = get_kind("option_feature_update")
    for key in ("choice_timing", "state_name"):
        with pytest.raises(ChangeInvalid) as caught:
            kind.validate(club, {"feature_id": feature.pk, key: ["use"]})
        assert "must be text" in str(caught.value.errors[key])
