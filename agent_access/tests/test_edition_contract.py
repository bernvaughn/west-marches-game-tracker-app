"""Tests for the shared edition contract: helpers, hooks and limits."""

import pytest

from agent_access.change_kinds import _KINDS as KINDS
from agent_access.change_kinds import ChangeInvalid, base
from agent_access.change_kinds.edition_names import (
    clash_message,
    clean_edition,
    hidden_pick_count,
    pending_payloads,
    state_matches,
)
from agent_access.mcp.limits import LIMITS
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.services.pending_update import PendingUpdateError, update_pending
from agent_access.services.validate import validate_proposal
from character_build.models import CharacterChoice
from character_options.editions import (
    EDITION_INPUTS,
    covers,
    edition_label,
    parse_edition,
)
from character_options.models import CharacterClass, OptionFeature, Subclass

pytestmark = pytest.mark.django_db

STUB = "stub_named"


@pytest.mark.story("A84")
def test_parse_edition():
    assert EDITION_INPUTS == ("2014", "2024", "both")
    assert parse_edition("both") == ""
    assert parse_edition("") == ""
    assert parse_edition(" 2024 ") == "2024"
    assert parse_edition("Both") == ""
    assert parse_edition("2019") is None
    assert parse_edition(2024) is None
    assert parse_edition(None) is None


@pytest.mark.story("A84")
def test_edition_label_and_covers():
    assert edition_label("2014") == "2014 rules"
    assert edition_label("2024") == "2024 rules"
    assert edition_label("") == "Both editions"
    assert covers("", "2014")
    assert covers("2024", "2024")
    assert not covers("2024", "2014")
    assert not covers("2014", "")


@pytest.mark.story("A84")
@pytest.mark.parametrize(
    ("raw", "expected", "has_error"),
    [
        (None, "", False),
        ("both", "", False),
        ("Both", "", False),
        (" 2024 ", "2024", False),
        ("2014", "2014", False),
        ("2019", None, True),
        (2024, None, True),
    ],
)
def test_clean_edition(raw, expected, has_error):
    errors = {}
    assert clean_edition(raw, errors) == expected
    assert ("edition" in errors) is has_error


@pytest.mark.story("A85")
def test_clash_message():
    assert clash_message("subclass", "Eldritch Knight", "in this class", "2024") == (
        "A subclass named Eldritch Knight already exists in this class for 2024 rules."
    )
    assert clash_message("feat", "Alert", "", "") == (
        "A feat named Alert already exists for both editions."
    )


@pytest.mark.story("A85")
def test_state_matches():
    assert state_matches({"a": 1, "b": 2}, {"a": 1})
    assert state_matches({"a": 1}, {})
    assert not state_matches({"a": 1}, {"a": 2})
    assert not state_matches({}, {"a": 1})


@pytest.mark.story("A85")
def test_pending_payloads(club, gm_connection):
    conn, _ = gm_connection
    from accounts.models import Club

    other_club = Club.objects.create(name="Other", slug="other")

    def make(kind="subclass_create", status="pending", parent=None, club_=club, **kw):
        return ProposedChange.objects.create(
            club=club_,
            connection=conn,
            kind=kind,
            payload={"name": kw.pop("name", "X")},
            before={},
            status=status,
            parent=parent,
            **kw,
        )

    top = make(name="Top")
    edited = make(name="Orig", edited_payload={"name": "Edited"})
    live_parent = make(kind="bundle", name="Bundle")
    live_child = make(parent=live_parent, name="Child")
    dead_parent = make(kind="bundle", status="rejected")
    make(parent=dead_parent, name="Dead")
    make(status="approved", name="Done")
    make(club_=other_club, name="Elsewhere")
    make(kind="feat_create", name="Feat")
    excluded = make(name="Excluded")
    excl_parent = make(kind="bundle", name="ExclBundle")
    make(parent=excl_parent, name="ExclChild")

    keys = ("subclass_create",)
    found = {pk: p["name"] for pk, _, p in pending_payloads(club, keys)}
    assert found[top.pk] == "Top"
    assert found[edited.pk] == "Edited"
    assert found[live_child.pk] == "Child"
    assert set(found.values()) == {"Top", "Edited", "Child", "Excluded", "ExclChild"}

    found = {p["name"] for _, _, p in pending_payloads(club, keys, {excluded.pk, excl_parent.pk})}
    assert found == {"Top", "Edited", "Child"}


@pytest.mark.story("A89")
def test_hidden_pick_count(club, character):
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Champion")
    feature = OptionFeature.objects.create(
        club=club, character_class=fighter, name="Archetype", choice_kind="subclass"
    )
    character.rules_edition = "2014"
    character.save()
    CharacterChoice.objects.create(character=character, feature=feature, slot=0, subclass=sub)

    assert hidden_pick_count(sub, "2024") == 1
    assert hidden_pick_count(sub, "2014") == 0
    assert hidden_pick_count(sub, "") == 0
    assert hidden_pick_count(object(), "2024") == 0


@pytest.mark.story("A86")
def test_limits_in_describe():
    assert LIMITS["max_subclass_features"] == 30
    assert LIMITS["editions"] == ("2014", "2024", "both")


@pytest.mark.story("A86")
def test_describe_mcp_lists_new_limits(club):
    from types import SimpleNamespace

    from agent_access.mcp.tools_describe import describe_mcp

    out = describe_mcp(SimpleNamespace(club=club))
    assert out["limits"]["max_subclass_features"] == 30
    assert out["allowed_values"]["editions"] == ["2014", "2024", "both"]


def test_change_kind_hooks_default_to_none():
    kind = _stub(with_hook=False)
    assert kind.pending_clash is None
    assert kind.warnings is None


def _stub(with_hook=True, hook=None):
    def validate(club, raw):
        return {"name": raw["name"]}

    def clash(club, cleaned, exclude_ids):
        for _pk, _kind, payload in pending_payloads(club, [STUB], exclude_ids):
            if payload["name"] == cleaned["name"]:
                return {"name": clash_message("stub", cleaned["name"], "", "")}
        return {}

    return base.ChangeKind(
        key=STUB,
        label="Stub",
        validate=validate,
        snapshot=lambda c, d: {},
        apply=lambda c, ch: None,
        undo=lambda c, a: None,
        diff=lambda c: [],
        pending_clash=(hook or clash) if with_hook else None,
    )


@pytest.fixture
def stub(monkeypatch):
    monkeypatch.setitem(KINDS, STUB, _stub())


@pytest.mark.story("A85")
def test_propose_refuses_pending_clash(stub, gm_connection):
    conn, _ = gm_connection
    changes.propose(conn, STUB, {"name": "A"})
    with pytest.raises(ChangeInvalid) as exc:
        changes.propose(conn, STUB, {"name": "A"})
    assert "already exists" in str(exc.value)
    assert "name" in exc.value.errors
    assert ProposedChange.objects.filter(kind=STUB).count() == 1


@pytest.mark.story("A85")
def test_validate_reports_pending_clash(stub, gm_connection):
    conn, _ = gm_connection
    changes.propose(conn, STUB, {"name": "A"})
    result = validate_proposal(conn, STUB, {"name": "A"})
    assert result["valid"] is False
    assert any(e.startswith("name: A stub named A") for e in result["errors"])
    assert validate_proposal(conn, STUB, {"name": "B"})["valid"] is True


@pytest.mark.story("A85")
def test_update_pending_never_clashes_with_itself(stub, gm_connection):
    conn, _ = gm_connection
    first, _ = changes.propose(conn, STUB, {"name": "A"})
    second, _ = changes.propose(conn, STUB, {"name": "B"})
    same, _ = update_pending(conn, first.pk, {"name": "A"}, note="n")
    assert same.pk == first.pk
    with pytest.raises(PendingUpdateError) as exc:
        update_pending(conn, second.pk, {"name": "A"})
    assert "name" in exc.value.errors


def test_kind_without_hook_unchanged(monkeypatch, gm_connection):
    monkeypatch.setitem(KINDS, STUB, _stub(with_hook=False))
    conn, _ = gm_connection
    changes.propose(conn, STUB, {"name": "A"})
    changes.propose(conn, STUB, {"name": "A"}, idempotency_key="k2")
    assert ProposedChange.objects.filter(kind=STUB).count() == 2


def test_admin_edit_and_approve_skip_hook(monkeypatch, gm_connection, club_admin):
    conn, _ = gm_connection
    monkeypatch.setitem(KINDS, STUB, _stub(with_hook=False))
    change, _ = changes.propose(conn, STUB, {"name": "A"})

    def boom(club, cleaned, exclude_ids):
        raise AssertionError("hook must not run")

    monkeypatch.setitem(KINDS, STUB, _stub(hook=boom))
    changes.edit(change, club_admin, {"name": "B"})
    changes.approve(change, club_admin)
