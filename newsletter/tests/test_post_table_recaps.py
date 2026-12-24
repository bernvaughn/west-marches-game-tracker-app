"""The post-session newsletter shows every table's recap."""

import pytest
from django.urls import reverse

from accounts.models import Membership, User
from newsletter import post_content
from newsletter.access import get_or_create_draft
from newsletter.document import freeze
from newsletter.models import NewsletterIssue
from play_sessions.models import PlaySession, SessionTable
from play_sessions.tables import default_table

pytestmark = [pytest.mark.django_db, pytest.mark.story("U996")]


def _second_table(club, session, name="Second GM", recap="Second table found a vault."):
    user = User.objects.create_user(email="gm2@example.com", password="pw", display_name=name)
    Membership.objects.create(user=user, club=club, is_game_master=True)
    return SessionTable.objects.create(session=session, gm=user, recap=recap)


def _page(client, user, club, issue):
    client.force_login(user)
    url = reverse("newsletter:issue", kwargs={"club_slug": club.slug, "pk": issue.pk})
    return client.get(url).content.decode()


def test_two_tables_show_both_recaps_in_order(client, nl_club, nl_gm, nl_session):
    nl_session.recap = "Club table won the day."
    nl_session.save()
    _second_table(nl_club, nl_session)
    issue, _ = get_or_create_draft(nl_session, "post")
    doc = post_content.build(issue)
    assert [r["text"] for r in doc["recaps"]] == [
        "Club table won the day.",
        "Second table found a vault.",
    ]
    freeze(issue, nl_gm.user)
    html = _page(client, nl_gm.user, nl_club, issue)
    assert "Second GM" in html
    assert html.index("Club table won the day.") < html.index("Second table found a vault.")


def test_one_table_is_unchanged(client, nl_club, nl_gm, nl_session):
    nl_session.recap = "Only recap."
    nl_session.save()
    issue, _ = get_or_create_draft(nl_session, "post")
    doc = post_content.build(issue)
    assert doc["recap"] == "Only recap."
    assert len(doc["recaps"]) == 1
    freeze(issue, nl_gm.user)
    html = _page(client, nl_gm.user, nl_club, issue)
    assert "Only recap." in html
    assert 'class="h5"' not in html


def test_old_frozen_issue_renders_recap(client, nl_club, nl_gm, nl_session):
    issue, _ = get_or_create_draft(nl_session, "post")
    freeze(issue, nl_gm.user)
    issue.frozen.pop("recaps", None)
    issue.frozen["recap"] = "An old recap."
    issue.save()
    assert "An old recap." in _page(client, nl_gm.user, nl_club, issue)


def test_correct_changes_only_default_entry(client, nl_club, nl_gm, nl_session):
    nl_session.recap = "Before."
    nl_session.save()
    _second_table(nl_club, nl_session)
    issue, _ = get_or_create_draft(nl_session, "post")
    freeze(issue, nl_gm.user)
    client.force_login(nl_gm.user)
    url = reverse("newsletter:correct", kwargs={"club_slug": nl_club.slug, "pk": issue.pk})
    response = client.post(url, {"recap": "After."})
    assert response.status_code == 302
    issue = NewsletterIssue.objects.get(pk=issue.pk)
    assert [r["text"] for r in issue.frozen["recaps"]] == ["After.", "Second table found a vault."]
    assert PlaySession.objects.get(pk=nl_session.pk).recap == "After."
    assert default_table(nl_session).recap == "After."


def test_gm_notes_never_appear(client, nl_club, nl_gm, nl_session):
    nl_session.gm_notes = "SECRET NOTE"
    nl_session.recap = "Public."
    nl_session.save()
    _second_table(nl_club, nl_session)
    issue, _ = get_or_create_draft(nl_session, "post")
    freeze(issue, nl_gm.user)
    assert "SECRET NOTE" not in _page(client, nl_gm.user, nl_club, issue)


def test_only_non_club_table_recap_is_shown(client, nl_club, nl_gm, nl_session):
    _second_table(nl_club, nl_session)
    issue, _ = get_or_create_draft(nl_session, "post")
    freeze(issue, nl_gm.user)
    html = _page(client, nl_gm.user, nl_club, issue)
    assert "Second table found a vault." in html
    assert "Second GM" in html


def _editor(client, user, club, session):
    client.force_login(user)
    url = reverse("newsletter:post_edit", kwargs={"club_slug": club.slug, "session_pk": session.pk})
    return client.get(url).content.decode()


def test_editor_shows_other_tables_recaps(client, nl_club, nl_gm, nl_session):
    _second_table(nl_club, nl_session)
    html = _editor(client, nl_gm.user, nl_club, nl_session)
    assert "Club table recap" in html
    assert "Second table found a vault." in html
    assert "appears in the issue under its GM" in html


def test_editor_with_one_table_is_unchanged(client, nl_club, nl_gm, nl_session):
    html = _editor(client, nl_gm.user, nl_club, nl_session)
    assert "Session Recap" in html
    assert "appears in the issue under its GM" not in html
