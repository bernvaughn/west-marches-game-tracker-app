"""Approve refuses a proposal that changed since it was shown (U954)."""

import pytest
from django.test import RequestFactory
from django.urls import reverse

from agent_access.change_kinds import _KINDS, ChangeStale
from agent_access.models import ProposedChange, TokenAuditLog
from agent_access.services.changes import approve
from agent_access.tests.test_changes_views import FakeKind
from agent_access.views.revision import posted_revision

pytestmark = [pytest.mark.django_db, pytest.mark.story("U954")]

STALE = "This proposal changed after you opened it"


@pytest.fixture
def make_fake_change(club, gm_connection, monkeypatch):
    monkeypatch.setitem(_KINDS, "fake", FakeKind)

    def _make():
        conn, _ = gm_connection
        return ProposedChange.objects.create(
            club=club,
            connection=conn,
            kind="fake",
            payload={"name": "Test Shop", "description": ""},
        )

    return _make


def _bump(change):
    ProposedChange.objects.filter(pk=change.pk).update(revision=change.revision + 1)
    change.refresh_from_db()


def test_service_stale_revision_applies_nothing(club_admin, make_fake_change):
    change = make_fake_change()
    with pytest.raises(ChangeStale):
        approve(change, club_admin, expected_revision=change.revision + 1)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert not change.applied
    assert not TokenAuditLog.objects.filter(
        connection=change.connection, action=TokenAuditLog.Action.APPROVE
    ).exists()


def test_service_none_skips_check(club_admin, make_fake_change):
    change = make_fake_change()
    _bump(change)
    approve(change, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


def test_service_equal_revision_approves(club_admin, make_fake_change):
    change = make_fake_change()
    approve(change, club_admin, expected_revision=change.revision)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


@pytest.mark.parametrize(
    ("posted", "expected"),
    [(None, -1), ("", -1), ("abc", -1), ("-3", -1), ("4", 4), ("0", 0)],
)
def test_posted_revision(posted, expected):
    data = {} if posted is None else {"revision": posted}
    request = RequestFactory().post("/", data)
    assert posted_revision(request) == expected


def test_detail_page_posts_revision_in_each_form(club_admin, club, login, make_fake_change):
    change = make_fake_change()
    client = login(club_admin)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    body = client.get(url).content.decode()
    assert f'name="revision" value="{change.revision}"' in body


def test_stale_post_approves_nothing_and_shows_new_content(
    club_admin, club, login, make_fake_change
):
    change = make_fake_change()
    client = login(club_admin)
    old = change.revision
    _bump(change)
    url = reverse("agent_access:change_approve", args=[club.slug, change.pk])
    response = client.post(url, {"revision": old}, follow=True)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    body = response.content.decode()
    assert STALE in body
    assert f'name="revision" value="{change.revision}"' in body


def test_stale_post_with_edits_stores_no_edit(club_admin, club, login, make_fake_change):
    change = make_fake_change()
    client = login(club_admin)
    old = change.revision
    _bump(change)
    url = reverse("agent_access:change_approve", args=[club.slug, change.pk])
    client.post(url, {"revision": old, "field_name": "Typed"})
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert change.edited_payload is None


def test_post_without_revision_approves_nothing(club_admin, club, login, make_fake_change):
    change = make_fake_change()
    client = login(club_admin)
    url = reverse("agent_access:change_approve", args=[club.slug, change.pk])
    response = client.post(url, follow=True)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert STALE in response.content.decode()


def test_current_revision_approves(club_admin, club, login, make_fake_change):
    change = make_fake_change()
    client = login(club_admin)
    url = reverse("agent_access:change_approve", args=[club.slug, change.pk])
    client.post(url, {"revision": change.revision})
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
