"""One look: newsletter pages use the shared back link, print button, date and empty panel."""

import pytest
from django.urls import reverse
from django.utils.formats import date_format

from newsletter.access import get_or_create_draft
from newsletter.core import to_club_local
from newsletter.document import freeze

pytestmark = pytest.mark.django_db


def _html(client, user, name, **kwargs):
    client.force_login(user)
    return client.get(reverse(name, kwargs=kwargs)).content.decode()


@pytest.mark.story("U639")
@pytest.mark.story("U660")
def test_post_edit_has_back_link_and_compact_empty_panels(client, nl_club, nl_gm, nl_session):
    html = _html(
        client, nl_gm.user, "newsletter:post_edit", club_slug=nl_club.slug, session_pk=nl_session.pk
    )
    assert "wm-back-link" in html
    assert "Back to session" in html
    assert html.count("wm-empty--compact") == 3
    assert html.count("<h1") == 1
    assert "<li>No suggested" not in html


@pytest.mark.story("U639")
def test_correct_has_back_link(client, nl_club, nl_gm, nl_session):
    issue, _ = get_or_create_draft(nl_session, "post")
    freeze(issue, nl_gm.user)
    html = _html(client, nl_gm.user, "newsletter:correct", club_slug=nl_club.slug, pk=issue.pk)
    assert "wm-back-link" in html
    assert "Back to issue" in html


@pytest.mark.story("U660")
def test_archive_empty_shows_dashed_panel(client, nl_club, nl_member):
    html = _html(client, nl_member.user, "newsletter:archive", club_slug=nl_club.slug)
    assert "wm-empty" in html
    assert "A game master publishes one from a session page." in html


@pytest.mark.story("U644")
@pytest.mark.story("U640")
def test_issue_has_one_print_button_and_house_date(client, nl_club, nl_gm, nl_member, nl_session):
    issue, _ = get_or_create_draft(nl_session, "post")
    freeze(issue, nl_gm.user)
    html = _html(client, nl_member.user, "newsletter:issue", club_slug=nl_club.slug, pk=issue.pk)
    assert html.count("data-wm-print") == 1
    assert "wm-print-btn" in html
    day = date_format(to_club_local(nl_club, nl_session.starts_at), "DATE_FORMAT")
    assert day in html
