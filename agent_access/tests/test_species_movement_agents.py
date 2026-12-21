"""U847: agents read and propose a species' walking speed, sizes and other speeds."""

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.character_option import CHANGED_MESSAGE
from agent_access.mcp.server import server  # noqa: F401
from agent_access.services import changes
from agent_access.tokens import create_token
from character_options.models import Background, CharacterClass, Species

pytestmark = [pytest.mark.django_db, pytest.mark.story("U847")]


@pytest.fixture
def admin_connection(club):
    user = User.objects.create_user("u847-admin@example.com", password="pw", display_name="A")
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


def test_list_rows(mcp, gm_connection, club):
    Species.objects.create(
        club=club, name="Genasi", speed=30, sizes=["medium"], speeds={"swim": "walk", "fly": 20}
    )
    Species.objects.create(club=club, name="Plain")
    CharacterClass.objects.create(club=club, name="Fighter")
    rows = {o["name"]: o for o in _data(mcp, gm_connection[1], "list_character_options")["options"]}
    assert rows["Genasi"]["speed"] == 30
    assert rows["Genasi"]["sizes"] == ["medium"]
    assert rows["Genasi"]["speeds"] == {"swim": "walk", "fly": 20}
    assert (rows["Plain"]["speed"], rows["Plain"]["sizes"], rows["Plain"]["speeds"]) == (
        None,
        [],
        {},
    )
    assert not {"speed", "sizes", "speeds"} & set(rows["Fighter"])


def test_create_approve_and_undo(club, admin_connection):
    raw = {
        "option_type": "species",
        "name": "Aarakocra",
        "speed": "30",
        "sizes": ["Medium", "small"],
        "speeds": {"fly": 50, "swim": "walk"},
    }
    change = _propose(admin_connection, "character_option_create", raw)
    labels = {row.label: row.after for row in get_kind("character_option_create").diff(change)}
    assert labels["Speed"] == "30 ft"
    assert labels["Size"] == "Small or Medium"
    assert labels["Other speeds"] == "Swim equal to walking speed, Fly 50 ft"
    change = _approve(change, admin_connection[1])
    species = Species.objects.get(club=club, name="Aarakocra")
    assert species.speed == 30
    assert species.sizes == ["small", "medium"]
    assert species.speeds == {"fly": 50, "swim": "walk"}
    changes.undo(change, admin_connection[1])
    assert not Species.objects.filter(club=club, name="Aarakocra").exists()


def test_update_sets_clears_and_undoes(club, admin_connection):
    species = Species.objects.create(
        club=club, name="Tabaxi", speed=30, sizes=["medium"], speeds={"climb": 20}
    )
    base = {"option_type": "species", "option_id": species.pk}
    change = _approve(
        _propose(
            admin_connection,
            "character_option_update",
            {**base, "speed": 35, "sizes": ["small", "medium"], "speeds": {"fly": 30}},
        ),
        admin_connection[1],
    )
    species.refresh_from_db()
    assert (species.speed, species.sizes, species.speeds) == (35, ["small", "medium"], {"fly": 30})
    changes.undo(change, admin_connection[1])
    species.refresh_from_db()
    assert (species.speed, species.sizes, species.speeds) == (30, ["medium"], {"climb": 20})
    _approve(
        _propose(
            admin_connection,
            "character_option_update",
            {**base, "speed": "", "sizes": [], "speeds": {}},
        ),
        admin_connection[1],
    )
    species.refresh_from_db()
    assert (species.speed, species.sizes, species.speeds) == (None, [], {})


def test_refusals_report_every_problem(club):
    species = Species.objects.create(club=club, name="Elf")
    errors = _errors(
        club,
        "character_option_update",
        {
            "option_type": "species",
            "option_id": species.pk,
            "speed": 121,
            "sizes": ["huge"],
            "speeds": {"burrow": 10, "fly": True},
        },
    )
    assert set(errors) == {"speed", "sizes", "speeds"}
    assert "0 to 120" in errors["speed"]
    for bad in (True, -1, "fast", 1.5):
        errors = _errors(
            club,
            "character_option_create",
            {"option_type": "species", "name": "X", "speed": bad},
        )
        assert "speed" in errors
    errors = _errors(
        club,
        "character_option_create",
        {"option_type": "species", "name": "X", "sizes": "medium", "speeds": {"swim": 500}},
    )
    assert set(errors) == {"sizes", "speeds"}


@pytest.mark.parametrize("slug,model", [("classes", CharacterClass), ("backgrounds", Background)])
def test_other_kinds_refuse_the_fields(club, slug, model):
    option = model.objects.create(club=club, name="Thing")
    values = {"speed": 30, "sizes": ["small"], "speeds": {"fly": 10}}
    assert set(
        _errors(club, "character_option_create", {"option_type": slug, "name": "N", **values})
    ) == set(values)
    errors = _errors(
        club,
        "character_option_update",
        {"option_type": slug, "option_id": option.pk, **values},
    )
    assert set(errors) == set(values)


def test_update_needs_a_field(club):
    species = Species.objects.create(club=club, name="Elf")
    errors = _errors(
        club, "character_option_update", {"option_type": "species", "option_id": species.pk}
    )
    assert "speed, sizes or speeds" in errors["fields"]


def test_stale_check_after_admin_edit(club, admin_connection):
    species = Species.objects.create(club=club, name="Elf", speeds={"swim": 10})
    change = _propose(
        admin_connection,
        "character_option_update",
        {"option_type": "species", "option_id": species.pk, "speeds": {"fly": 30}},
    )
    species.speeds = {"climb": 5}
    species.save()
    with pytest.raises(ChangeInvalid, match=CHANGED_MESSAGE):
        changes.approve(change, admin_connection[1])


def test_mcp_propose_and_bool_refused(mcp, admin_connection, club):
    secret = create_token(admin_connection[1], club, "Mcp agent")[1]
    out = _data(
        mcp,
        secret,
        "propose_character_option",
        option_type="species",
        name="Kenku",
        speed=30,
        sizes=["medium"],
        speeds={"climb": "walk"},
    )
    assert out
    status, result = mcp(
        secret, "propose_character_option", option_type="species", name="Other", speed=True
    )
    assert result.get("isError") or status != 200
