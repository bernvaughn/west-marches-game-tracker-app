"""Bundle cards with no special preview show the changed before and after rows."""

from dataclasses import replace

import pytest
from django.urls import reverse

from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.bundle import CHILD_KINDS, flat_to_children, propose_bundle
from agent_access.previews import PREVIEWS
from agent_access.services.changes import approve, reject, undo
from agent_access.tests.test_bundle_child_names import _flat, _targets, admin, conn  # noqa: F401
from agent_access.tests.test_bundle_species_features import bundle_payload
from agent_access.views import bundles as bundle_views
from agent_access.views.bundles import _child_cards

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2449")]

SAMPLES = {
    "tag_create": {"new_tags": [{"name": "Brand new tag"}]},
    "goal_create": {
        "goals": [{"kind": "goal_create", "name": "New hall", "coins_needed": 50}],
    },
    "spell_create": {
        "spells": [{"kind": "spell_create", "name": "New Spell", "level": 1, "edition": "2024"}],
    },
    "feat_create": {"feats": [{"kind": "feat_create", "name": "Brand New Feat"}]},
    "character_option_create": {
        "character_options": [
            {"kind": "character_option_create", "option_type": "species", "name": "Cliff Elf"}
        ]
    },
    "option_feature_create": bundle_payload("species", "Cliff Elf"),
}
UPDATE_KINDS = {
    "character_option_update",
    "subclass_update",
    "feat_update",
    "option_feature_update",
    "spell_update",
    "goal_update",
}


def _rows(change, club):
    return {c["child"].kind: c["rows"] for c in _child_cards(change, club) if c["rows"]}


def test_every_kind_has_a_preview_or_a_sample():
    missing = set(CHILD_KINDS) - set(PREVIEWS) - set(SAMPLES) - UPDATE_KINDS
    assert not missing, f"Add a preview or a SAMPLES entry for {sorted(missing)}"


@pytest.mark.parametrize("kind", sorted(SAMPLES))
def test_sample_gives_changed_rows(conn, se_club, kind):  # noqa: F811
    change, _ = propose_bundle(conn, flat_to_children(SAMPLES[kind]))
    assert kind in _rows(change, se_club)
    for card in _child_cards(change, se_club):
        assert all(r.before != r.after for r in card["rows"])


def test_feature_source_row_shows_sibling_name(conn, se_club):  # noqa: F811
    change, _ = propose_bundle(conn, flat_to_children(SAMPLES["option_feature_create"]))
    cards = [c for c in _child_cards(change, se_club) if c["child"].kind == "option_feature_create"]
    sources = [r.after for c in cards for r in c["rows"] if r.label == "Source"]
    assert sources and all("Cliff Elf" in s and "$x" not in s for s in sources)


def _patch_diff(monkeypatch, func):
    monkeypatch.setattr(bundle_views, "get_kind", lambda name: replace(get_kind(name), diff=func))


def _page(client, admin, club, change):  # noqa: F811
    client.force_login(admin)
    url = reverse("agent_access:bundle_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 200
    return response.content.decode()


def _check_values(html):
    for value in ("25 ft", "New Feat", "200"):
        assert value in html
    assert "The details of this change cannot be shown." not in html


def test_page_and_states_show_values(conn, se_club, admin, client):  # noqa: F811
    t = _targets(se_club)
    change, _ = propose_bundle(conn, flat_to_children(_flat(t)))
    _check_values(_page(client, admin, se_club, change))
    approve(change, admin)
    _check_values(_page(client, admin, se_club, change))
    undo(change, admin)
    _check_values(_page(client, admin, se_club, change))


def test_rejected_bundle_shows_values(conn, se_club, admin, client):  # noqa: F811
    t = _targets(se_club)
    change, _ = propose_bundle(conn, flat_to_children(_flat(t)))
    reject(change, admin)
    _check_values(_page(client, admin, se_club, change))


def test_failing_diff_shows_plain_message(conn, se_club, admin, client, monkeypatch):  # noqa: F811
    t = _targets(se_club)
    change, _ = propose_bundle(conn, flat_to_children({"feats": _flat(t)["feats"]}))
    _patch_diff(monkeypatch, lambda child: 1 / 0)
    html = _page(client, admin, se_club, change)
    assert "The details of this change cannot be shown." in html


def test_unchanged_only_diff_shows_plain_message(conn, se_club, admin, client, monkeypatch):  # noqa: F811
    from agent_access.change_kinds.base import DiffRow

    t = _targets(se_club)
    change, _ = propose_bundle(conn, flat_to_children({"feats": _flat(t)["feats"]}))
    _patch_diff(monkeypatch, lambda child: [DiffRow("Name", "a", "a")])
    html = _page(client, admin, se_club, change)
    assert "The details of this change cannot be shown." in html
