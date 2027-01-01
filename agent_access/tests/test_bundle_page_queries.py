"""The bundle review page runs the same number of queries for 5 cards and for 25."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import Membership
from agent_access.change_kinds import lookups
from agent_access.change_kinds.bundle import flat_to_children, propose_bundle
from agent_access.change_kinds.option_feature import _source_text
from agent_access.change_kinds.spell import _class_names
from agent_access.change_kinds.subclass import _spell_list_text
from agent_access.tokens import create_token
from character_options.models import CharacterClass, Feat, OptionFeature, Species, Subclass
from spells.models import Spell

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2449")]


@pytest.fixture
def admin(se_club, django_user_model):
    user = django_user_model.objects.create_user("queries-admin@example.com")
    Membership.objects.create(user=user, club=se_club, is_club_admin=True, is_game_master=True)
    return user


@pytest.fixture
def conn(admin, se_club):
    return create_token(admin, se_club, "Admin agent")[0]


def _flat(club, n):
    klass = CharacterClass.objects.filter(club=club).first()
    species = list(Species.objects.filter(club=club).order_by("pk")[:n])
    assert len(species) == n
    flat = {
        "character_options": [
            {
                "kind": "character_option_update",
                "option_type": "species",
                "option_id": s.pk,
                "speed": 25,
            }
            for s in species
        ],
        "subclasses": [],
        "feats": [],
        "features": [],
        "spells": [],
    }
    for i in range(n):
        sub = Subclass.objects.create(club=club, character_class=klass, name=f"Sub {n}-{i}")
        feat = Feat.objects.create(club=club, name=f"Feat {n}-{i}", sort_order=1)
        feature = OptionFeature.objects.create(
            club=club, character_class=klass, name=f"Feature {n}-{i}", level=2
        )
        spell = Spell.objects.create(club=club, name=f"Spell {n}-{i}", level=1, edition="2024")
        flat["subclasses"].append(
            {"kind": "subclass_update", "subclass_id": sub.pk, "description": "x"}
        )
        flat["feats"].append({"kind": "feat_update", "feat_id": feat.pk, "name": f"New {n}-{i}"})
        flat["features"].append(
            {"kind": "option_feature_update", "feature_id": feature.pk, "description": "y"}
        )
        flat["spells"].append({"kind": "spell_update", "spell_id": spell.pk, "description": "z"})
    return flat


def _page_queries(conn, club, admin, client, n):
    change, _ = propose_bundle(conn, flat_to_children(_flat(club, n)))
    client.force_login(admin)
    url = reverse("agent_access:bundle_detail", args=[club.slug, change.pk])
    client.get(url)
    with CaptureQueriesContext(connection) as ctx:
        response = client.get(url)
    assert response.status_code == 200
    return len(ctx)


def test_page_query_count_does_not_grow_with_cards(conn, se_club, admin, client):
    small = _page_queries(conn, se_club, admin, client, 1)
    full = _page_queries(conn, se_club, admin, client, 5)
    assert small == full


def test_helpers_give_the_same_text_with_and_without_loaded_rows(se_club):
    klass = CharacterClass.objects.filter(club=se_club).first()
    spell = Spell.objects.create(club=se_club, name="Probe", level=1, edition="2024")
    state = {"source_type": "classes", "source_id": klass.pk}
    plain = (
        _spell_list_text(se_club, klass.pk),
        _spell_list_text(se_club, 0),
        _source_text(state),
        _class_names([klass.pk, 0]),
    )
    with lookups.page_build():
        lookups.load(CharacterClass, [klass.pk, 0], se_club)
        lookups.load(CharacterClass, [klass.pk, 0])
        lookups.load(Spell, [spell.pk], se_club)
        loaded = (
            _spell_list_text(se_club, klass.pk),
            _spell_list_text(se_club, 0),
            _source_text(state),
            _class_names([klass.pk, 0]),
        )
    assert loaded == plain


def test_loaded_missing_row_runs_no_query(se_club):
    with lookups.page_build():
        lookups.load(CharacterClass, [999999], se_club)
        with CaptureQueriesContext(connection) as ctx:
            assert lookups.get(CharacterClass, 999999, se_club) is None
    assert len(ctx) == 0
