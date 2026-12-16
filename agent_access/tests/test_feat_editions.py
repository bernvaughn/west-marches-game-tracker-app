"""Tests for the edition of agent feat proposals (A84, A85, A89)."""

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds import get as get_kind
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.services.pending_update import update_pending
from agent_access.services.validate import validate_proposal
from agent_access.tokens import create_token
from character_build.models import CharacterChoice
from character_options.models import CharacterClass, Feat, OptionFeature
from player_characters.models import Character

pytestmark = pytest.mark.django_db

CREATE = "feat_create"
UPDATE = "feat_update"


@pytest.fixture
def admin_token(club):
    user = User.objects.create_user("agent-admin@example.com", password="pw", display_name="AA")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return create_token(user, club, "Admin agent")


@pytest.fixture
def conn(admin_token):
    return admin_token[0]


@pytest.fixture
def admin(conn):
    return conn.user


def _approved(conn, admin, kind, raw):
    change, _ = changes.propose(conn, kind, raw)
    return changes.approve(change, admin)


def _errors(club, kind, raw):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind(kind).validate(club, raw)
    return exc.value.errors


@pytest.mark.story("A84")
def test_create_stores_edition(club, conn, admin):
    stored = {}
    for edition, name in (("2014", "A"), ("2024", "B"), ("both", "C"), (None, "D")):
        raw = {"name": name} | ({"edition": edition} if edition else {})
        change = _approved(conn, admin, CREATE, raw)
        stored[name] = Feat.objects.get(pk=change.applied["feat_id"]).edition
    assert stored == {"A": "2014", "B": "2024", "C": "", "D": ""}


@pytest.mark.story("A84")
def test_bad_edition_is_refused(club):
    assert "edition" in _errors(club, CREATE, {"name": "X", "edition": "2019"})


@pytest.mark.story("A85")
def test_same_name_in_two_editions(club, conn, admin):
    _approved(conn, admin, CREATE, {"name": "Alert", "edition": "2014"})
    _approved(conn, admin, CREATE, {"name": "alert", "edition": "2024"})
    assert Feat.objects.filter(club=club, name__iexact="alert").count() == 2
    errors = _errors(club, CREATE, {"name": "Alert"})
    assert "2024 rules" in errors["name"] or "2014 rules" in errors["name"]


@pytest.mark.story("A85")
def test_edition_clashes_with_both_row(club):
    Feat.objects.create(club=club, name="Alert", edition="")
    errors = _errors(club, CREATE, {"name": "Alert", "edition": "2024"})
    assert "both editions" in errors["name"]


@pytest.mark.story("A85")
def test_update_edition_only_to_both_is_refused(club):
    Feat.objects.create(club=club, name="Alert", edition="2024")
    mine = Feat.objects.create(club=club, name="Alert", edition="2014")
    errors = _errors(club, UPDATE, {"feat_id": mine.pk, "edition": "both"})
    assert "2024 rules" in errors["name"]


@pytest.mark.story("A85")
def test_apply_create_refuses_a_later_clash(club, conn, admin):
    change, _ = changes.propose(conn, CREATE, {"name": "Alert", "edition": "2024"})
    Feat.objects.create(club=club, name="Alert", edition="")
    with pytest.raises(ChangeInvalid):
        changes.approve(change, admin)


@pytest.mark.story("A85")
def test_pending_proposals_clash(club, conn):
    changes.propose(conn, CREATE, {"name": "Alert", "edition": "2014"})
    with pytest.raises(ChangeInvalid) as exc:
        changes.propose(conn, CREATE, {"name": "ALERT", "edition": "2014"})
    assert "pending proposal" in str(exc.value)
    result = validate_proposal(conn, CREATE, {"name": "Alert", "edition": "2014"})
    assert result["valid"] is False
    other, _ = changes.propose(conn, CREATE, {"name": "Alert", "edition": "2024"})
    assert other.pk


@pytest.mark.story("A85")
def test_update_pending_to_own_values_passes(club, conn):
    change, _ = changes.propose(conn, CREATE, {"name": "Alert", "edition": "2014"})
    update_pending(conn, change.pk, {"name": "Alert", "edition": "2014"})


@pytest.mark.story("A84")
def test_update_keeps_and_changes_edition(club, conn, admin):
    feat = Feat.objects.create(club=club, name="Alert", edition="2014")
    _approved(conn, admin, UPDATE, {"feat_id": feat.pk, "description": "x"})
    feat.refresh_from_db()
    assert feat.edition == "2014"
    change = _approved(conn, admin, UPDATE, {"feat_id": feat.pk, "edition": "2024"})
    feat.refresh_from_db()
    assert feat.edition == "2024"
    changes.undo(change, admin)
    feat.refresh_from_db()
    assert feat.edition == "2014"


@pytest.mark.story("A89")
def test_edition_change_warns_about_hidden_picks(club, conn, player):
    feat = Feat.objects.create(club=club, name="Alert")
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    slot = OptionFeature.objects.create(
        club=club, character_class=fighter, name="Boost", choice_kind="feat", choice_count=1
    )
    owner = Membership.objects.get(user=player, club=club)
    hero = Character.objects.create(club=club, owner=owner, name="Aria", rules_edition="2014")
    CharacterChoice.objects.create(character=hero, feature=slot, slot=0, feat=feat)
    change, _ = changes.propose(conn, UPDATE, {"feat_id": feat.pk, "edition": "2024"})
    warnings = get_kind(UPDATE).warnings(change)
    assert len(warnings) == 1 and "1 character on 2014 rules" in warnings[0]
    plain, _ = changes.propose(conn, UPDATE, {"feat_id": feat.pk, "description": "y"})
    assert get_kind(UPDATE).warnings(plain) == []


@pytest.mark.story("A84")
def test_old_proposals_still_approve_and_undo(club, conn, admin):
    create = ProposedChange.objects.create(
        club=club, connection=conn, kind=CREATE, payload={"name": "Old"}, before={}
    )
    changes.approve(create, admin)
    feat = Feat.objects.get(club=club, name="Old")
    update = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind=UPDATE,
        payload={"feat_id": feat.pk, "description": "new"},
        before={"feat_id": feat.pk, "name": "Old", "description": ""},
    )
    changes.approve(update, admin)
    changes.undo(update, admin)
    changes.undo(create, admin)
    assert not Feat.objects.filter(club=club, name="Old").exists()


@pytest.mark.story("A84")
def test_diff_rows_show_edition(club, conn):
    create, _ = changes.propose(conn, CREATE, {"name": "Alert", "edition": "2014"})
    assert "Edition" in [r.label for r in get_kind(CREATE).diff(create)]
    feat = Feat.objects.create(club=club, name="Other", edition="2014")
    update, _ = changes.propose(conn, UPDATE, {"feat_id": feat.pk, "edition": "2024"})
    row = next(r for r in get_kind(UPDATE).diff(update) if r.label == "Edition")
    assert row.before != row.after
