import pytest
from django.test import Client
from django.urls import reverse

from mail.models import EmailMessage
from newsletter.access import get_or_create_draft
from newsletter.document import freeze

pytestmark = pytest.mark.django_db

def _kwargs(name, nl_club, issue, nl_session):
    if name == "newsletter:archive":
        return {"club_slug": nl_club.slug}
    if name in ("newsletter:pre_edit", "newsletter:post_edit"):
        return {"club_slug": nl_club.slug, "session_pk": nl_session.pk}
    if isinstance(issue, int):
        return {"club_slug": nl_club.slug, "pk": issue}
    return {"club_slug": nl_club.slug, "pk": issue.pk}


def test_correct_does_not_send_email(client, nl_session, nl_gm, nl_member, nl_club):
    """Test that correcting a published issue does not queue emails."""
    # Create and publish a post issue
    issue, _ = get_or_create_draft(nl_session, "post")
    freeze(issue, nl_gm.user)
    
    # Verify no emails queued yet
    assert EmailMessage.objects.filter(kind="newsletter").count() == 0
    
    # Login as GM
    client.force_login(nl_gm.user)
    
    # POST to correct
    response = client.post(
        reverse(
            "newsletter:correct",
            kwargs=_kwargs("newsletter:correct", nl_club, issue, nl_session),
        ),
        data={"recap": "Updated recap", "custom_lines": "New custom line"},
    )
    
    # Should redirect
    assert response.status_code == 302
    
    # No emails should be queued
    assert EmailMessage.objects.filter(kind="newsletter").count() == 0
    
    # published_at should not change
    issue.refresh_from_db()
    assert issue.published_at is not None
    original_published_at = issue.published_at
    
    # Make another correction
    response2 = client.post(
        reverse(
            "newsletter:correct",
            kwargs=_kwargs("newsletter:correct", nl_club, issue, nl_session),
        ),
        data={"recap": "Another recap", "custom_lines": ""},
    )
    assert response2.status_code == 302
    
    issue.refresh_from_db()
    assert issue.published_at == original_published_at
