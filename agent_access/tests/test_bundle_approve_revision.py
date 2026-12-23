"""Bundle approve refuses a bundle that changed since it was shown (U954)."""

import pytest
from django.urls import reverse

from agent_access.change_kinds import ChangeStale
from agent_access.change_kinds.bundle import approve_child, propose_bundle
from agent_access.models import ProposedChange
from agent_access.services.pending_update import update_pending
from agent_access.tests.test_bundle_goals import _children as goal_children

pytestmark = [pytest.mark.django_db, pytest.mark.story("U954")]

STALE = "This bundle changed after you opened it. Check the new content, then approve again."


def _item(temp_id, name):
    return {"temp_id": temp_id, "kind": "item_create", "payload": {"name": name, "value_cp": 10}}


@pytest.fixture
def bundle(gm_connection):
    conn, _ = gm_connection
    parent, _ = propose_bundle(conn, [_item("$a", "Alpha Rope"), _item("$b", "Beta Rope")])
    return parent


def _child(parent, name):
    return next(c for c in parent.children.all() if c.payload["name"] == name)


def _change_child_a(gm_connection, parent):
    update_pending(
        gm_connection[0],
        parent.pk,
        {"children": [_item("$a", "Alpha Rope Two"), _item("$b", "Beta Rope")]},
    )


def _approve_url(club, parent):
    return reverse("agent_access:bundle_approve", args=[club.slug, parent.pk])


def _child_url(club, parent, child):
    return reverse("agent_access:bundle_child_approve", args=[club.slug, parent.pk, child.pk])


def _statuses(parent):
    return {c.status for c in ProposedChange.objects.filter(parent=parent)}


def test_page_posts_current_revisions(bundle, club, club_admin, login):
    client = login(club_admin)
    body = client.get(reverse("agent_access:bundle_detail", args=[club.slug, bundle.pk]))
    html = body.content.decode()
    assert f'name="revision" value="{bundle.revision}"' in html
    assert f'name="bundle_revision" value="{bundle.revision}"' in html
    for child in bundle.children.all():
        assert f'name="revision" value="{child.revision}"' in html


def test_bundle_approve_stale_after_update(bundle, club, club_admin, login, gm_connection):
    client = login(club_admin)
    old = bundle.revision
    _change_child_a(gm_connection, bundle)
    response = client.post(_approve_url(club, bundle), {"revision": old}, follow=True)
    assert STALE in response.content.decode()
    assert "Alpha Rope Two" in response.content.decode()
    bundle.refresh_from_db()
    assert bundle.revision != old
    assert bundle.status == ProposedChange.Status.PENDING
    assert _statuses(bundle) == {ProposedChange.Status.PENDING}


def test_child_approve_stale_after_update(bundle, club, club_admin, login, gm_connection):
    client = login(club_admin)
    child = _child(bundle, "Alpha Rope")
    old_child, old_parent = child.revision, bundle.revision
    _change_child_a(gm_connection, bundle)
    response = client.post(
        _child_url(club, bundle, child),
        {"revision": old_child, "bundle_revision": old_parent},
        follow=True,
    )
    assert STALE in response.content.decode()
    child.refresh_from_db()
    assert child.status == ProposedChange.Status.PENDING


def test_child_approve_stale_parent_revision_only(bundle, club, club_admin, login, gm_connection):
    client = login(club_admin)
    other = _child(bundle, "Beta Rope")
    old_parent = bundle.revision
    _change_child_a(gm_connection, bundle)
    other.refresh_from_db()
    response = client.post(
        _child_url(club, bundle, other),
        {"revision": other.revision, "bundle_revision": old_parent},
        follow=True,
    )
    assert STALE in response.content.decode()
    other.refresh_from_db()
    assert other.status == ProposedChange.Status.PENDING


def test_goal_child_refuses_when_held_sibling_changed(gm_connection, club, club_admin, login):
    conn, _ = gm_connection
    parent, _ = propose_bundle(conn, goal_children())
    goal = parent.children.get(kind="goal_create")
    old_goal, old_parent = goal.revision, parent.revision
    children = goal_children()
    for c in children:
        if c["temp_id"] == "$quest":
            c["payload"] = {**c["payload"], "name": "Fetch more herbs"}
    update_pending(conn, parent.pk, {"children": children})
    goal.refresh_from_db()
    assert goal.revision == old_goal
    client = login(club_admin)
    response = client.post(
        _child_url(club, parent, goal),
        {"revision": old_goal, "bundle_revision": old_parent},
        follow=True,
    )
    assert STALE in response.content.decode()
    goal.refresh_from_db()
    assert goal.status == ProposedChange.Status.PENDING


def test_missing_revision_approves_nothing(bundle, club, club_admin, login):
    client = login(club_admin)
    child = _child(bundle, "Alpha Rope")
    client.post(_approve_url(club, bundle), {})
    client.post(_child_url(club, bundle, child), {})
    client.post(_child_url(club, bundle, child), {"revision": child.revision})
    assert _statuses(bundle) == {ProposedChange.Status.PENDING}
    bundle.refresh_from_db()
    assert bundle.status == ProposedChange.Status.PENDING


def test_current_revisions_approve(bundle, club, club_admin, login):
    client = login(club_admin)
    child = _child(bundle, "Alpha Rope")
    client.post(
        _child_url(club, bundle, child),
        {"revision": child.revision, "bundle_revision": bundle.revision},
    )
    child.refresh_from_db()
    assert child.status == ProposedChange.Status.APPROVED
    client.post(_approve_url(club, bundle), {"revision": bundle.revision})
    bundle.refresh_from_db()
    assert bundle.status == ProposedChange.Status.APPROVED


def test_service_approve_child_checks_both_revisions(bundle, club_admin):
    child = _child(bundle, "Alpha Rope")
    with pytest.raises(ChangeStale):
        approve_child(child, club_admin, expected_revision=child.revision + 1)
    with pytest.raises(ChangeStale):
        approve_child(child, club_admin, expected_parent_revision=bundle.revision + 1)
    approve_child(child, club_admin)
    child.refresh_from_db()
    assert child.status == ProposedChange.Status.APPROVED
