"""A pending update whose target was deleted says so on the bundle page."""

import pytest
from django.urls import reverse

from agent_access.change_kinds.bundle import flat_to_children, propose_bundle
from agent_access.models import ProposedChange
from agent_access.tests.test_bundle_child_names import _flat, _targets, admin, conn  # noqa: F401
from agent_access.views.bundles import _child_cards

pytestmark = [pytest.mark.django_db, pytest.mark.story("STORY")]

MESSAGE = "This change cannot be approved"


def test_deleted_target_gives_plain_message(conn, se_club, admin, client):  # noqa: F811
    t = _targets(se_club)
    change, _ = propose_bundle(conn, flat_to_children(_flat(t)))
    t["feat"].delete()
    client.force_login(admin)
    response = client.get(reverse("agent_access:bundle_detail", args=[se_club.slug, change.pk]))
    assert response.status_code == 200
    html = response.content.decode()
    assert html.count(MESSAGE) == 1
    assert "Old Feat" in html
    missing = [c for c in _child_cards(change, se_club) if c["target_missing"]]
    assert [c["child"].kind for c in missing] == ["feat_update"]
    assert "Approve this" in html


def test_message_not_shown_once_decided(conn, se_club, admin, client):  # noqa: F811
    t = _targets(se_club)
    change, _ = propose_bundle(conn, flat_to_children(_flat(t)))
    t["feat"].delete()
    ProposedChange.objects.filter(parent=change).update(status=ProposedChange.Status.REJECTED)
    client.force_login(admin)
    response = client.get(reverse("agent_access:bundle_detail", args=[se_club.slug, change.pk]))
    assert response.status_code == 200
    assert MESSAGE not in response.content.decode()
