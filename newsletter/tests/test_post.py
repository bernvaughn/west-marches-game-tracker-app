"""Tests for the post-issue edit view and document builder."""

import pytest
from datetime import timedelta
from django.urls import reverse
from django.test import Client

from newsletter.access import get_or_create_draft
from play_sessions.models import PlaySession


@pytest.mark.django_db
def test_post_edit_get_shows_form(issue, nl_club, nl_gm, nl_session):
    """Test that GET post_edit shows the form with recap and custom lines."""
    # Issue is already a draft, but we need a session
    session = nl_session
    session = PlaySession.objects.get(pk=session.pk)

    # Create draft issue if not exists
    issue, _ = get_or_create_draft(session, "post")

    # Login as GM
    client = Client()
    client.force_login(nl_gm.user)

    url = reverse(
        "newsletter:post_edit",
        kwargs={"club_slug": nl_club.slug, "session_pk": session.pk},
    )
    response = client.get(url)
    assert response.status_code == 200
    assert "recap_form" in response.context
    assert "custom_lines" in response.context.text


@pytest.mark.django_db
def test_post_edit_post_updates_recap_and_selection(issue, nl_club, nl_gm, nl_session, nl_member):
    """Test that POST updates recap and custom lines."""
    session = nl_session
    # Update recap via form
    client = Client()
    client.force_login(nl_gm.user)

    url = reverse(
        "newsletter:post_edit",
        kwargs={"club_slug": nl_club.slug, "session_pk": session.pk},
    )
    response = client.post(
        url,
        data={
            "recap": "Updated recap text",
            "custom_lines": "First custom line\nSecond custom line",
        },
    )
    assert response.status_code == 302  # Redirect on success
    session.refresh_from_db()
    assert session.recap == "Updated recap text"

    # Check that custom lines were saved
    issue.refresh_from_db()
    custom_entries = issue.selection["custom"]
    assert len(custom_entries) == 2
    assert any("First custom line" in entry["text"] for entry in custom_entries)
    assert any("Second custom line" in entry["text"] for entry in custom_entries)


@pytest.mark.django_db
def test_post_edit_death_appears_only_same_day(issue, nl_club, nl_gm, nl_session, nl_member):
    """Test that death appears only on the session day."""
    session = nl_session
    from datetime import timedelta

    from player_characters.models import Character, CharacterStatusChange
    from accounts.models import User, Membership

    # Create a character with owner (membership)
    owner_user = User.objects.create_user(
        email="char_owner@example.com",
        password="pw",
        display_name="Char Owner",
    )
    owner_membership = Membership.objects.create(
        user=owner_user,
        club=session.club,
    )
    character = Character.objects.create(
        name="Test Character",
        level=1,
        class_option=None,
        club=session.club,
        owner=owner_membership,
    )

    # Create a status change for the session day
    session_day = session.starts_at.date()
    cs = CharacterStatusChange.objects.create(
        character=character,
        kind=CharacterStatusChange.Kind.DIED,
        date=session_day,
        note="Fell in battle",
    )

    # Create a status change for the day before
    prev_day = session_day - timedelta(days=1)
    cs_prev = CharacterStatusChange.objects.create(
        character=character,
        kind=CharacterStatusChange.Kind.DIED,
        date=prev_day,
        note="Fell earlier",
    )

    # Reload issue to trigger document build
    issue.refresh_from_db()

    # Check that only same-day death appears in the document
    from newsletter.post_content import build

    doc = build(issue)
    sections = doc.get("sections", [])
    deaths_section = next((s for s in sections if s["key"] == "deaths"), None)
    assert deaths_section is not None

    death_keys = {item["key"] for item in deaths_section["items"]}
    assert f"death:{cs.pk}" in death_keys
    assert f"death:{cs_prev.pk}" not in death_keys


@pytest.mark.django_db
def test_post_edit_award_rare_appears_only_on_same_day(issue, nl_club, nl_gm, nl_session):
    """Test that rare award appears only on the session day."""
    session = nl_session
    from datetime import timedelta

    from ledger.models import LedgerEntry, LedgerLine
    from player_characters.models import Character
    from accounts.models import User, Membership

    # Create a character for the ledger entry
    owner_user = User.objects.create_user(
        email="char_owner2@example.com",
        password="pw",
        display_name="Char Owner 2",
    )
    owner_membership = Membership.objects.create(
        user=owner_user,
        club=session.club,
    )
    character = Character.objects.create(
        name="Test Character 2",
        level=1,
        class_option=None,
        club=session.club,
        owner=owner_membership,
    )

    # Create a ledger entry and line for the session day
    entry = LedgerEntry.objects.create(
        club=session.club,
        date=session.starts_at.date(),
        character=character,
        kind=LedgerEntry.Kind.AWARD,
    )
    ll = LedgerLine.objects.create(
        entry=entry,
        quantity=2,
    )

    # Create a reversed award on a different day (reversal via entry.reverses)
    other_day = session.starts_at.date() + timedelta(days=1)
    other_entry = LedgerEntry.objects.create(
        club=session.club,
        date=other_day,
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        reverses=entry,  # This entry is reversed by entry
    )
    other_ll = LedgerLine.objects.create(
        entry=other_entry,
        quantity=1,
    )

    # Reload issue
    issue.refresh_from_db()

    # Build document
    from newsletter.post_content import build

    doc = build(issue)
    sections = doc.get("sections", [])
    awards_section = next((s for s in sections if s["key"] == "awards"), None)
    assert awards_section is not None

    award_keys = {item["key"] for item in awards_section["items"]}
    assert f"award:{ll.pk}" in award_keys
    assert f"award:{other_ll.pk}" not in award_keys
