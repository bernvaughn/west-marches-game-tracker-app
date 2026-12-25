"""Tests for the manager "Answers" card on the GM session page (P5, P13, P14).

One card replaces the two duplicate "answer for a member" forms: it lists
players grouped by answer with their active characters, has one "Answer for
someone" form, and keeps Take attendance, the Bringing buttons and the Played
line. The player view does not change.
"""

from datetime import UTC, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance
from player_characters.models import Character

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.story("P5"),
    pytest.mark.story("P13"),
    pytest.mark.story("P14"),
]


def _make_club_and_session():
    club = Club.objects.create(name="Card Club", slug="card-club", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    gm = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    player_user = User.objects.create_user(email="player@test.com", password="pass12345678")
    player = Membership.objects.create(user=player_user, club=club)
    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.now() + timedelta(days=1),
    )
    return club, gm, player, session


def _detail_url(club, session):
    return reverse(
        "play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk}
    )


def _rsvp_url(club, session):
    return reverse("play_sessions:rsvp_set", kwargs={"club_slug": club.slug, "pk": session.pk})


def _section_html(response, key):
    """Return the rendered HTML for the named session detail section."""
    needle = f'id="section-{key}"'.encode()
    start = response.content.find(needle)
    assert start != -1, f"section {key!r} not rendered on the page"
    end = response.content.find(b"</section>", start)
    assert end != -1, f"section {key!r} is not closed on the page"
    return response.content[start : end + len(b"</section>")].decode()


@pytest.mark.story("P5")
@pytest.mark.story("P13")
def test_gm_page_has_one_answers_card(client):
    """GM sees one Answers card with one Answer for someone form."""
    club, gm, player, session = _make_club_and_session()
    Character.objects.create(name="Hero", club=club, owner=player)

    client.force_login(gm.user)
    response = client.get(_detail_url(club, session))
    assert response.status_code == 200
    page = response.content.decode()

    # The old Who is coming section (with its second form) is gone.
    assert 'id="section-who_is_coming"' not in page
    # One Member select, marked required.
    assert page.count('name="member"') == 1
    assert '<select name="member" id="id_member" class="form-select" required>' in page

    card = _section_html(response, "rsvp")
    assert "Current answers" not in card
    assert "Answers" in card
    assert "Take attendance" in card
    # One visible "Answer for someone" heading for the manager form.
    assert card.count("Answer for someone") == 1


@pytest.mark.story("P5")
@pytest.mark.story("P14")
def test_gm_card_shows_take_attendance_bring_button_and_played_line(client):
    """Started session: Take attendance and Bring button show; Played line after confirm."""
    club, gm, player, session = _make_club_and_session()
    session.starts_at = timezone.datetime(2020, 1, 1, 18, 0, tzinfo=UTC)
    session.save()
    gm_char = Character.objects.create(name="GM Char", club=club, owner=gm)

    client.force_login(gm.user)
    response = client.get(_detail_url(club, session))
    assert response.status_code == 200
    card = _section_html(response, "rsvp")
    assert "Take attendance" in card
    assert "Bring this character" in card
    assert "Played:" not in card
    assert "Nobody played." not in card

    # Confirming attendance (even with nobody played) shows the Played line.
    SessionAttendance.objects.create(
        session=session, character=gm_char, played=False, confirmed_by=gm.user
    )
    response = client.get(_detail_url(club, session))
    card = _section_html(response, "rsvp")
    assert "Nobody played." in card


@pytest.mark.story("P13")
def test_gm_answers_for_someone_by_htmx(client):
    """HTMX answer for someone saves with answered_by=GM and swaps the card in place."""
    club, gm, player, session = _make_club_and_session()
    Character.objects.create(name="Hero", club=club, owner=player)

    client.force_login(gm.user)
    url = _rsvp_url(club, session)

    response = client.post(url, {"answer": "maybe", "member": player.pk}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert b'id="rsvp-section"' in response.content
    fragment = response.content.decode()
    assert "player@test.com" not in fragment
    assert "Member" in fragment

    rsvp = PlayerRSVP.objects.get(session=session, member=player)
    assert rsvp.answer == PlayerRSVP.Answer.MAYBE
    assert rsvp.answered_by == gm.user

    # Change the answer to No: card swaps in place again.
    response = client.post(url, {"answer": "no", "member": player.pk}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert b'id="rsvp-section"' in response.content
    rsvp.refresh_from_db()
    assert rsvp.answer == PlayerRSVP.Answer.NO
    assert rsvp.answered_by == gm.user


@pytest.mark.story("P13")
def test_member_select_is_required(client):
    """A blank Member cannot be submitted: the select carries required."""
    club, gm, player, session = _make_club_and_session()

    client.force_login(gm.user)
    response = client.get(_detail_url(club, session))
    assert response.status_code == 200
    page = response.content.decode()
    assert '<select name="member" id="id_member" class="form-select" required>' in page


@pytest.mark.story("P14")
def test_dead_and_archived_hidden_from_card(client):
    """Only active characters show on the card."""
    club, gm, player, session = _make_club_and_session()
    Character.objects.create(name="Active Char", club=club, owner=player)
    Character.objects.create(
        name="Archived Char", club=club, owner=player, archived_at=timezone.now()
    )
    Character.objects.create(
        name="Dead Char", club=club, owner=player, died_on=timezone.now().date()
    )
    PlayerRSVP.objects.create(
        session=session, member=player, answer=PlayerRSVP.Answer.YES, answered_by=gm.user
    )

    client.force_login(gm.user)
    response = client.get(_detail_url(club, session))
    card = _section_html(response, "rsvp")
    assert "Active Char" in card
    assert "Archived Char" not in card
    assert "Dead Char" not in card


@pytest.mark.story("P14")
def test_ended_session_keeps_character_that_died_after_playing_on_card(client):
    """A past session keeps a character who died after playing."""
    club, gm, player, session = _make_club_and_session()
    session.starts_at = timezone.datetime(2024, 6, 15, 16, 0, tzinfo=UTC)
    session.ends_at = timezone.datetime(2024, 6, 15, 17, 0, tzinfo=UTC)
    session.save()
    char = Character.objects.create(name="Char", club=club, owner=player)
    PlayerRSVP.objects.create(
        session=session, member=player, answer=PlayerRSVP.Answer.YES, answered_by=gm.user
    )
    SessionAttendance.objects.create(
        session=session, character=char, played=True, confirmed_by=gm.user
    )
    char.died_on = timezone.now().date()
    char.save()

    client.force_login(gm.user)
    response = client.get(_detail_url(club, session))
    card = _section_html(response, "rsvp")
    assert "Char" in card


@pytest.mark.story("P5")
@pytest.mark.story("P13")
def test_player_view_unchanged(client):
    """Player sees rsvp and who_is_coming sections exactly as before (session not started)."""
    club, gm, player, session = _make_club_and_session()
    Character.objects.create(name="Hero", club=club, owner=player)
    PlayerRSVP.objects.create(
        session=session, member=player, answer=PlayerRSVP.Answer.YES, answered_by=gm.user
    )

    client.force_login(player.user)
    response = client.get(_detail_url(club, session))
    assert response.status_code == 200
    page = response.content.decode()

    rsvp = _section_html(response, "rsvp")
    who = _section_html(response, "who_is_coming")

    assert "Current answers" in rsvp
    assert 'name="member"' not in rsvp
    # Snapshot-style: the player's Yes/Maybe/No form is unchanged.
    assert page.count('name="answer"') == 3

    assert "Who is coming" in who


@pytest.mark.story("P5")
@pytest.mark.story("P13")
def test_player_bring_button_shows_on_started_session(client):
    """Player's own Bring button still shows on a started session."""
    club, gm, player, session = _make_club_and_session()
    session.starts_at = timezone.datetime(2020, 1, 1, 18, 0, tzinfo=UTC)
    session.save()
    Character.objects.create(name="Hero", club=club, owner=player)
    PlayerRSVP.objects.create(
        session=session, member=player, answer=PlayerRSVP.Answer.YES, answered_by=gm.user
    )

    client.force_login(player.user)
    response = client.get(_detail_url(club, session))
    assert response.status_code == 200
    who = _section_html(response, "who_is_coming")
    assert "Who is coming" in who
    assert "Bring this character" in who


@pytest.mark.story("P5")
@pytest.mark.story("P13")
def test_club_admin_sees_card_too(client):
    """A club admin (not a GM) sees the same Answers card."""
    club, gm, player, session = _make_club_and_session()
    admin_user = User.objects.create_user(email="admin@test.com", password="pass12345678")
    Membership.objects.create(user=admin_user, club=club, is_club_admin=True)

    client.force_login(admin_user)
    response = client.get(_detail_url(club, session))
    assert response.status_code == 200
    page = response.content.decode()

    assert 'id="section-who_is_coming"' not in page
    assert page.count('name="member"') == 1
    card = _section_html(response, "rsvp")
    assert "Answers" in card
    assert "Take attendance" in card


@pytest.mark.story("U1431")
def test_answer_counts_use_answer_card_members():
    """One shared member set: counts cover every current member, Maybe and No apart."""
    from play_sessions.services_attendance import answer_card_members, answer_counts

    club, gm, player, session = _make_club_and_session()
    third = Membership.objects.create(
        user=User.objects.create_user(email="third@test.com", password="pass12345678"),
        club=club,
    )
    PlayerRSVP.objects.create(session=session, member=gm, answer="yes")
    PlayerRSVP.objects.create(session=session, member=player, answer="maybe")
    PlayerRSVP.objects.create(session=session, member=third, answer="no")
    assert {m.id for m in answer_card_members(session)} == {gm.id, player.id, third.id}
    assert answer_counts(session) == {"yes": 1, "maybe": 1, "no": 1, "not_answered": 0}
    PlayerRSVP.objects.filter(member=third).delete()
    assert answer_counts(session)["not_answered"] == 1
