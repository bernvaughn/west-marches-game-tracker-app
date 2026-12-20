"""Species and option spell grant proposals through the MCP endpoint."""

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import get
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.tokens import create_token
from character_options.models import OptionFeature, Species
from spells.models import FeatureSpell, Spell

pytestmark = [pytest.mark.django_db, pytest.mark.story("A114")]


@pytest.fixture
def admin(club):
    user = User.objects.create_user("grant-admin@example.com", password="pw", display_name="A")
    Membership.objects.create(user=user, club=club, is_club_admin=True, is_game_master=True)
    return create_token(user, club, "Grant admin")


@pytest.fixture
def catalog(club):
    genasi = Species.objects.create(club=club, name="Genasi")
    flame = Spell.objects.create(club=club, name="Produce Flame", level=0)
    shocking = Spell.objects.create(club=club, name="Shocking Grasp", level=0)
    return genasi, flame, shocking


def _call(call, admin, tool, **args):
    error, result = call(admin[1], tool, **args)
    assert not error, result
    return result["structuredContent"]


def _fail(call, admin, tool, **args):
    error, result = call(admin[1], tool, **args)
    assert error
    return str(result)


def _approve(data, admin):
    change = ProposedChange.objects.get(pk=data["proposed_change_id"])
    return changes.approve(change, admin[0].user)


def _create(call, admin, genasi, spells):
    return _call(
        call,
        admin,
        "propose_option_feature",
        source_type="species",
        source_id=genasi.pk,
        name="Elemental Lineage",
        level=1,
        choice_kind="option",
        choice_count=1,
        options=[{"name": "Fire"}, {"name": "Air"}],
        spells=spells,
    )


def test_species_feature_grants_spells_to_an_option(call, admin, catalog):
    genasi, flame, shocking = catalog
    data = _create(
        call,
        admin,
        genasi,
        [{"spell_id": flame.pk, "option": "fire"}, {"spell_id": shocking.pk, "option": "Air"}],
    )
    assert [r["option"] for r in data["payload"]["spells"]] == ["Air", "Fire"]
    feature = OptionFeature.objects.get(pk=_approve(data, admin).applied["feature_id"])
    grants = {g.spell.name: g.option.name for g in FeatureSpell.objects.filter(feature=feature)}
    assert grants == {"Produce Flame": "Fire", "Shocking Grasp": "Air"}

    listed = _call(call, admin, "list_option_features", source_type="species", source_id=genasi.pk)
    rows = {r["name"]: r["option"] for r in listed["features"][0]["spells"]}
    assert rows == {"Produce Flame": "Fire", "Shocking Grasp": "Air"}


def test_update_replaces_option_grants_and_undo_restores(call, admin, catalog):
    genasi, flame, shocking = catalog
    created = _approve(
        _create(call, admin, genasi, [{"spell_id": flame.pk, "option": "Fire"}]), admin
    )
    feature_id = created.applied["feature_id"]

    change = _approve(
        _call(
            call,
            admin,
            "propose_option_feature_update",
            feature_id=feature_id,
            spells=[{"spell_id": shocking.pk}, {"spell_id": flame.pk, "option": "Air"}],
        ),
        admin,
    )
    rows = FeatureSpell.objects.filter(feature_id=feature_id)
    assert {(g.spell.name, g.option.name if g.option else None) for g in rows} == {
        ("Shocking Grasp", None),
        ("Produce Flame", "Air"),
    }
    diff = [r for r in get(change.kind).diff(change) if r.label == "Spells"][0]
    assert diff.before == "Produce Flame (Fire) (from 1, always prepared)"
    assert "Produce Flame (Air)" in diff.after

    changes.undo(change, admin[0].user)
    assert [
        (g.spell.name, g.option.name) for g in FeatureSpell.objects.filter(feature_id=feature_id)
    ] == [("Produce Flame", "Fire")]


def test_a_description_update_keeps_option_grants(call, admin, catalog):
    genasi, flame, _ = catalog
    created = _approve(
        _create(call, admin, genasi, [{"spell_id": flame.pk, "option": "Fire"}]), admin
    )
    feature_id = created.applied["feature_id"]
    _approve(
        _call(
            call, admin, "propose_option_feature_update", feature_id=feature_id, description="New."
        ),
        admin,
    )
    assert FeatureSpell.objects.filter(feature_id=feature_id, option__name="Fire").count() == 1


def test_undo_of_an_older_proposal_ignores_missing_option_key(call, admin, catalog):
    genasi, flame, _ = catalog
    created = _approve(_create(call, admin, genasi, [{"spell_id": flame.pk}]), admin)
    stored = ProposedChange.objects.get(pk=created.pk)
    stored.applied = {
        **stored.applied,
        "spells": [{k: v for k, v in r.items() if k != "option"} for r in stored.applied["spells"]],
    }
    stored.save(update_fields=["applied"])
    changes.undo(stored, admin[0].user)
    assert not OptionFeature.objects.filter(pk=created.applied["feature_id"]).exists()


def test_bad_option_name_and_unprepared_species_grant(call, admin, catalog):
    genasi, flame, _ = catalog
    text = _fail(
        call,
        admin,
        "propose_option_feature",
        source_type="species",
        source_id=genasi.pk,
        name="X",
        level=1,
        spells=[{"spell_id": flame.pk, "option": "Water"}],
    )
    assert "No option named" in text
    text = _fail(
        call,
        admin,
        "propose_option_feature",
        source_type="species",
        source_id=genasi.pk,
        name="Y",
        level=1,
        spells=[{"spell_id": flame.pk, "always_prepared": False}],
    )
    assert "always prepared" in text
