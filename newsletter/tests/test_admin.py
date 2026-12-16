"""Admin tests for newsletter issues: view-only, drafts can be deleted.

Publishing freezes content and can send email (U301, U306), so the admin
must not edit an issue. A site admin can delete a draft issue but not a
published one.
"""

import pytest
from django.urls import reverse
from django.utils import timezone

from newsletter.models import NewsletterIssue


@pytest.mark.django_db
@pytest.mark.story("U301")
def test_changelist_loads(site_admin, login, nl_session, nl_club):
    """Changelist loads and shows the session title."""
    client = login(site_admin)
    NewsletterIssue.objects.create(
        club=nl_club,
        session=nl_session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )
    url = reverse("admin:newsletter_newsletterissue_changelist")
    response = client.get(url)
    assert response.status_code == 200
    assert nl_session.title.encode() in response.content


@pytest.mark.django_db
@pytest.mark.story("U301")
def test_change_form_is_read_only(site_admin, login, nl_session, nl_club):
    """Change form loads (200) but a POST cannot change status (403)."""
    client = login(site_admin)
    draft = NewsletterIssue.objects.create(
        club=nl_club,
        session=nl_session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )
    published = NewsletterIssue.objects.create(
        club=nl_club,
        session=nl_session,
        kind=NewsletterIssue.Kind.PRE,
        status=NewsletterIssue.Status.PUBLISHED,
        published_at=timezone.now(),
    )
    for issue in (draft, published):
        url = reverse("admin:newsletter_newsletterissue_change", args=[issue.pk])
        assert client.get(url).status_code == 200

    response = client.post(
        reverse("admin:newsletter_newsletterissue_change", args=[draft.pk]),
        {"status": NewsletterIssue.Status.PUBLISHED},
    )
    assert response.status_code == 403
    draft.refresh_from_db()
    assert draft.status == NewsletterIssue.Status.DRAFT


@pytest.mark.django_db
@pytest.mark.story("U301")
def test_add_url_is_forbidden(site_admin, login):
    """Add URL returns 403."""
    client = login(site_admin)
    url = reverse("admin:newsletter_newsletterissue_add")
    assert client.get(url).status_code == 403


@pytest.mark.django_db
@pytest.mark.story("U301")
def test_draft_can_be_deleted(site_admin, login, nl_session, nl_club):
    """Draft: GET delete URL is 200. POST {"post": "yes"} deletes it."""
    client = login(site_admin)
    draft = NewsletterIssue.objects.create(
        club=nl_club,
        session=nl_session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )
    url = reverse("admin:newsletter_newsletterissue_delete", args=[draft.pk])
    assert client.get(url).status_code == 200
    response = client.post(url, {"post": "yes"})
    assert response.status_code == 302
    assert not NewsletterIssue.objects.filter(pk=draft.pk).exists()


@pytest.mark.django_db
@pytest.mark.story("U301")
def test_published_cannot_be_deleted(site_admin, login, nl_session, nl_club):
    """Published: GET delete URL is 403. The row stays."""
    client = login(site_admin)
    published = NewsletterIssue.objects.create(
        club=nl_club,
        session=nl_session,
        kind=NewsletterIssue.Kind.PRE,
        status=NewsletterIssue.Status.PUBLISHED,
        published_at=timezone.now(),
    )
    url = reverse("admin:newsletter_newsletterissue_delete", args=[published.pk])
    assert client.get(url).status_code == 403
    assert NewsletterIssue.objects.filter(pk=published.pk).exists()


@pytest.mark.django_db
@pytest.mark.story("U301")
def test_bulk_delete_forbidden_when_one_is_published(site_admin, login, nl_session, nl_club):
    """Bulk delete of a draft and a published issue returns 403; both rows stay."""
    client = login(site_admin)
    draft = NewsletterIssue.objects.create(
        club=nl_club,
        session=nl_session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.DRAFT,
    )
    published = NewsletterIssue.objects.create(
        club=nl_club,
        session=nl_session,
        kind=NewsletterIssue.Kind.PRE,
        status=NewsletterIssue.Status.PUBLISHED,
        published_at=timezone.now(),
    )
    url = reverse("admin:newsletter_newsletterissue_changelist")
    response = client.post(
        url,
        {
            "action": "delete_selected",
            "_selected_action": [draft.pk, published.pk],
            "post": "yes",
        },
    )
    assert response.status_code == 403
    assert NewsletterIssue.objects.filter(pk=draft.pk).exists()
    assert NewsletterIssue.objects.filter(pk=published.pk).exists()
