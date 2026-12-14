"""Tests for the newsletter email preference and unsubscribe (U307).

Covers the newsletter switch on the email preferences page, the stored
preference, wants(), the one-click unsubscribe link, and the feature gates.
"""

import pytest
from django.urls import reverse

from accounts.features import set_feature
from mail.models import EmailMessage, EmailPreference
from mail.preferences import unsubscribe_link, wants
from newsletter.document import freeze
from newsletter.email import send_newsletter_email
from newsletter.models import NewsletterIssue

pytestmark = [pytest.mark.django_db, pytest.mark.story("U307")]


def pref_url(club):
    return reverse("mail:preferences", kwargs={"club_slug": club.slug})


# ---------------------------------------------------------------------------
# Switch rendering and default
# ---------------------------------------------------------------------------


class TestNewsletterSwitch:
    def test_switch_shows_on_for_new_member(self, client, nl_member):
        """A new member sees the Newsletter switch, default on."""
        client.force_login(nl_member.user)
        response = client.get(pref_url(nl_member.club))
        assert response.status_code == 200
        content = response.content.decode()
        assert "Newsletter" in content
        assert "Receive newsletter issues" in content
        # Default on: 'On' badge and a 'Turn off' button
        assert "Turn off" in content
        assert 'name="kind" value="newsletter"' in content

    def test_wants_default_true(self, nl_member):
        """With no stored row, newsletter wants() is True (default on)."""
        assert wants(nl_member, "newsletter") is True

    def test_turning_off_stores_enabled_false(self, client, nl_member):
        """POSTing the switch off stores enabled=False and wants() is False."""
        client.force_login(nl_member.user)
        url = pref_url(nl_member.club)
        response = client.post(url, {"kind": "newsletter"})
        assert response.status_code == 302

        pref = EmailPreference.objects.get(membership=nl_member, kind="newsletter")
        assert pref.enabled is False
        assert wants(nl_member, "newsletter") is False

    def test_turning_on_again(self, client, nl_member):
        """A disabled switch can be turned back on."""
        EmailPreference.objects.create(membership=nl_member, kind="newsletter", enabled=False)
        assert wants(nl_member, "newsletter") is False

        client.force_login(nl_member.user)
        url = pref_url(nl_member.club)
        client.post(url, {"kind": "newsletter", "enabled": "on"})

        pref = EmailPreference.objects.get(membership=nl_member, kind="newsletter")
        assert pref.enabled is True
        assert wants(nl_member, "newsletter") is True


# ---------------------------------------------------------------------------
# One-click unsubscribe
# ---------------------------------------------------------------------------


class TestNewsletterUnsubscribe:
    def test_unsubscribe_link_uses_newsletter_kind(self, nl_member):
        """The unsubscribe link carries the newsletter preference kind."""
        url = unsubscribe_link(nl_member.user, nl_member.club, "newsletter")
        assert "/mail/unsubscribe/" in url

    def test_one_click_unsubscribe_confirms_and_disables(self, client, nl_member):
        """Following the link signed out shows the confirm page; POST opts out."""
        url = unsubscribe_link(nl_member.user, nl_member.club, "newsletter")
        token = url.split("/mail/unsubscribe/")[1].rstrip("/")

        # Signed-out confirm page
        response = client.get(reverse("mail_public:unsubscribe", kwargs={"token": token}))
        assert response.status_code == 200
        content = response.content.decode()
        assert "Unsubscribe from newsletter emails?" in content
        assert "Yes, unsubscribe" in content

        # POST opts out
        response = client.post(reverse("mail_public:unsubscribe", kwargs={"token": token}))
        assert response.status_code == 200
        content = response.content.decode()
        assert "Unsubscribed" in content
        assert "newsletter emails" in content

        pref = EmailPreference.objects.get(membership=nl_member, kind="newsletter")
        assert pref.enabled is False


# ---------------------------------------------------------------------------
# Feature gates
# ---------------------------------------------------------------------------


class TestNewsletterFeatureGate:
    def test_switch_hidden_when_newsletter_off(self, client, nl_member):
        """The Newsletter toggle is hidden when the newsletter feature is off."""
        set_feature(nl_member.club, "newsletter", False)
        client.force_login(nl_member.user)
        response = client.get(pref_url(nl_member.club))
        assert response.status_code == 200
        content = response.content.decode()
        assert "Receive newsletter issues" not in content
        assert 'name="kind" value="newsletter"' not in content

    def test_switch_hidden_when_sessions_off(self, client, nl_member):
        """The Newsletter toggle is hidden when the sessions feature is off."""
        set_feature(nl_member.club, "sessions", False)
        client.force_login(nl_member.user)
        response = client.get(pref_url(nl_member.club))
        assert response.status_code == 200
        content = response.content.decode()
        assert "Receive newsletter issues" not in content
        assert 'name="kind" value="newsletter"' not in content

    def test_post_ignored_when_newsletter_off(self, client, nl_member):
        """A direct preferences POST for newsletter is ignored when off."""
        set_feature(nl_member.club, "newsletter", False)
        client.force_login(nl_member.user)
        client.post(pref_url(nl_member.club), {"kind": "newsletter"})
        assert wants(nl_member, "newsletter") is True
        assert EmailPreference.objects.filter(membership=nl_member, kind="newsletter").count() == 0

    def test_post_ignored_when_sessions_off(self, client, nl_member):
        """A direct preferences POST for newsletter is ignored when sessions off."""
        set_feature(nl_member.club, "sessions", False)
        client.force_login(nl_member.user)
        client.post(pref_url(nl_member.club), {"kind": "newsletter"})
        assert wants(nl_member, "newsletter") is True
        assert EmailPreference.objects.filter(membership=nl_member, kind="newsletter").count() == 0


# ---------------------------------------------------------------------------
# Delivery at publish
# ---------------------------------------------------------------------------


class TestNewsletterDelivery:
    def test_publish_queues_email_only_for_enabled_members(
        self, client, nl_member, nl_gm, nl_draft
    ):
        """Publishing queues email for enabled members, skips opted-out members."""
        # The member opts out of newsletter mail
        EmailPreference.objects.create(membership=nl_member, kind="newsletter", enabled=False)
        assert wants(nl_member, "newsletter") is False

        # The GM stays on the default (on)
        assert wants(nl_gm, "newsletter") is True

        issue = nl_draft
        freeze(issue, nl_gm.user)
        assert issue.status == NewsletterIssue.Status.PUBLISHED

        sent = send_newsletter_email(issue)
        assert sent == 1

        assert EmailMessage.objects.filter(
            kind=EmailMessage.Kind.NEWSLETTER, to_address=nl_gm.user.email
        ).exists()
        assert not EmailMessage.objects.filter(
            kind=EmailMessage.Kind.NEWSLETTER, to_address=nl_member.user.email
        ).exists()
