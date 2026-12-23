"""Bulk approve and the review inbox refuse a proposal that changed (U954)."""

import json

import pytest
from django.urls import reverse

from agent_access.models import ProposedChange
from agent_access.services.bulk import STALE_REASON, bulk_approve

pytestmark = [pytest.mark.django_db, pytest.mark.story("U954")]

STALE_TEXT = "This proposal changed after you opened it"


@pytest.fixture
def two(make_change, gm_connection):
    return [make_change(connection=gm_connection[0]) for _ in range(2)]


def _bump(change):
    ProposedChange.objects.filter(pk=change.pk).update(revision=change.revision + 1)
    change.refresh_from_db()


def _revs(changes):
    return {c.pk: c.revision for c in changes}


def _status(change):
    change.refresh_from_db()
    return change.status


def _post_bulk(client, club, changes, revs):
    return client.post(
        reverse("agent_access:change_bulk_approve", args=[club.slug]),
        {"change_ids": [str(c.pk) for c in changes], "revs": revs},
    )


def test_service_refuses_changed_row_and_approves_other(club, club_admin, two):
    first, second = two
    revisions = _revs(two)
    _bump(first)
    result = bulk_approve(club, [first.pk, second.pk], club_admin, revisions=revisions)
    assert [r.pk for r in result.approved] == [second.pk]
    assert [(r.pk, r.reason) for r in result.refused] == [(first.pk, STALE_REASON)]
    assert _status(first) == ProposedChange.Status.PENDING
    assert _status(second) == ProposedChange.Status.APPROVED


def test_service_empty_revisions_approve_nothing(club, club_admin, two):
    result = bulk_approve(club, [c.pk for c in two], club_admin, revisions={})
    assert result.approved == []
    assert {r.reason for r in result.refused} == {STALE_REASON}
    assert all(_status(c) == ProposedChange.Status.PENDING for c in two)


def test_service_no_revisions_argument_skips_check(club, club_admin, two):
    change = two[0]
    _bump(change)
    result = bulk_approve(club, [change.pk], club_admin)
    assert [r.pk for r in result.approved] == [change.pk]


def test_list_page_carries_revisions(club, club_admin_client, two):
    _bump(two[0])
    url = reverse("agent_access:changes", args=[club.slug])
    body = club_admin_client.get(url).content.decode()
    assert 'name="revs"' in body
    for change in two:
        assert f"{change.pk}:{change.revision}" in body


def test_confirm_passes_posted_pairs_and_marks_changed(club, club_admin_client, two):
    first, second = two
    revs = f"{first.pk}:{first.revision},{second.pk}:{second.revision}"
    _bump(first)
    response = club_admin_client.post(
        reverse("agent_access:change_bulk_confirm", args=[club.slug]),
        {"change_ids": [str(first.pk), str(second.pk)], "revs": revs},
    )
    body = response.content.decode()
    assert f"{first.pk}:{first.revision - 1}" in body.split('name="revs"')[1].split(">")[0]
    assert body.count("Changed since you opened the list") == 1
    assert "style=" not in body.split('name="revs"')[1].split("</ul>")[0]


def test_confirm_without_revs_marks_every_row(club, club_admin_client, two):
    response = club_admin_client.post(
        reverse("agent_access:change_bulk_confirm", args=[club.slug]),
        {"change_ids": [str(c.pk) for c in two]},
    )
    assert response.content.decode().count("Changed since you opened the list") == 2


@pytest.mark.parametrize("revs", [None, "", "garbage", "x:y"])
def test_post_without_good_revs_approves_nothing(club, club_admin_client, two, revs):
    data = {"change_ids": [str(c.pk) for c in two]}
    if revs is not None:
        data["revs"] = revs
    club_admin_client.post(reverse("agent_access:change_bulk_approve", args=[club.slug]), data)
    assert all(_status(c) == ProposedChange.Status.PENDING for c in two)


def test_post_with_one_stale_pair_approves_the_other(club, club_admin_client, two):
    first, second = two
    revs = f"{first.pk}:{first.revision},{second.pk}:{second.revision}"
    _bump(first)
    response = _post_bulk(club_admin_client, club, two, revs)
    assert response.status_code == 302
    assert _status(first) == ProposedChange.Status.PENDING
    assert _status(second) == ProposedChange.Status.APPROVED
    page = club_admin_client.get(reverse("agent_access:changes", args=[club.slug]))
    assert STALE_REASON in page.content.decode()


def _decide(client, club, change, action, revision=None, htmx=False):
    data = {"source": "proposed_changes", "item_key": str(change.pk), "action": action}
    if revision is not None:
        data["revision"] = str(revision)
    extra = {"HTTP_HX_REQUEST": "true"} if htmx else {}
    return client.post(reverse("accounts:review_inbox_decide", args=[club.slug]), data, **extra)


def test_inbox_forms_post_revision_for_approve_only(club, club_admin_client, two):
    change = two[0]
    page = club_admin_client.get(reverse("accounts:review_inbox", args=[club.slug]))
    body = page.content.decode()
    assert f'name="revision" value="{change.revision}"' in body
    preview = club_admin_client.get(
        reverse("accounts:review_inbox_preview", args=[club.slug, "proposed_changes", change.pk])
    ).content.decode()
    approve_form = preview.split('id="inbox-approve"')[1].split("</form>")[0]
    reject_form = preview.split('id="inbox-reject"')[1].split("</form>")[0]
    assert 'name="revision"' in approve_form
    assert 'name="revision"' not in reject_form


@pytest.mark.parametrize("posted", ["old", "missing"])
def test_inbox_approve_with_stale_revision_approves_nothing(club, club_admin_client, two, posted):
    change = two[0]
    revision = change.revision if posted == "old" else None
    _bump(change)
    response = _decide(club_admin_client, club, change, "approve", revision, htmx=True)
    assert STALE_TEXT in json.loads(response["HX-Trigger"])["toast"]["message"]
    assert _status(change) == ProposedChange.Status.PENDING


def test_inbox_plain_post_shows_stale_message(club, club_admin_client, two):
    change = two[0]
    response = _decide(club_admin_client, club, change, "approve", change.revision + 5)
    assert any(STALE_TEXT in str(m) for m in response.wsgi_request._messages)
    assert _status(change) == ProposedChange.Status.PENDING


def test_inbox_approve_with_current_revision_approves(club, club_admin_client, two):
    change = two[0]
    _decide(club_admin_client, club, change, "approve", change.revision)
    assert _status(change) == ProposedChange.Status.APPROVED


def test_inbox_reject_needs_no_revision(club, club_admin_client, two):
    change = two[0]
    _decide(club_admin_client, club, change, "reject")
    assert _status(change) == ProposedChange.Status.REJECTED
