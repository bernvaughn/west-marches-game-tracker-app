"""Tests for the post-issue edit view and document builder."""

from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse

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
    assert "custom_lines" in response.content.decode()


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

    from accounts.models import Membership, User
    from player_characters.models import Character, CharacterStatusChange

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
def test_post_edit_award_rare_appears_only_same_day(issue, nl_club, nl_gm, nl_session):
    """Test that rare award appears only on the session day."""
    session = nl_session

    from accounts.models import Membership, User
    from items.models import Item
    from items.rarity import Rarity
    from ledger.models import LedgerEntry, LedgerLine
    from player_characters.models import Character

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

    # Create a rare item
    rare_item = Item.objects.create(
        club=session.club,
        name="Rare Sword",
        rarity=Rarity.RARE,
        value_cp=1000,
    )

    # Create a ledger entry and line for the session day with rare item
    entry = LedgerEntry.objects.create(
        club=session.club,
        date=session.starts_at.date(),
        character=character,
        kind=LedgerEntry.Kind.AWARD,
    )
    ll = LedgerLine.objects.create(
        entry=entry,
        item=rare_item,
        quantity=2,
    )

    # Create another award on a different day (NOT a reversal)
    other_day = session.starts_at.date() + timedelta(days=1)
    other_entry = LedgerEntry.objects.create(
        club=session.club,
        date=other_day,
        character=character,
        kind=LedgerEntry.Kind.AWARD,
    )
    other_ll = LedgerLine.objects.create(
        entry=other_entry,
        item=rare_item,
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


@pytest.mark.django_db
def test_post_edit_award_common_excluded(issue, nl_club, nl_gm, nl_session):
    """Test that common/uncommon awards are excluded."""
    session = nl_session

    from accounts.models import Membership, User
    from items.models import Item
    from items.rarity import Rarity
    from ledger.models import LedgerEntry, LedgerLine
    from player_characters.models import Character

    # Create a character for the ledger entry
    owner_user = User.objects.create_user(
        email="char_owner3@example.com",
        password="pw",
        display_name="Char Owner 3",
    )
    owner_membership = Membership.objects.create(
        user=owner_user,
        club=session.club,
    )
    character = Character.objects.create(
        name="Test Character 3",
        level=1,
        class_option=None,
        club=session.club,
        owner=owner_membership,
    )

    # Create a common item
    common_item = Item.objects.create(
        club=session.club,
        name="Common Sword",
        rarity=Rarity.COMMON,
        value_cp=100,
    )

    # Create a ledger entry and line for the session day with common item
    entry = LedgerEntry.objects.create(
        club=session.club,
        date=session.starts_at.date(),
        character=character,
        kind=LedgerEntry.Kind.AWARD,
    )
    ll = LedgerLine.objects.create(
        entry=entry,
        item=common_item,
        quantity=2,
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
    assert f"award:{ll.pk}" not in award_keys


@pytest.mark.django_db
def test_post_edit_award_reversed_excluded(issue, nl_club, nl_gm, nl_session):
    """Test that awards reversed by a later entry are excluded from the newsletter."""
    session = nl_session

    from accounts.models import Membership, User
    from items.models import Item
    from items.rarity import Rarity
    from ledger.models import LedgerEntry, LedgerLine
    from player_characters.models import Character

    # Create a character for the ledger entry
    owner_user = User.objects.create_user(
        email="char_owner4@example.com",
        password="pw",
        display_name="Char Owner 4",
    )
    owner_membership = Membership.objects.create(
        user=owner_user,
        club=session.club,
    )
    character = Character.objects.create(
        name="Test Character 4",
        level=1,
        class_option=None,
        club=session.club,
        owner=owner_membership,
    )

    # Create a rare item
    rare_item = Item.objects.create(
        club=session.club,
        name="Rare Shield",
        rarity=Rarity.RARE,
        value_cp=2000,
    )

    # Create a ledger entry and line for the session day with rare item
    entry = LedgerEntry.objects.create(
        club=session.club,
        date=session.starts_at.date(),
        character=character,
        kind=LedgerEntry.Kind.AWARD,
    )
    ll = LedgerLine.objects.create(
        entry=entry,
        item=rare_item,
        quantity=1,
    )

    # Create a REVERSAL entry that reverses the award on the SAME day
    reversal_entry = LedgerEntry.objects.create(
        club=session.club,
        date=session.starts_at.date(),
        character=character,
        kind=LedgerEntry.Kind.REVERSAL,
        reverses=entry,  # This entry reverses the award
    )
    reversal_ll = LedgerLine.objects.create(
        entry=reversal_entry,
        item=rare_item,
        quantity=-1,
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
    # The original award should be excluded because it was reversed
    assert f"award:{ll.pk}" not in award_keys
    # The reversal line is not an award kind, so it shouldn't appear either
    assert f"award:{reversal_ll.pk}" not in award_keys


@pytest.mark.django_db
def test_post_edit_award_reversed_on_later_day_excluded(issue, nl_club, nl_gm, nl_session):
    """Test that awards reversed by a later-day entry are excluded from the newsletter."""
    session = nl_session

    from accounts.models import Membership, User
    from items.models import Item
    from items.rarity import Rarity
    from ledger.models import LedgerEntry, LedgerLine
    from player_characters.models import Character

    # Create a character for the ledger entry
    owner_user = User.objects.create_user(
        email="char_owner5@example.com",
        password="pw",
        display_name="Char Owner 5",
    )
    owner_membership = Membership.objects.create(
        user=owner_user,
        club=session.club,
    )
    character = Character.objects.create(
        name="Test Character 5",
        level=1,
        class_option=None,
        club=session.club,
        owner=owner_membership,
    )

    # Create a rare item
    rare_item = Item.objects.create(
        club=session.club,
        name="Rare Armor",
        rarity=Rarity.RARE,
        value_cp=3000,
    )

    # Create a ledger entry and line for the session day with rare item
    entry = LedgerEntry.objects.create(
        club=session.club,
        date=session.starts_at.date(),
        character=character,
        kind=LedgerEntry.Kind.AWARD,
    )
    ll = LedgerLine.objects.create(
        entry=entry,
        item=rare_item,
        quantity=1,
    )

    # Create a REVERSAL entry on a LATER day that reverses the award
    later_day = session.starts_at.date() + timedelta(days=2)
    reversal_entry = LedgerEntry.objects.create(
        club=session.club,
        date=later_day,
        character=character,
        kind=LedgerEntry.Kind.REVERSAL,
        reverses=entry,  # This entry reverses the award from session day
    )
    reversal_ll = LedgerLine.objects.create(
        entry=reversal_entry,
        item=rare_item,
        quantity=-1,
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
    # The original award should be excluded because it was reversed (even on a later day)
    assert f"award:{ll.pk}" not in award_keys
    assert f"award:{reversal_ll.pk}" not in award_keys
