"""The RSVP htmx response also refreshes "Who is coming" (P14)."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from play_sessions.models import PlayerRSVP, PlaySession
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("P14")]


@pytest.fixture
def setup():
    club = Club.objects.create(name="Oob Club", slug="oob-club", timezone="UTC")
    player_user = User.objects.create_user(email="zed@example.com", password="pass12345678")
    player = Membership.objects.create(user=player_user, club=club)
    gm_user = User.objects.create_user(email="gm@example.com", password="pass12345678")
    gm = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    Character.objects.create(name="Aria", club=club, owner=player)
    session = PlaySession.objects.create(
        club=club, title="Oob", starts_at=timezone.now() + timezone.timedelta(days=2)
    )
    return club, player, gm, session


def _post(client, club, session, data, **headers):
    url = reverse("play_sessions:rsvp_set", args=[club.slug, session.pk])
    return client.post(url, data, HTTP_HX_REQUEST="true", **headers)


def _group(html, heading):
    start = html.index(heading)
    nxt = html.find("<h3", start)
    return html[start : nxt if nxt != -1 else len(html)]


@pytest.mark.parametrize("answer,heading", [("yes", "Yes"), ("maybe", "Maybe"), ("no", "No")])
def test_player_answer_refreshes_who_is_coming(client, setup, answer, heading):
    club, player, gm, session = setup
    client.force_login(player.user)
    response = _post(client, club, session, {"answer": answer})
    assert response.status_code == 200
    html = response.content.decode()
    assert 'id="who-is-coming"' in html
    assert 'hx-swap-oob="outerHTML"' in html
    who = html[html.index('id="who-is-coming"') :]
    assert "Aria" in _group(who, f">{heading}<")
    if "Not answered yet" in who:
        assert "Aria" not in _group(who, "Not answered yet")


def test_gm_answer_for_member_updates_card_without_oob(client, setup):
    club, player, gm, session = setup
    client.force_login(gm.user)
    response = _post(client, club, session, {"answer": "no", "member": player.pk})
    assert response.status_code == 200
    html = response.content.decode()
    assert "hx-swap-oob" not in html
    assert "who-is-coming" not in html
    assert PlayerRSVP.objects.get(session=session, member=player).answer == "no"
    assert "<h2>Answers</h2>" in html


def test_dashboard_card_post_has_no_oob(client, setup):
    club, player, gm, session = setup
    client.force_login(player.user)
    response = _post(
        client, club, session, {"answer": "yes"}, HTTP_HX_TARGET=f"coming-up-rsvp-{session.pk}"
    )
    assert "who-is-coming" not in response.content.decode()


def test_detail_page_has_one_block_and_matching_headings(client, setup):
    club, player, gm, session = setup
    client.force_login(player.user)
    response = client.get(
        reverse("play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk})
    )
    html = response.content.decode()
    assert html.count('id="who-is-coming"') == 1
    assert "<h2>Current answers</h2>" in html
