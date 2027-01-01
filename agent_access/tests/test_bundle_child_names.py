"""Bundle cards, diffs and summaries show the real name of an update's target."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from agent_access.change_kinds.bundle import _child_name, diff, flat_to_children, propose_bundle
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, undo
from agent_access.summary import change_summary
from agent_access.tokens import create_token
from character_options.models import (
    Background,
    CharacterClass,
    Feat,
    OptionFeature,
    Species,
    Subclass,
)
from goals.models import ClubGoal
from items.models import Enchantment
from spells.models import Spell

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2447")]


@pytest.fixture
def admin(se_club, django_user_model):
    user = django_user_model.objects.create_user("names-admin@example.com")
    Membership.objects.create(user=user, club=se_club, is_club_admin=True, is_game_master=True)
    return user


@pytest.fixture
def conn(admin, se_club):
    return create_token(admin, se_club, "Admin agent")[0]


def _propose(conn, **flat):
    change, _ = propose_bundle(conn, flat_to_children(flat))
    return change


def _targets(club):
    klass = CharacterClass.objects.filter(club=club).first() or CharacterClass.objects.create(
        club=club, name="Base"
    )
    return {
        "species": Species.objects.filter(club=club).first(),
        "bg": Background.objects.filter(club=club).first(),
        "sub": Subclass.objects.create(club=club, character_class=klass, name="Old Sub"),
        "feat": Feat.objects.create(club=club, name="Old Feat", sort_order=1),
        "feature": OptionFeature.objects.create(
            club=club, character_class=klass, name="Old Feature", level=2
        ),
        "spell": Spell.objects.create(club=club, name="Old Spell", level=1, edition="2024"),
        "goal": ClubGoal.objects.create(club=club, name="Old hall", coins_needed=100),
        "ench": Enchantment.objects.create(club=club, name_pattern="{base} of Old"),
    }


def _flat(t):
    return dict(
        character_options=[
            {
                "kind": "character_option_update",
                "option_type": "species",
                "option_id": t["species"].pk,
                "speed": 25,
            },
            {
                "kind": "character_option_update",
                "option_type": "backgrounds",
                "option_id": t["bg"].pk,
                "name": "Renamed bg",
            },
        ],
        subclasses=[{"kind": "subclass_update", "subclass_id": t["sub"].pk, "description": "x"}],
        feats=[{"kind": "feat_update", "feat_id": t["feat"].pk, "name": "New Feat"}],
        features=[
            {"kind": "option_feature_update", "feature_id": t["feature"].pk, "description": "y"}
        ],
        spells=[{"kind": "spell_update", "spell_id": t["spell"].pk, "description": "z"}],
        goals=[{"kind": "goal_update", "goal_id": t["goal"].pk, "coins_needed": 200}],
        enchantment_updates=[{"temp_id": "$ench1", "enchantment_id": t["ench"].pk, "flat_cp": 5}],
    )


def test_every_child_shows_its_real_name(conn, se_club):
    t = _targets(se_club)
    change = _propose(conn, **_flat(t))
    names = {c.temp_id: _child_name(c) for c in change.children.all()}
    assert names["$option1"] == t["species"].name
    assert names["$option2"] == f"{t['bg'].name} -> Renamed bg"
    assert names["$subclass1"] == "Old Sub"
    assert names["$feat1"] == "Old Feat -> New Feat"
    assert names["$feature1"] == "Old Feature"
    assert names["$spell1"] == "Old Spell"
    assert names["$goal1"] == "Old hall"
    assert names["$ench1"] == "{base} of Old"
    assert not any(n.startswith("$") for n in names.values())


def test_page_heads_cards_with_names_and_bundle_name(conn, se_club, admin, client):
    t = _targets(se_club)
    change, _ = propose_bundle(conn, flat_to_children(_flat(t)), name="Spring tidy-up")
    client.force_login(admin)
    url = reverse("agent_access:bundle_detail", args=[se_club.slug, change.pk])
    html = client.get(url).content.decode()
    assert "Spring tidy-up" in html
    assert f"{t['bg'].name} -&gt; Renamed bg" in html
    assert "Old hall" in html
    assert "Name:</strong> $" not in html


def test_bundle_diff_shows_names(conn, se_club):
    t = _targets(se_club)
    change = _propose(conn, **_flat(t))
    text = " ".join(r.after for r in diff(change))
    assert "Old hall" in text
    assert "$goal1 (" not in text


def test_goal_update_child_approves_and_undoes(conn, se_club, admin):
    t = _targets(se_club)
    change = _propose(conn, goals=_flat(t)["goals"])
    assert change.children.get(temp_id="$goal1").before["fields"]["name"] == "Old hall"
    approve(change, admin)
    t["goal"].refresh_from_db()
    assert t["goal"].coins_needed == 200
    undo(change, admin)
    t["goal"].refresh_from_db()
    assert t["goal"].coins_needed == 100


def test_single_updates_list_their_target_names(se_club):
    species = Species.objects.filter(club=se_club).order_by("pk")[:2]
    names = []
    for row in species:
        change = ProposedChange(
            club=se_club,
            kind="character_option_update",
            payload={"option_type": "species", "option_id": row.pk, "speed": 25},
            before={"name": row.name},
        )
        names.append(change_summary(change))
    assert names == [row.name for row in species]
    assert len(set(names)) == 2
