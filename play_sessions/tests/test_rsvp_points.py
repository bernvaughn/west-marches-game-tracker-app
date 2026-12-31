"""Session downtime awards through the player, GM, email, and job entry points."""

import json
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.club_seeding import seed_new_club
from accounts.features import set_feature
from accounts.models import Club, Membership, User
from downtime.held_points import turn_downtime_on
from downtime.models import DowntimePointEntry
from mail.jobs import registered_jobs
from mail.tokens import issue
from play_sessions.models import PlayerRSVP, PlaySession, SessionRsvpAward, SessionSettings
from play_sessions.rsvp_awards import pay_due_rsvp_points
from player_characters.models import Character

pytestmark = pytest.mark.django_db


@pytest.fixture
def player(client):
    club = Club.objects.create(name="RSVP points", slug="rsvp-points")
    user = User.objects.create_user(email="rsvp-player@example.com")
    client.force_login(user)
    return Membership.objects.create(club=club, user=user)


def make_session(club, starts_at, ends_at=None):
    return PlaySession.objects.create(
        club=club, title="The next adventure", starts_at=starts_at, ends_at=ends_at
    )


def make_character(member, **kwargs):
    return Character.objects.create(name="Adventurer", club=member.club, owner=member, **kwargs)


def answer(client, session, value):
    url = reverse("play_sessions:rsvp_set", args=[session.club.slug, session.pk])
    assert client.post(url, {"answer": value}).status_code == 302


@pytest.mark.story("U784")
def test_any_answer_pays_active_characters_once(client, player):
    session = make_session(player.club, timezone.now() + timedelta(hours=1))
    active = [make_character(player), make_character(player)]
    make_character(player, archived_at=timezone.now())
    make_character(player, died_on=timezone.localdate())

    answer(client, session, "no")
    answer(client, session, "yes")
    answer(client, session, "maybe")
    session.cancelled = True
    session.save(update_fields=["cancelled"])
    pay_due_rsvp_points(player.club)

    entries = list(DowntimePointEntry.objects.order_by("character_id"))
    assert [entry.character_id for entry in entries] == [character.pk for character in active]
    assert all(entry.delta == 1 and entry.kind == "award" for entry in entries)
    assert all(entry.note.startswith("RSVP award:") for entry in entries)
    assert all(entry.source == f"play_session_rsvp:{session.pk}" for entry in entries)


@pytest.mark.story("U784")
def test_job_pays_later_answer_when_first_session_ends(client, player):
    now = timezone.now()
    first = make_session(player.club, now + timedelta(hours=1), now + timedelta(hours=2))
    next_start = now + timedelta(hours=3)
    later = make_session(player.club, next_start)
    tied = make_session(player.club, next_start)
    skipped = make_session(player.club, now + timedelta(minutes=30))
    skipped.cancelled = True
    skipped.save(update_fields=["cancelled"])
    make_character(player)
    answer(client, later, "maybe")
    answer(client, tied, "yes")
    assert not DowntimePointEntry.objects.exists()

    job = dict(registered_jobs())["rsvp_points"]
    job(now=first.starts_at)
    assert not DowntimePointEntry.objects.exists()

    other_club = Club.objects.create(name="Other club", slug="other-rsvp-club")
    other_member = Membership.objects.create(club=other_club, user=player.user)
    other_session = make_session(other_club, next_start)
    make_character(other_member)
    PlayerRSVP.objects.create(session=other_session, member=other_member, answer="no")

    job(now=first.ends_at)
    job(now=first.ends_at)
    assert set(SessionRsvpAward.objects.values_list("session_id", flat=True)) == {
        later.pk,
        tied.pk,
        other_session.pk,
    }
    assert DowntimePointEntry.objects.count() == 3


@pytest.mark.story("U784")
def test_gm_answer_after_start_does_not_pay(client, player):
    now = timezone.now()
    session = make_session(player.club, now - timedelta(minutes=5), now + timedelta(hours=1))
    gm = User.objects.create_user(email="rsvp-gm@example.com")
    Membership.objects.create(club=player.club, user=gm, is_game_master=True)
    make_character(player)
    client.force_login(gm)

    url = reverse("play_sessions:rsvp_for", args=[player.club.slug, session.pk])
    assert client.post(url, {"member": player.pk, "answer": "yes"}).status_code == 302
    assert PlayerRSVP.objects.get(session=session, member=player).points_paid_at is None
    assert not DowntimePointEntry.objects.exists()


@pytest.mark.story("U784")
def test_new_character_only_receives_paid_upcoming_awards(client, player):
    now = timezone.now()
    past = make_session(player.club, now - timedelta(hours=1))
    cancelled = make_session(player.club, now + timedelta(minutes=30))
    answer(client, cancelled, "no")
    cancelled.cancelled = True
    cancelled.save(update_fields=["cancelled"])
    upcoming = make_session(player.club, now + timedelta(hours=1))
    later = make_session(player.club, now + timedelta(hours=2))
    PlayerRSVP.objects.create(session=past, member=player, answer="yes", points_paid_at=now)
    answer(client, later, "yes")
    answer(client, upcoming, "maybe")
    assert PlayerRSVP.objects.get(session=upcoming, member=player).points_paid_at
    assert not DowntimePointEntry.objects.exists()

    SessionSettings.objects.create(club=player.club, rsvp_points=3)
    character = make_character(player)
    entry = DowntimePointEntry.objects.get(character=character)
    assert entry.source == f"play_session_rsvp:{upcoming.pk}"
    assert entry.delta == 3


@pytest.mark.story("U784")
def test_held_rsvp_award_pays_once_even_after_cancellation(client, player):
    session = make_session(player.club, timezone.now() + timedelta(hours=1))
    character = make_character(player)
    set_feature(player.club, "downtime", False)
    answer(client, session, "maybe")
    assert not DowntimePointEntry.objects.exists()
    row = SessionRsvpAward.objects.get(session=session, character=character)
    assert (row.points, row.held_points) == (0, 1)

    session.cancelled = True
    session.save(update_fields=["cancelled"])
    turn_downtime_on(player.club)
    set_feature(player.club, "downtime", False)
    turn_downtime_on(player.club)
    row.refresh_from_db()
    assert (row.points, row.held_points) == (1, None)
    assert DowntimePointEntry.objects.get(character=character).delta == 1


@pytest.mark.story("U784")
def test_email_answer_pays(client, player):
    session = make_session(player.club, timezone.now() + timedelta(hours=1))
    character = make_character(player)
    token = issue(
        purpose="rsvp",
        user=player.user,
        club=player.club,
        ttl=timedelta(minutes=30),
        extra={"session_id": session.pk, "member_id": player.pk, "answer": "maybe"},
    )
    url = reverse("mail_public:email_rsvp", args=[token])
    assert client.post(url).status_code == 200
    assert DowntimePointEntry.objects.get(character=character).delta == 1


@pytest.mark.story("U785")
def test_zero_points_leaves_answer_unpaid(client, player):
    session = make_session(player.club, timezone.now() + timedelta(hours=1))
    settings = SessionSettings.objects.create(club=player.club, rsvp_points=0)
    character = make_character(player)
    answer(client, session, "yes")
    assert PlayerRSVP.objects.get(session=session, member=player).points_paid_at is None
    assert not DowntimePointEntry.objects.exists()

    settings.rsvp_points = 2
    settings.save(update_fields=["rsvp_points"])
    pay_due_rsvp_points(player.club)
    assert DowntimePointEntry.objects.get(character=character).delta == 2


@pytest.mark.story("U785")
def test_session_settings_form_validates_and_saves_rsvp_points(client, player):
    player.is_club_admin = True
    player.save(update_fields=["is_club_admin"])
    url = reverse("play_sessions:settings", args=[player.club.slug])
    response = client.get(url)
    assert response.status_code == 200
    assert response.context["form"]["rsvp_points"].value() == 1
    assert SessionSettings.objects.get(club=player.club).award_points == 0

    for invalid in ("-1", "11"):
        response = client.post(url, {"award_points": "0", "rsvp_points": invalid})
        assert "rsvp_points" in response.context["form"].errors

    assert client.post(url, {"award_points": "0", "rsvp_points": "7"}).status_code == 302
    assert SessionSettings.objects.get(club=player.club).rsvp_points == 7
    assert client.post(url, {"award_points": "2"}).status_code == 302
    assert SessionSettings.objects.get(club=player.club).rsvp_points == 7


@pytest.mark.story("U785")
def test_new_club_attendance_default_preserves_existing_values(player):
    seed_new_club(player.club)
    settings = SessionSettings.objects.get(club=player.club)
    assert settings.award_points == 5
    settings.award_points = 0
    settings.save(update_fields=["award_points"])
    seed_new_club(player.club)
    settings.refresh_from_db()
    assert settings.award_points == 0


@pytest.mark.story("U966")
def test_htmx_card_answer_pays_points(client, player):
    session = make_session(player.club, timezone.now() + timedelta(hours=1))
    character = make_character(player)
    url = reverse("play_sessions:rsvp_set", args=[player.club.slug, session.pk])
    response = client.post(
        url,
        {"answer": "yes"},
        HTTP_HX_REQUEST="true",
        HTTP_HX_TARGET=f"coming-up-rsvp-{session.pk}",
    )
    assert response.status_code == 200
    session.cancelled = True
    session.save(update_fields=["cancelled"])
    pay_due_rsvp_points(player.club)
    entries = list(DowntimePointEntry.objects.all())
    assert [entry.character_id for entry in entries] == [character.pk]


@pytest.mark.story("U990")
def test_rsvp_for_bad_answer_says_what_to_do(client, player):
    now = timezone.now()
    session = make_session(player.club, now + timedelta(hours=1))
    gm = User.objects.create_user(email="rsvp-msg-gm@example.com")
    Membership.objects.create(club=player.club, user=gm, is_game_master=True)
    client.force_login(gm)
    url = reverse("play_sessions:rsvp_for", args=[player.club.slug, session.pk])
    response = client.post(url, {"member": player.pk, "answer": "bogus"}, follow=True)
    assert "The RSVP did not save. Pick a player and an answer, then try again." in (
        response.content.decode()
    )


@pytest.mark.story("U990")
def test_rsvp_set_bad_answer_says_what_to_do(client, player):
    session = make_session(player.club, timezone.now() + timedelta(hours=1))
    client.force_login(player.user)
    url = reverse("play_sessions:rsvp_set", args=[player.club.slug, session.pk])
    response = client.post(url, {"answer": "bogus"})
    assert response.status_code == 400
    assert response.content.decode() == (
        "Your RSVP did not save. Reload the page and pick your answer again."
    )


def htmx_answer(client, session, value, **extra):
    url = reverse("play_sessions:rsvp_set", args=[session.club.slug, session.pk])
    response = client.post(url, {"answer": value}, HTTP_HX_REQUEST="true", **extra)
    assert response.status_code == 200
    return json.loads(response["HX-Trigger"])["toast"]["message"]


@pytest.mark.story("U1320")
def test_toast_names_the_point_when_the_answer_pays(client, player):
    session = make_session(player.club, timezone.now() + timedelta(hours=1))
    make_character(player)
    points = SessionSettings.objects.get_or_create(club=player.club)[0].rsvp_points
    word = "point" if points == 1 else "points"
    expected = f"Your RSVP is saved. You got {points} downtime {word}."
    assert htmx_answer(client, session, "yes") == expected


@pytest.mark.story("U1321")
def test_toast_keeps_old_text_when_nothing_is_paid(client, player):
    session = make_session(player.club, timezone.now() + timedelta(hours=1))
    make_character(player)
    htmx_answer(client, session, "yes")
    assert htmx_answer(client, session, "no") == "Your RSVP has been saved."


@pytest.mark.story("U1321")
def test_toast_keeps_old_text_when_the_point_is_held(client, player):
    set_feature(player.club, "downtime", False)
    session = make_session(player.club, timezone.now() + timedelta(hours=1))
    make_character(player)
    assert htmx_answer(client, session, "yes") == "Your RSVP has been saved."


@pytest.mark.story("U1321")
def test_gm_answering_for_a_member_keeps_old_text(client, player):
    gm = Membership.objects.create(
        club=player.club,
        user=User.objects.create_user(email="rsvp-toast-gm@example.com"),
        is_game_master=True,
    )
    client.force_login(gm.user)
    session = make_session(player.club, timezone.now() + timedelta(hours=1))
    make_character(player)
    url = reverse("play_sessions:rsvp_set", args=[player.club.slug, session.pk])
    response = client.post(url, {"answer": "yes", "member": player.pk}, HTTP_HX_REQUEST="true")
    assert json.loads(response["HX-Trigger"])["toast"]["message"] == "Your RSVP has been saved."


@pytest.mark.story("U1320")
def test_pay_due_returns_points_paid_per_member(client, player):
    session = make_session(player.club, timezone.now() + timedelta(hours=1))
    make_character(player)
    PlayerRSVP.objects.create(session=session, member=player, answer="yes")
    points = SessionSettings.objects.get_or_create(club=player.club)[0].rsvp_points
    assert pay_due_rsvp_points(player.club) == {player.pk: points}
    assert pay_due_rsvp_points(player.club) == {}
