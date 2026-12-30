"""A signed-in visitor cannot use up another person's confirmation link."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from mail.tokens import issue, peek
from play_sessions.models import PlayerRSVP, PlaySession

pytestmark = pytest.mark.django_db


@pytest.mark.story("U2386")
def test_rsvp_survives_wrong_account(player, other_player, club, login):
    member = Membership.objects.get(user=player, club=club)
    session = PlaySession.objects.create(
        club=club, title="Expedition", starts_at=timezone.now() + timedelta(days=1)
    )
    token = issue(
        "rsvp",
        player,
        club=club,
        ttl=session.starts_at - timezone.now(),
        extra={"session_id": session.pk, "member_id": member.pk, "answer": "yes"},
    )
    url = reverse("mail_public:email_rsvp", args=[token])

    assert login(other_player).post(url).context["error"] == "not_for_you"
    assert peek(token, "rsvp") is not None
    assert not PlayerRSVP.objects.filter(session=session).exists()

    owner = login(player)
    owner.post(url)
    rsvp = PlayerRSVP.objects.get(session=session, member=member)
    assert rsvp.answer == "yes"
    assert rsvp.answered_by == player
    assert owner.post(url).context["error"] == "invalid_or_expired"


@pytest.mark.story("U2386")
def test_email_change_survives_wrong_account(player, other_player, club, login):
    old_email = player.email
    new_email = "new@example.com"
    token = issue(
        "email_change",
        player,
        club=club,
        extra={"old_email": old_email, "new_email": new_email},
    )
    url = reverse("mail_public:confirm_email", args=[token])

    assert login(other_player).post(url).context["error"] == "not_for_you"
    assert peek(token, "email_change") is not None
    player.refresh_from_db()
    assert player.email == old_email

    login(player).post(url)
    player.refresh_from_db()
    assert player.email == new_email
    assert login(player).post(url).context["error"] == "invalid_or_expired"
