import pytest
from django.template import Context, Template
from django.urls import reverse

from mail.models import EmailMessage
from newsletter.access import get_or_create_draft

pytestmark = pytest.mark.django_db


def _kwargs(name, nl_club, issue, nl_session):
    if name == "newsletter:archive":
        return {"club_slug": nl_club.slug}
    if name in ("newsletter:pre_edit", "newsletter:post_edit"):
        return {"club_slug": nl_club.slug, "session_pk": nl_session.pk}
    if isinstance(issue, int):
        return {"club_slug": nl_club.slug, "pk": issue}
    return {"club_slug": nl_club.slug, "pk": issue.pk}


def test_publish_email_checkbox_default_off(client, nl_session, nl_gm, nl_club):
    """Test that the email checkbox is unchecked by default."""
    # Create a draft issue
    issue, _ = get_or_create_draft(nl_session, "post")

    # Render the GM bar partial with club context
    template = Template('{% include "newsletter/_gm_bar.html" %}')
    html = template.render(Context({"issue": issue, "club": nl_club}))

    # Check that the checkbox is not checked (not checked="checked" or checked attr)
    assert 'checked="' not in html and "checked '" not in html and "checked>" not in html
    # The checkbox should exist but be unchecked
    assert 'name="email_issue"' in html
    assert 'value="on"' in html


def test_publish_second_publish_no_op(client, nl_session, nl_gm, nl_member, nl_club):
    """Test that second publish is a no-op and doesn't queue emails again."""
    # Create a draft issue (don't freeze it - let the view do it)
    issue, _ = get_or_create_draft(nl_session, "post")

    # Login as GM
    client.force_login(nl_gm.user)

    # First publish with email
    response1 = client.post(
        reverse(
            "newsletter:publish",
            kwargs=_kwargs("newsletter:publish", nl_club, issue, nl_session),
        ),
        data={"email_issue": "on"},
    )
    assert response1.status_code == 302

    # Check emailed_at is set
    issue.refresh_from_db()
    assert issue.emailed_at is not None
    first_emailed_at = issue.emailed_at

    # Count emails after first publish
    email_count_1 = EmailMessage.objects.filter(kind="newsletter").count()
    assert email_count_1 > 0

    # Second publish with email
    response2 = client.post(
        reverse(
            "newsletter:publish",
            kwargs=_kwargs("newsletter:publish", nl_club, issue, nl_session),
        ),
        data={"email_issue": "on"},
    )
    assert response2.status_code == 302

    # emailed_at should not change
    issue.refresh_from_db()
    assert issue.emailed_at == first_emailed_at

    # No new emails should be queued
    email_count_2 = EmailMessage.objects.filter(kind="newsletter").count()
    assert email_count_2 == email_count_1


def test_publish_without_email_then_with_email_is_noop(
    client, nl_session, nl_gm, nl_member, nl_club
):
    """Test that second publish is a no-op even if first publish had no email."""
    # Create a draft issue
    issue, _ = get_or_create_draft(nl_session, "post")

    # Login as GM
    client.force_login(nl_gm.user)

    # First publish WITHOUT email
    response1 = client.post(
        reverse(
            "newsletter:publish",
            kwargs=_kwargs("newsletter:publish", nl_club, issue, nl_session),
        ),
        data={},  # No email_issue
    )
    assert response1.status_code == 302

    # emailed_at should be None
    issue.refresh_from_db()
    assert issue.emailed_at is None

    # No emails queued
    assert EmailMessage.objects.filter(kind="newsletter").count() == 0

    # Second publish WITH email - should be a no-op since already published
    response2 = client.post(
        reverse(
            "newsletter:publish",
            kwargs=_kwargs("newsletter:publish", nl_club, issue, nl_session),
        ),
        data={"email_issue": "on"},
    )
    assert response2.status_code == 302

    # emailed_at should still be None (no-op)
    issue.refresh_from_db()
    assert issue.emailed_at is None

    # No emails should be queued
    assert EmailMessage.objects.filter(kind="newsletter").count() == 0
