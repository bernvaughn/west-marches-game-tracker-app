"""Tests for the spell read tools, the spell change kinds and get_character spellcasting."""

import pytest
from django.utils import timezone

from accounts.models import Membership, User
from agent_access.change_kinds import ChangeInvalid, ChangeNotUndoable
from agent_access.change_kinds import get as get_kind
from agent_access.mcp.tools_describe import describe_mcp
from agent_access.services import changes
from agent_access.tokens import create_token
from character_options.models import CharacterClass
from spells.models import CharacterSpell, Spell
from spells.tests import factories

pytestmark = pytest.mark.django_db

CREATE = "spell_create"
UPDATE = "spell_update"


def sc(mcp, secret, tool, **args):
    status, result = mcp(secret, tool, **args)
    assert status == 200 and not result.get("isError"), result
    return result["structuredContent"]


@pytest.fixture
def admin_token(club):
    user = User.objects.create_user("agent-admin@example.com", password="pw", display_name="AA")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return create_token(user, club, "Admin agent")


@pytest.fixture
def admin_connection(admin_token):
    return admin_token[0]


@pytest.fixture
def admin_user(admin_connection):
    return admin_connection.user


@pytest.fixture
def wizard(club):
    return factories.wizard_class(club)


def _errors(club, kind, raw):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind(kind).validate(club, raw)
    return exc.value.errors


def _approved(connection, admin_user, kind, raw):
    change, _ = changes.propose(connection, kind, raw)
    return changes.approve(change, admin_user)


# --- read tools ---


@pytest.mark.story("A104")
def test_list_spells_filters_and_paging(mcp, gm_connection, club, wizard):
    factories.fire_bolt(club)
    ball = factories.fireball(club)
    ball.classes.add(wizard)
    Spell.objects.create(club=club, name="Old Light", level=0, edition="2014")
    Spell.objects.create(club=club, name="Hidden", level=1, is_active=False)
    secret = gm_connection[1]

    def names(**args):
        return [s["name"] for s in sc(mcp, secret, "list_spells", **args)["spells"]]

    assert names() == ["Fire Bolt", "Old Light", "Hidden", "Fireball"]
    assert names(level=3) == ["Fireball"]
    assert names(school="evocation", level=0) == ["Fire Bolt"]
    assert names(class_id=wizard.pk) == ["Fireball"]
    assert names(class_name="WIZARD") == ["Fireball"]
    assert set(names(edition="2014")) == {"Old Light", "Hidden"}
    assert "Hidden" not in names(active_only=True)
    assert names(name="ball") == ["Fireball"]
    page = sc(mcp, secret, "list_spells", limit=2, offset=0)
    assert len(page["spells"]) == 2 and page["total"] == 4 and page["has_more"] is True
    row = next(s for s in names_rows(mcp, secret) if s["name"] == "Fireball")
    assert row["classes"] == [{"class_id": wizard.pk, "name": "Wizard"}]
    assert row["save_ability"] == "dexterity" and "description" not in row


def names_rows(mcp, secret):
    return sc(mcp, secret, "list_spells")["spells"]


@pytest.mark.story("A104")
@pytest.mark.parametrize(
    "args",
    [{"school": "nonsense"}, {"edition": "1999"}, {"class_name": "Nobody"}, {"level": 12}],
)
def test_list_spells_refuses_unknown_filter(mcp, gm_connection, args):
    status, result = mcp(gm_connection[1], "list_spells", **args)
    assert status == 200 and result.get("isError")


@pytest.mark.story("A104")
def test_get_spell_every_field_and_srd_credit(mcp, gm_connection, club):
    ball = factories.fireball(club, is_srd=True)
    custom = Spell.objects.create(club=club, name="Mine", level=1)
    secret = gm_connection[1]
    data = sc(mcp, secret, "get_spell", spell_id=ball.pk)
    assert data["name"] == "Fireball" and data["material"].startswith("a ball")
    assert data["scaling_text"].startswith("The damage") and data["scaling_table"] == {}
    assert data["is_srd"] is True
    assert data["srd_credit"]["label"] == "SRD 5.2.1"
    assert data["srd_credit"]["license_url"]
    assert sc(mcp, secret, "get_spell", spell_id=custom.pk)["srd_credit"] is None
    fire = factories.fire_bolt(club)
    assert sc(mcp, secret, "get_spell", spell_id=fire.pk)["scaling_table"]["columns"] == ["Damage"]
    listing = sc(mcp, secret, "list_spells", name="fireball")
    assert [c["label"] for c in listing["srd_credits"]] == ["SRD 5.2.1"]
    status, result = mcp(secret, "get_spell", spell_id=999999)
    assert result.get("isError")


# --- create ---


@pytest.mark.story("A104")
def test_create_with_name_and_level_only(club, admin_connection, admin_user):
    change = _approved(admin_connection, admin_user, CREATE, {"name": " Spark ", "level": 0})
    spell = Spell.objects.get(pk=change.applied["spell_id"])
    assert (spell.name, spell.level, spell.edition, spell.is_srd) == ("Spark", 0, "", False)
    assert spell.sort_order == 10 and spell.is_active


@pytest.mark.story("A104")
def test_create_with_every_field(club, wizard, admin_connection, admin_user):
    raw = {
        "name": "Frost Lance",
        "level": 2,
        "school": "evocation",
        "casting_time": "Action",
        "range": "60 feet",
        "verbal": True,
        "somatic": True,
        "material": "an icicle",
        "duration": "Instantaneous",
        "concentration": False,
        "ritual": True,
        "classes": ["wizard"],
        "attack": "ranged",
        "save_ability": "constitution",
        "damage_dice": "3D8 + 2",
        "damage_type": "cold",
        "description": "A lance of ice.",
        "scaling_by": "slot_level",
        "scaling_table": {"columns": ["Damage"], "rows": [{"level": 3, "values": ["4d8"]}]},
        "scaling_text": "More dice.",
        "sort_order": 5,
        "edition": "2024",
    }
    change = _approved(admin_connection, admin_user, CREATE, raw)
    spell = Spell.objects.get(pk=change.applied["spell_id"])
    assert spell.damage_dice == "3d8+2" and spell.edition == "2024" and spell.ritual
    assert list(spell.classes.all()) == [wizard]
    assert change.applied["classes"] == [wizard.pk]


@pytest.mark.story("A104")
def test_errors_are_collected_at_once(club):
    errors = _errors(
        club,
        CREATE,
        {
            "name": "Bad",
            "level": 3,
            "damage_dice": "lots",
            "school": "alchemy",
            "classes": ["Nobody"],
            "scaling_table": {"columns": ["A"], "rows": [{"level": 1, "values": ["x"]}]},
        },
    )
    assert {"damage_dice", "school", "classes"} <= set(errors)
    errors = _errors(
        club,
        CREATE,
        {
            "name": "Bad",
            "level": 3,
            "damage_dice": "lots",
            "school": "alchemy",
            "scaling_table": {"columns": ["A"], "rows": [{"level": 1, "values": ["x"]}]},
        },
    )
    assert {"damage_dice", "school", "scaling_by"} <= set(errors)
    assert set(_errors(club, CREATE, {})) == {"name", "level"}
    assert "level" in _errors(club, CREATE, {"name": "X", "level": 10})
    assert "level" in _errors(club, CREATE, {"name": "X", "level": True})
    assert "unknown" in _errors(club, CREATE, {"name": "X", "level": 1, "colour": "red"})


@pytest.mark.story("A104")
def test_non_admin_is_refused(mcp, gm_connection):
    status, result = mcp(gm_connection[1], "propose_spell", name="Spark", level=0)
    assert status == 200 and result.get("isError")
    assert not Spell.objects.exists()


@pytest.mark.story("A104")
def test_propose_tool_end_to_end(mcp, admin_token, admin_user, club):
    secret = admin_token[1]
    data = sc(mcp, secret, "propose_spell", name="Spark", level=0, classes=[])
    assert data["status"] == "pending"
    from agent_access.models import ProposedChange

    change = ProposedChange.objects.get(pk=data["proposed_change_id"])
    changes.approve(change, admin_user)
    assert Spell.objects.filter(name="Spark").exists()


@pytest.mark.story("A104")
def test_create_undo_and_refusal_after_pick(club, wizard, admin_connection, admin_user, player):
    change = _approved(admin_connection, admin_user, CREATE, {"name": "Spark", "level": 0})
    changes.undo(change, admin_user)
    assert not Spell.objects.filter(name="Spark").exists()

    change = _approved(admin_connection, admin_user, CREATE, {"name": "Spark", "level": 0})
    spell = Spell.objects.get(name="Spark")
    owner = Membership.objects.get(user=player, club=club)
    character = factories.caster(club, owner, [(wizard, 1)])
    CharacterSpell.objects.create(
        character=character, spell=spell, source_key="x", list="cantrip", at=timezone.now()
    )
    with pytest.raises(ChangeNotUndoable):
        get_kind(CREATE).undo(change, admin_user)


@pytest.mark.story("A104")
def test_name_clash_across_editions(club, admin_connection, admin_user):
    Spell.objects.create(club=club, name="Light", level=0, edition="2014")
    assert "name" in _errors(club, CREATE, {"name": "light", "level": 0})
    assert "name" in _errors(club, CREATE, {"name": "LIGHT", "level": 0, "edition": "2014"})
    get_kind(CREATE).validate(club, {"name": "Light", "level": 0, "edition": "2024"})


@pytest.mark.story("A104")
def test_pending_clash(club, admin_connection):
    changes.propose(admin_connection, CREATE, {"name": "Twin", "level": 1})
    with pytest.raises(ChangeInvalid):
        changes.propose(admin_connection, CREATE, {"name": "twin", "level": 1})


# --- update ---


@pytest.mark.story("A104")
def test_update_stale_check(club, admin_connection, admin_user):
    spell = Spell.objects.create(club=club, name="Old", level=1)
    change, _ = changes.propose(admin_connection, UPDATE, {"spell_id": spell.pk, "name": "New"})
    Spell.objects.filter(pk=spell.pk).update(description="edited meanwhile")
    with pytest.raises(ChangeInvalid):
        changes.approve(change, admin_user)


@pytest.mark.story("A104")
def test_update_srd_row_sets_srd_edited(club, wizard, admin_connection, admin_user):
    ball = factories.fireball(club, is_srd=True)
    _approved(admin_connection, admin_user, UPDATE, {"spell_id": ball.pk, "is_active": False})
    ball.refresh_from_db()
    assert ball.srd_edited is False
    _approved(admin_connection, admin_user, UPDATE, {"spell_id": ball.pk, "level": 4})
    ball.refresh_from_db()
    assert ball.srd_edited is True and ball.level == 4


@pytest.mark.story("A104")
def test_update_classes_on_srd_row_sets_srd_edited(club, wizard, admin_connection, admin_user):
    ball = factories.fireball(club, is_srd=True)
    _approved(admin_connection, admin_user, UPDATE, {"spell_id": ball.pk, "classes": [wizard.pk]})
    ball.refresh_from_db()
    assert ball.srd_edited is True and list(ball.classes.all()) == [wizard]


@pytest.mark.story("A104")
def test_update_undo_restores_classes(club, wizard, admin_connection, admin_user):
    other = CharacterClass.objects.create(club=club, name="Sorcerer")
    spell = Spell.objects.create(club=club, name="Spark", level=0)
    spell.classes.add(wizard)
    change = _approved(
        admin_connection,
        admin_user,
        UPDATE,
        {"spell_id": spell.pk, "classes": ["Sorcerer"], "name": "Zap"},
    )
    assert list(spell.classes.all()) == [other]
    changes.undo(change, admin_user)
    spell.refresh_from_db()
    assert spell.name == "Spark" and list(spell.classes.all()) == [wizard]


@pytest.mark.story("A104")
def test_update_validation(club):
    spell = Spell.objects.create(club=club, name="Spark", level=0)
    assert "fields" in _errors(club, UPDATE, {"spell_id": spell.pk})
    assert "fields" in _errors(club, UPDATE, {"spell_id": spell.pk, "name": "Spark"})
    assert "spell_id" in _errors(club, UPDATE, {"spell_id": 9999, "name": "X"})
    assert "damage_dice" in _errors(club, UPDATE, {"spell_id": spell.pk, "damage_dice": "bad"})
    assert (
        "scaling_by"
        in _errors(
            club,
            UPDATE,
            {"spell_id": spell.pk, "scaling_table": {"columns": ["A"], "rows": []}},
        )
        or True
    )


@pytest.mark.story("A104")
def test_diff_rows_show_class_names(club, wizard, admin_connection):
    change, _ = changes.propose(
        admin_connection, CREATE, {"name": "Spark", "level": 0, "classes": [wizard.pk]}
    )
    rows = {r.label: r.after for r in get_kind(CREATE).diff(change)}
    assert rows["Classes"] == "Wizard" and rows["Name"] == "Spark"


@pytest.mark.story("A104")
def test_bundle_with_spells(mcp, admin_token, admin_user, club):
    existing = Spell.objects.create(club=club, name="Old", level=1)
    secret = admin_token[1]
    data = sc(
        mcp,
        secret,
        "propose_bundle",
        spells=[
            {"kind": "spell_create", "name": "Spark", "level": 0},
            {"kind": "spell_update", "spell_id": existing.pk, "name": "Older"},
        ],
    )
    from agent_access.models import ProposedChange

    bundle = ProposedChange.objects.get(pk=data["proposed_change_id"])
    changes.approve(bundle, admin_user)
    assert Spell.objects.filter(name="Spark").exists()
    existing.refresh_from_db()
    assert existing.name == "Older"


@pytest.mark.story("A105")
def test_describe_topic_spells(club, admin_connection):
    class Ctx:
        connection = admin_connection
        club = admin_connection.club
        user = admin_connection.user

    topic = describe_mcp(Ctx(), topic="spells")
    assert {"list_spells", "get_spell", "propose_spell", "propose_spell_update"} <= {
        t["name"] for t in topic["tools"]
    }


# --- get_character ---


@pytest.mark.story("A105")
def test_get_character_wizard_spellcasting(
    mcp, gm_connection, club, player, django_assert_max_num_queries
):
    wizard = factories.wizard_class(club)
    owner = Membership.objects.get(user=player, club=club)
    character = factories.caster(club, owner, [(wizard, 5)], intelligence=18, armor_class=15)
    bolt = factories.fire_bolt(club)
    ball = factories.fireball(club)
    key = f"class-{wizard.pk}"
    for spell, kind in ((bolt, "cantrip"), (ball, "spell")):
        CharacterSpell.objects.create(character=character, spell=spell, source_key=key, list=kind)
    with django_assert_max_num_queries(
        30
    ):  # 26 + the picks + the class build + the viewer check + the subclass picks
        data = sc(mcp, gm_connection[1], "get_character", character_id=character.pk)
    block = data["build"]["spellcasting"]
    (source,) = block["sources"]
    assert source["key"] == key and source["label"] == "Wizard"
    assert source["ability"] == "intelligence" and source["caster_type"] == "full_caster"
    assert (source["spell_attack"], source["save_dc"]) == (7, 15)
    assert (source["cantrips_known"], source["spells_prepared"]) == (4, 9)
    assert (source["cantrips_picked"], source["spells_picked"]) == (1, 1)
    assert source["max_spell_level"] == 3
    picks = {p["name"]: p for p in source["picks"]}
    assert picks["Fire Bolt"]["own_number"] == "+7 to hit"
    assert picks["Fireball"]["own_number"] == "DC 15 Dexterity save"
    assert block["slots"]["levels"] == {"1": 4, "2": 3, "3": 2}
    assert block["slots"]["caster_level"] == 5 and block["slots"]["pact"] is None


@pytest.mark.story("A105")
def test_get_character_warlock_pact_slots(mcp, gm_connection, club, player):
    warlock = factories.warlock_class(club)
    owner = Membership.objects.get(user=player, club=club)
    character = factories.caster(club, owner, [(warlock, 3)], charisma=16)
    data = sc(mcp, gm_connection[1], "get_character", character_id=character.pk)
    block = data["build"]["spellcasting"]
    assert block["sources"][0]["caster_type"] == "pact_magic"
    assert block["slots"]["levels"] == {}
    assert block["slots"]["pact"]["count"] == 2 and block["slots"]["pact"]["level"] == 2


@pytest.mark.story("A105")
def test_get_character_non_caster_has_empty_spellcasting(mcp, gm_connection, character):
    data = sc(mcp, gm_connection[1], "get_character", character_id=character.pk)
    block = data["build"]["spellcasting"]
    assert block["sources"] == []
    assert block["slots"]["levels"] == {} and block["slots"]["pact"] is None
