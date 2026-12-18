"""Tests for My messages dashboard provider and message detail view."""

import re

import pytest
from django.urls import reverse

from accounts.models import Membership, Message
from player_characters.models import Character


def _mem(user, club):
    return Membership.objects.get(user=user, club=club)


def _url_message_detail(club, pk):
    return reverse("accounts:message_detail", args=[club.slug, pk])


@pytest.fixture
def player_with_messages(club, player, character, login):
    """Create a player with some sent messages."""
    mem = _mem(player, club)
    msg1 = Message.objects.create(
        club=club, sender=mem, character=character, body="Hello admins, I need help!"
    )
    msg2 = Message.objects.create(
        club=club, sender=mem, character=character, body="Another message"
    )
    # Change status of one message
    msg2.status = Message.Status.HANDLED
    msg2.save()
    return [msg1, msg2]


@pytest.mark.story("S9")
def test_dashboard_my_messages_shows_when_has_messages(
    club, player, character, player_with_messages, login, dashboard_url
):
    """Dashboard shows My messages section when player has sent messages."""
    c = login(player)
    resp = c.get(dashboard_url(club.slug))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "My messages" in content
    # Should show both messages
    assert "Hello admins, I need help!" in content
    assert "Another message" in content


@pytest.mark.story("S9")
def test_dashboard_my_messages_hidden_when_no_messages(
    club, player, character, login, dashboard_url
):
    """Dashboard hides My messages section when player has no sent messages."""
    c = login(player)
    resp = c.get(dashboard_url(club.slug))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "My messages" not in content


@pytest.mark.story("S9")
def test_dashboard_my_messages_shows_subject_date_status(
    club, player, character, player_with_messages, login, dashboard_url
):
    """Each row shows subject, sent date, status badge."""
    c = login(player)
    resp = c.get(dashboard_url(club.slug))
    content = resp.content.decode()
    # Subject (truncated to 50 chars)
    assert "Hello admins, I need help!" in content
    # Status badges
    assert "Waiting for a reply" in content
    assert "Answered" in content
    # Date format matches Latest awards (j M Y), no time
    import re

    assert re.search(r"\d{1,2} \w{3} \d{4}", content)
    assert not re.search(r"\d{2}:\d{2}", content)


@pytest.mark.story("U695")
def test_dashboard_my_messages_use_player_words_and_gm_inbox_keeps_its_own(
    club, club_admin, player, character, player_with_messages, login, dashboard_url
):
    """Player sees who acts next; the game master inbox keeps Open and Handled."""
    content = login(player).get(dashboard_url(club.slug)).content.decode()
    assert "Waiting for a reply" in content
    assert "Answered" in content
    assert "wm-badge--warning" in content
    assert "wm-badge--success" in content

    inbox = login(club_admin).get(reverse("accounts:message_inbox", args=[club.slug]))
    inbox_content = inbox.content.decode()
    assert "Open" in inbox_content
    assert "Handled" in inbox_content
    assert "Waiting for a reply" not in inbox_content


@pytest.mark.story("S9")
@pytest.mark.story("U641")
def test_dashboard_my_messages_status_badge_classes(
    club, player, character, player_with_messages, login, dashboard_url
):
    """Status badges use correct Bootstrap classes."""
    c = login(player)
    resp = c.get(dashboard_url(club.slug))
    content = resp.content.decode()
    # Open -> warning pill
    assert "wm-badge--warning" in content
    # Handled -> success pill
    assert "wm-badge--success" in content


@pytest.mark.story("S9")
def test_dashboard_my_messages_view_response_link(
    club, player, character, player_with_messages, login, dashboard_url
):
    """Each row has a 'View response' link to message_detail."""
    c = login(player)
    resp = c.get(dashboard_url(club.slug))
    content = resp.content.decode()
    # Should have links to message_detail
    for msg in player_with_messages:
        url = _url_message_detail(club, msg.pk)
        assert url in content
        assert "View response" in content


@pytest.mark.story("S9")
def test_message_detail_view_for_sender(club, player, character, player_with_messages, login):
    """Sender can view their own message detail (read-only)."""
    msg = player_with_messages[0]
    c = login(player)
    resp = c.get(_url_message_detail(club, msg.pk))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert f"Message #{msg.pk}" in content
    assert "Hello admins, I need help!" in content
    # Should NOT have admin action buttons (read-only)
    assert "Mark as Handled" not in content
    assert "Mark as Closed" not in content


@pytest.mark.story("S9")
def test_message_detail_view_for_admin(
    club, club_admin, player, character, player_with_messages, login
):
    """Club admin can view any message detail."""
    msg = player_with_messages[0]
    c = login(club_admin)
    resp = c.get(_url_message_detail(club, msg.pk))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert f"Message #{msg.pk}" in content


@pytest.mark.story("S9")
def test_message_detail_view_forbidden_for_other_player(
    club, other_player, other_club, player, character, player_with_messages, login
):
    """Other players cannot view someone else's message."""
    msg = player_with_messages[0]
    c = login(other_player)
    resp = c.get(_url_message_detail(club, msg.pk))
    assert resp.status_code == 404


@pytest.mark.story("S9")
def test_message_detail_shows_admin_response(club, player, character, player_with_messages, login):
    """Message detail shows admin response when message is handled."""
    from items.models import Item
    from ledger.models import LedgerEntry

    msg = player_with_messages[1]  # Handled message
    # Create an item first
    item = Item.objects.create(club=club, name="Test Item", retired=False)
    # Add a granted entry (admin response)
    entry = LedgerEntry.objects.create(
        club=club,
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        source_message=msg,
        note="Here is your item",
    )
    entry.lines.create(item=item, quantity=1)

    c = login(player)
    resp = c.get(_url_message_detail(club, msg.pk))
    content = resp.content.decode()
    assert "Admin Response" in content


@pytest.mark.story("S9")
def test_message_detail_shows_coin_only_grant(club, player, character, login):
    """Coin-only grant shows '1 gp' and not '× 0'."""
    from accounts.models import Message
    from ledger.services import Line, record

    mem = player.memberships.get(club=club)
    msg = Message.objects.create(club=club, sender=mem, character=character, body="Coin test")
    record(character, "award", [Line(coins=100)], source_message=msg)

    c = login(player)
    resp = c.get(_url_message_detail(club, msg.pk))
    content = resp.content.decode()
    assert "1 gp" in content
    assert "× 0" not in content
    assert character.name in content


@pytest.mark.story("S9")
def test_message_detail_shows_item_only_grant(club, player, character, login):
    """Item-only grant shows item name and quantity."""
    from accounts.models import Message
    from items.models import Item
    from ledger.services import Line, record

    mem = player.memberships.get(club=club)
    msg = Message.objects.create(club=club, sender=mem, character=character, body="Item test")
    item = Item.objects.create(
        club=club, name="Rope", is_stacked=True, unit_name="ft", value_cp=100
    )
    record(character, "award", [Line(item=item, quantity=3)], source_message=msg)

    c = login(player)
    resp = c.get(_url_message_detail(club, msg.pk))
    content = resp.content.decode()
    assert "Rope" in content
    assert "3" in content
    assert "× 0" not in content
    assert character.name in content


@pytest.mark.story("S9")
def test_message_detail_for_site_admin_no_membership(club, site_admin, player, character, login):
    """Site admin (superuser) without club membership can view message detail."""
    from accounts.models import Membership, Message

    mem = Membership.objects.get(user=player, club=club)
    msg = Message.objects.create(club=club, sender=mem, character=character, body="Admin test")
    c = login(site_admin)
    resp = c.get(_url_message_detail(club, msg.pk))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert f"Message #{msg.pk}" in content
    assert "Admin test" in content
    # Should show admin back link
    assert "Back to inbox" in content


@pytest.mark.story("S9")
def test_messages_card_no_badge_when_only_other_player_has_open_messages(
    club, player, character, other_player, login, dashboard_url
):
    """Bob's Messages card shows no badge when only Alice has open messages."""
    alice_mem = Membership.objects.get(user=player, club=club)
    bob_mem = Membership.objects.get(user=other_player, club=club)
    Character.objects.create(club=club, owner=bob_mem, name="Bob's character")

    # Alice has two open messages to the admins
    Message.objects.create(club=club, sender=alice_mem, character=character, body="Hello admins")
    Message.objects.create(club=club, sender=alice_mem, character=character, body="Again")

    c = login(other_player)  # Bob
    resp = c.get(dashboard_url(club.slug))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Message admins" in content
    # No admin-queue badge on the player dashboard
    assert "text-bg-danger" not in content


@pytest.mark.story("S9")
def test_dashboard_my_messages_shows_character_name(
    club, player, character, player_with_messages, login, dashboard_url
):
    """Message row shows character name when message has character, no brackets."""
    c = login(player)
    resp = c.get(dashboard_url(club.slug))
    content = resp.content.decode()
    # Name shown as muted text, not wrapped in brackets
    assert character.name in content
    assert f"({character.name})" not in content
    assert re.search(r'class="text-muted[^"]*"\s*>' + re.escape(character.name) + r"<", content)


@pytest.mark.story("S9")
def test_dashboard_my_messages_order_by_created_desc(club, player, character, login, dashboard_url):
    """Messages ordered by created date descending (newest first)."""
    mem = _mem(player, club)
    Message.objects.create(club=club, sender=mem, character=character, body="First message")
    Message.objects.create(club=club, sender=mem, character=character, body="Second message")
    Message.objects.create(club=club, sender=mem, character=character, body="Third message")

    c = login(player)
    resp = c.get(dashboard_url(club.slug))
    content = resp.content.decode()

    # Find positions in content
    pos1 = content.find("First message")
    pos2 = content.find("Second message")
    pos3 = content.find("Third message")

    # Third (newest) should appear first
    assert pos3 < pos2 < pos1


@pytest.mark.story("U691")
def test_dashboard_my_messages_two_rows_have_no_see_all(
    club, player, character, player_with_messages, login, dashboard_url
):
    """Two messages show as two rows with no fold."""
    content = login(player).get(dashboard_url(club.slug)).content.decode()
    assert "wm-dashboard-more" not in content
    assert "See all" not in content


@pytest.mark.story("U691")
def test_dashboard_my_messages_rest_sit_in_details(club, player, character, login, dashboard_url):
    """With three messages, two rows show and the oldest sits in the fold."""
    mem = _mem(player, club)
    for body in ("First message", "Second message", "Third message"):
        Message.objects.create(club=club, sender=mem, character=character, body=body)

    content = login(player).get(dashboard_url(club.slug)).content.decode()
    fold = content.index('<details class="wm-dashboard-more">')
    assert "See all 3 messages" in content
    assert content.index("Third message") < fold
    assert content.index("Second message") < fold
    assert content.index("First message") > fold
