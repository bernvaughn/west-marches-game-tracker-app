import re
from datetime import timedelta

import pytest
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from accounts import invites
from accounts.models import ClubTransfer, Membership, Message, User
from ledger.services import Line, record
from player_characters.models import CharacterStatusChange

pytestmark = [pytest.mark.story("U955"), pytest.mark.django_db]

NAMELESS = "nameless-person@example.com"


@pytest.fixture
def nameless(club):
    user = User.objects.create_user(email=NAMELESS, display_name="")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return user


def test_offer_page_shows_member(login, club, nameless):
    other = User.objects.create_user(email="invitee@example.com", display_name="Invitee")
    offer = invites.offer_by_email(club, other.email, created_by=nameless)
    html = login(other).get(reverse("offer_accept", args=[offer.pk])).content.decode()
    assert "Member invited you" in html
    assert NAMELESS not in html


def test_home_shows_member_for_offer(login, club, nameless):
    other = User.objects.create_user(email="invitee@example.com", display_name="Invitee")
    invites.offer_by_email(club, other.email, created_by=nameless)
    html = login(other).get(reverse("home")).content.decode()
    assert "Member invited you" in html
    assert NAMELESS not in html


def test_home_shows_member_for_club_transfer(login, club, nameless, player):
    ClubTransfer.objects.create(
        club=club,
        club_name=club.name,
        club_slug=club.slug,
        from_owner=nameless,
        to_owner=player,
        created_by=nameless,
        expires_at=timezone.now() + timedelta(days=5),
    )
    html = login(player).get(reverse("your_clubs")).content.decode()
    assert "Member offers you this club" in html
    assert NAMELESS not in html


@pytest.fixture
def ledger_rows(club, character, nameless):
    record(character, "award", [Line(coins=100)], note="Reward", actor=nameless)
    CharacterStatusChange.objects.create(
        character=character,
        kind=CharacterStatusChange.Kind.DIED,
        by=Membership.objects.get(user=nameless, club=club),
    )


def test_ledger_hides_email_from_gm(login, game_master, club, ledger_rows):
    html = login(game_master).get(reverse("ledger:index", args=[club.slug])).content.decode()
    # The filter menu is built in Python and belongs to the Python sweep, so check the cell.
    cell = re.search(r'data-label="Recorded by">(.*?)</td>', html, re.S).group(1)
    assert cell.strip() == "Member"


def test_status_changes_hide_email_from_player(login, player, club, character, ledger_rows):
    url = reverse("ledger:character_history", args=[club.slug, character.pk])
    html = login(player).get(url).content.decode()
    assert "Died" in html
    assert NAMELESS not in html


def test_ledger_shows_email_to_club_admin(login, club_admin, club, ledger_rows):
    html = login(club_admin).get(reverse("ledger:index", args=[club.slug])).content.decode()
    assert NAMELESS in html


def test_added_to_club_email_shows_member(club, nameless):
    other = User.objects.create_user(email="invitee@example.com", display_name="Invitee")
    offer = invites.offer_by_email(club, other.email, created_by=nameless)
    context = {"club": club, "inviter_name": "", "offer": offer, "join_as": "a player"}
    for name in ("mail/added_to_club.html", "mail/added_to_club.txt"):
        body = render_to_string(name, context)
        assert f"{club.name}" in body and " invited you to join the club" in body
        assert "Member" not in body
        assert NAMELESS not in body


@pytest.fixture
def message(club, player, character):
    return Message.objects.create(
        club=club,
        sender=Membership.objects.get(user=player, club=club),
        character=character,
        body="Hello",
    )


def test_message_from_nameless_sender_hidden_from_gm(login, club, game_master, message):
    sender = message.sender.user
    sender.display_name = ""
    sender.email = NAMELESS
    sender.save()
    url = reverse("accounts:message_detail", args=[club.slug, message.pk])
    html = login(game_master).get(url).content.decode()
    assert NAMELESS not in html
    assert "Member" in html
    assert login(sender).get(url).status_code == 200
