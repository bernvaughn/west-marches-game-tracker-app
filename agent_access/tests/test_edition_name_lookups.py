"""Agent change kinds and MCP rows with a 2014 and a 2024 row of one name."""

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds import get as get_kind
from agent_access.tokens import create_token
from character_options.models import CharacterClass, Feat, Subclass

from .test_a78_subclass_feat_proposals import _approved

pytestmark = [pytest.mark.django_db, pytest.mark.story("U370")]


@pytest.fixture
def admin_token(club):
    user = User.objects.create_user("ed-admin@example.com", password="pw", display_name="ED")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return create_token(user, club, "Admin agent")


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.fixture
def champions(club, fighter):
    return [
        Subclass.objects.create(club=club, character_class=fighter, name="Champion", edition=e)
        for e in ("2014", "2024")
    ]


@pytest.fixture
def grapplers(club):
    return [Feat.objects.create(club=club, name="Grappler", edition=e) for e in ("2014", "2024")]


@pytest.mark.parametrize("index", [0, 1])
def test_subclass_update_either_edition(club, champions, admin_token, index):
    conn = admin_token[0]
    row = champions[index]
    _approved(
        conn,
        conn.user,
        "subclass_update",
        {"subclass_id": row.pk, "name": "Champion", "description": "New."},
    )
    row.refresh_from_db()
    assert row.description == "New."


def test_subclass_create_duplicate_refused(club, fighter, champions):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind("subclass_create").validate(club, {"class_id": fighter.pk, "name": "Champion"})
    assert "name" in exc.value.errors


@pytest.mark.parametrize("index", [0, 1])
def test_feat_update_either_edition(club, grapplers, admin_token, index):
    conn = admin_token[0]
    row = grapplers[index]
    _approved(
        conn, conn.user, "feat_update", {"feat_id": row.pk, "name": "Grappler", "description": "X."}
    )
    row.refresh_from_db()
    assert row.description == "X."


def test_feat_create_duplicate_refused(club, grapplers):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind("feat_create").validate(club, {"name": "Grappler"})
    assert "name" in exc.value.errors
