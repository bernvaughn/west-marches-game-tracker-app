"""U2440: agents read and propose species usual ranges and background idea prompts."""

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.bundle import flat_to_children, propose_bundle
from agent_access.change_kinds.character_option import CHANGED_MESSAGE
from agent_access.mcp.server import server  # noqa: F401
from agent_access.services import changes
from agent_access.services.validate import validate_proposal
from agent_access.tokens import create_token
from character_options.models import Background, CharacterClass, Species

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2440")]

RANGES = {
    "usual_height_min_in": 60,
    "usual_height_max_in": 72,
    "usual_weight_min_lb": 110,
    "usual_weight_max_lb": 200,
}


@pytest.fixture
def admin_connection(club):
    user = User.objects.create_user("u2440-admin@example.com", password="pw", display_name="A")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return create_token(user, club, "Admin agent")[0], user


def _propose(pair, kind_key, raw):
    change, _ = changes.propose(pair[0], kind_key, raw)
    return change


def _approve(change, user):
    changes.approve(change, user)
    change.refresh_from_db()
    return change


def _errors(club, kind_key, raw):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind(kind_key).validate(club, raw)
    return exc.value.errors


def _data(mcp, secret, tool, **args):
    status, result = mcp(secret, tool, **args)
    assert status == 200 and not result.get("isError"), result
    return result["structuredContent"]


def _stored(species):
    species.refresh_from_db()
    return {key: getattr(species, key) for key in RANGES}


def test_create_species_with_ranges_and_undo(club, admin_connection):
    raw = {"option_type": "species", "name": "Dunefolk", **RANGES}
    change = _propose(admin_connection, "character_option_create", raw)
    rows = {r.label: r.after for r in get_kind("character_option_create").diff(change)}
    assert rows["Usual height"] == "5 ft to 6 ft"
    assert rows["Usual weight"] == "110 lb to 200 lb"
    change = _approve(change, admin_connection[1])
    species = Species.objects.get(club=club, name="Dunefolk")
    assert _stored(species) == RANGES
    changes.undo(change, admin_connection[1])
    assert not Species.objects.filter(club=club, name="Dunefolk").exists()


def test_create_background_with_prompts_and_undo(club, admin_connection):
    raw = {
        "option_type": "backgrounds",
        "name": "Lamplighter",
        "ideals_prompts": ["What do you believe in?", "  ", "Who do you protect?"],
    }
    change = _propose(admin_connection, "character_option_create", raw)
    rows = [(r.label, r.after) for r in get_kind("character_option_create").diff(change)]
    assert ("Ideal prompt 1", "What do you believe in?") in rows
    assert ("Ideal prompt 2", "Who do you protect?") in rows
    change = _approve(change, admin_connection[1])
    background = Background.objects.get(club=club, name="Lamplighter")
    assert background.prompt_lines("ideals") == ["What do you believe in?", "Who do you protect?"]
    changes.undo(change, admin_connection[1])
    assert not Background.objects.filter(club=club, name="Lamplighter").exists()


def test_update_species_sets_keeps_clears_and_undoes(club, admin_connection):
    species = Species.objects.create(club=club, name="Elf", speed=30, **RANGES)
    base = {"option_type": "species", "option_id": species.pk}
    change = _propose(
        admin_connection,
        "character_option_update",
        {**base, "usual_height_max_in": 80},
    )
    rows = {r.label: (r.before, r.after) for r in get_kind("character_option_update").diff(change)}
    assert rows["Usual height"] == ("5 ft to 6 ft", "5 ft to 6 ft 8 in")
    assert "Usual weight" not in rows
    change = _approve(change, admin_connection[1])
    assert _stored(species) == {**RANGES, "usual_height_max_in": 80}
    assert species.speed == 30
    changes.undo(change, admin_connection[1])
    assert _stored(species) == RANGES
    blank = {key: "" for key in RANGES}
    _approve(
        _propose(admin_connection, "character_option_update", {**base, **blank}),
        admin_connection[1],
    )
    assert _stored(species) == dict.fromkeys(RANGES)


def test_update_background_prompts_sets_clears_and_undoes(club, admin_connection):
    background = Background.objects.create(
        club=club, name="Sage", flaws_prompts="One\nTwo", bonds_prompts="Keep me"
    )
    base = {"option_type": "backgrounds", "option_id": background.pk}
    change = _propose(
        admin_connection, "character_option_update", {**base, "flaws_prompts": ["One", "Three"]}
    )
    rows = [(r.label, r.before, r.after) for r in get_kind("character_option_update").diff(change)]
    assert ("Flaw prompt 2", "Two", "Three") in rows
    change = _approve(change, admin_connection[1])
    background.refresh_from_db()
    assert background.prompt_lines("flaws") == ["One", "Three"]
    assert background.prompt_lines("bonds") == ["Keep me"]
    changes.undo(change, admin_connection[1])
    background.refresh_from_db()
    assert background.prompt_lines("flaws") == ["One", "Two"]
    _approve(
        _propose(admin_connection, "character_option_update", {**base, "flaws_prompts": []}),
        admin_connection[1],
    )
    background.refresh_from_db()
    assert background.flaws_prompts == ""


def test_half_pair(club):
    errors = _errors(
        club,
        "character_option_create",
        {"option_type": "species", "name": "X", "usual_height_min_in": 60},
    )
    assert "Enter both the lowest and highest height" in errors["usual_height_max_in"]
    species = Species.objects.create(club=club, name="Y", **RANGES)
    base = {"option_type": "species", "option_id": species.pk}
    errors = _errors(club, "character_option_update", {**base, "usual_weight_min_lb": ""})
    assert "usual_weight_min_lb" in errors
    # A stored end counts, so one end alone is fine when the pair stays valid.
    cleaned = get_kind("character_option_update").validate(
        club, {**base, "usual_weight_max_lb": 250}
    )
    assert cleaned["usual_weight_max_lb"] == 250


def test_reversed_pair(club):
    errors = _errors(
        club,
        "character_option_create",
        {
            "option_type": "species",
            "name": "X",
            "usual_weight_min_lb": 300,
            "usual_weight_max_lb": 100,
        },
    )
    assert errors == {"usual_weight_min_lb": "The lowest weight must not be above the highest."}
    species = Species.objects.create(club=club, name="Y", **RANGES)
    errors = _errors(
        club,
        "character_option_update",
        {"option_type": "species", "option_id": species.pk, "usual_height_min_in": 90},
    )
    assert "usual_height_min_in" in errors


@pytest.mark.parametrize("bad", [0, 361, -5, True, "tall", 1.5])
def test_range_values_are_refused(club, bad):
    errors = _errors(
        club,
        "character_option_create",
        {"option_type": "species", "name": "X", "usual_height_min_in": bad},
    )
    assert "whole number of inches from 1 to 360" in errors["usual_height_min_in"]


def test_weight_limit(club):
    errors = _errors(
        club,
        "character_option_create",
        {
            "option_type": "species",
            "name": "X",
            "usual_weight_min_lb": 5000,
            "usual_weight_max_lb": 5001,
        },
    )
    assert "usual_weight_max_lb" in errors


def test_too_many_and_too_long_prompts(club):
    errors = _errors(
        club,
        "character_option_create",
        {
            "option_type": "backgrounds",
            "name": "X",
            "ideals_prompts": ["a"] * 6,
            "bonds_prompts": ["b" * 201],
            "flaws_prompts": "one string",
            "personality_traits_prompts": ["ok", 3],
        },
    )
    assert errors["ideals_prompts"] == "Enter at most 5 prompts."
    assert errors["bonds_prompts"] == "Keep each prompt to 200 characters or fewer."
    assert set(errors) == {
        "ideals_prompts",
        "bonds_prompts",
        "flaws_prompts",
        "personality_traits_prompts",
    }
    errors = _errors(
        club,
        "character_option_create",
        {"option_type": "backgrounds", "name": "X", "ideals_prompts": ["a\nb"]},
    )
    assert "own list item" in errors["ideals_prompts"]
    ok = get_kind("character_option_create").validate(
        club,
        {
            "option_type": "backgrounds",
            "name": "X",
            "ideals_prompts": ["a"] * 5 + [],
            "bonds_prompts": ["b" * 200],
        },
    )
    assert len(ok["ideals_prompts"]) == 5


@pytest.mark.parametrize("slug,model", [("classes", CharacterClass), ("backgrounds", Background)])
def test_species_fields_refused_on_other_types(club, slug, model):
    option = model.objects.create(club=club, name="Thing")
    errors = _errors(
        club,
        "character_option_update",
        {"option_type": slug, "option_id": option.pk, **RANGES},
    )
    assert set(errors) == set(RANGES)
    assert errors["usual_height_min_in"] == "Only a species has a usual height."
    assert errors["usual_weight_min_lb"] == "Only a species has a usual weight."
    errors = _errors(club, "character_option_create", {"option_type": slug, "name": "N", **RANGES})
    assert set(errors) == set(RANGES)


@pytest.mark.parametrize("slug,model", [("species", Species), ("classes", CharacterClass)])
def test_prompt_fields_refused_on_other_types(club, slug, model):
    option = model.objects.create(club=club, name="Thing")
    errors = _errors(
        club,
        "character_option_update",
        {"option_type": slug, "option_id": option.pk, "ideals_prompts": ["x"]},
    )
    assert errors == {"ideals_prompts": "Only a background has idea prompts."}


def test_stale_proposal_is_refused(club, admin_connection):
    species = Species.objects.create(club=club, name="Elf", **RANGES)
    background = Background.objects.create(club=club, name="Sage", ideals_prompts="One")
    first = _propose(
        admin_connection,
        "character_option_update",
        {"option_type": "species", "option_id": species.pk, "usual_height_max_in": 80},
    )
    second = _propose(
        admin_connection,
        "character_option_update",
        {"option_type": "backgrounds", "option_id": background.pk, "ideals_prompts": ["Two"]},
    )
    Species.objects.filter(pk=species.pk).update(usual_height_max_in=75)
    Background.objects.filter(pk=background.pk).update(ideals_prompts="Edited")
    for change in (first, second):
        with pytest.raises(ChangeInvalid) as exc:
            changes.approve(change, admin_connection[1])
        assert CHANGED_MESSAGE in str(exc.value)


def test_srd_flag(club, admin_connection):
    species = Species.objects.create(club=club, name="Elf", is_srd=True)
    background = Background.objects.create(club=club, name="Sage", is_srd=True)
    _approve(
        _propose(
            admin_connection,
            "character_option_update",
            {"option_type": "backgrounds", "option_id": background.pk, "ideals_prompts": ["Why?"]},
        ),
        admin_connection[1],
    )
    background.refresh_from_db()
    assert not background.srd_edited
    _approve(
        _propose(
            admin_connection,
            "character_option_update",
            {"option_type": "species", "option_id": species.pk, **RANGES},
        ),
        admin_connection[1],
    )
    species.refresh_from_db()
    assert species.srd_edited


def test_list_rows(mcp, gm_connection, club):
    Species.objects.create(club=club, name="Elf", **RANGES)
    Species.objects.create(club=club, name="Plain")
    Background.objects.create(club=club, name="Sage", ideals_prompts="One\nTwo")
    secret = gm_connection[1]
    rows = {o["name"]: o for o in _data(mcp, secret, "list_character_options")["options"]}
    assert {key: rows["Elf"][key] for key in RANGES} == RANGES
    assert all(rows["Plain"][key] is None for key in RANGES)
    assert "ideals_prompts" not in rows["Sage"]
    rows = {
        o["name"]: o
        for o in _data(mcp, secret, "list_character_options", option_type="backgrounds")["options"]
    }
    assert rows["Sage"]["ideals_prompts"] == ["One", "Two"]
    assert rows["Sage"]["flaws_prompts"] == []


def test_mcp_propose_and_validate(mcp, club, admin_connection):
    species = Species.objects.create(club=club, name="Elf")
    token = create_token(admin_connection[1], club, "Second")[1]
    args = {"option_type": "species", "option_id": species.pk, **RANGES}
    status, result = mcp(token, "propose_character_option_update", **args)
    assert status == 200 and not result.get("isError"), result
    status, result = mcp(
        token,
        "propose_character_option",
        option_type="backgrounds",
        name="Hermit",
        flaws_prompts=["What do you fear?"],
    )
    assert status == 200 and not result.get("isError"), result
    status, result = mcp(
        token,
        "propose_character_option_update",
        option_type="species",
        option_id=species.pk,
        usual_height_min_in=True,
    )
    assert result.get("isError")


def test_validate_accepts_the_fields(club, admin_connection):
    species = Species.objects.create(club=club, name="Elf")
    result = validate_proposal(
        admin_connection[0],
        "character_option_update",
        {"option_type": "species", "option_id": species.pk, **RANGES},
    )
    assert result["valid"] is True


def test_bundle_updates_eleven_species_and_three_backgrounds(club, admin_connection):
    species = [Species.objects.create(club=club, name=f"Folk {i}") for i in range(11)]
    backgrounds = [Background.objects.create(club=club, name=f"Trade {i}") for i in range(3)]
    entries = [
        {
            "kind": "character_option_update",
            "option_type": "species",
            "option_id": s.pk,
            **RANGES,
        }
        for s in species
    ] + [
        {
            "kind": "character_option_update",
            "option_type": "backgrounds",
            "option_id": b.pk,
            "ideals_prompts": [f"Ideal {b.name}"],
            "flaws_prompts": ["A flaw"],
        }
        for b in backgrounds
    ]
    parent, _ = propose_bundle(
        admin_connection[0], flat_to_children({"character_options": entries})
    )
    changes.approve(parent, admin_connection[1])
    for s in species:
        assert _stored(s) == RANGES
    for b in backgrounds:
        b.refresh_from_db()
        assert b.prompt_lines("ideals") == [f"Ideal {b.name}"]
        assert b.prompt_lines("flaws") == ["A flaw"]
    changes.undo(parent, admin_connection[1])
    assert _stored(species[0]) == dict.fromkeys(RANGES)
