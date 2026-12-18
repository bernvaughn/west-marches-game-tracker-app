"""Approved agent updates set srd_edited on SRD rows (U719)."""

import pytest

from accounts.models import Membership, User
from agent_access.services import changes
from agent_access.tokens import create_token
from character_options.models import CharacterClass, Feat, OptionFeature, Subclass

pytestmark = [pytest.mark.django_db, pytest.mark.story("U719")]


@pytest.fixture
def admin_user(club):
    user = User.objects.create_user("agent-admin@example.com", password="pw", display_name="AA")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return user


@pytest.fixture
def connection(admin_user, club):
    return create_token(admin_user, club, "Admin agent")[0]


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


def approve(connection, admin_user, kind, raw):
    change, _ = changes.propose(connection, kind, raw)
    changes.approve(change, admin_user)


def test_subclass_update(club, fighter, connection, admin_user):
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Champion", is_srd=True)
    approve(connection, admin_user, "subclass_update", {"subclass_id": sub.pk, "sort_order": 4})
    sub.refresh_from_db()
    assert not sub.srd_edited
    approve(connection, admin_user, "subclass_update", {"subclass_id": sub.pk, "description": "N"})
    sub.refresh_from_db()
    assert sub.srd_edited


def test_feat_update(club, connection, admin_user):
    feat = Feat.objects.create(club=club, name="Alert", is_srd=True)
    approve(connection, admin_user, "feat_update", {"feat_id": feat.pk, "sort_order": 4})
    feat.refresh_from_db()
    assert not feat.srd_edited
    approve(connection, admin_user, "feat_update", {"feat_id": feat.pk, "name": "Alerter"})
    feat.refresh_from_db()
    assert feat.srd_edited


def test_feature_update(club, fighter, connection, admin_user):
    feature = OptionFeature.objects.create(
        club=club, character_class=fighter, name="Rage", is_srd=True
    )
    approve(
        connection,
        admin_user,
        "option_feature_update",
        {"feature_id": feature.pk, "sort_order": 40},
    )
    feature.refresh_from_db()
    assert not feature.srd_edited
    approve(
        connection,
        admin_user,
        "option_feature_update",
        {"feature_id": feature.pk, "description": "Changed"},
    )
    feature.refresh_from_db()
    assert feature.srd_edited
