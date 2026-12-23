from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, Message
from pets.models import Pet
from play_sessions.models import AttendanceChange, PlaySession, SessionAttendance
from player_characters.models import Character
from rewards.models import RewardGrant, RewardRequest

pytestmark = [pytest.mark.story("U955"), pytest.mark.django_db]

NAMELESS = "nameless@example.com"


@pytest.fixture
def nameless(club):
    user = get_user_model().objects.create_user(NAMELESS, password="pw", display_name="")
    Membership.objects.create(user=user, club=club)
    return user


@pytest.fixture
def nameless_char(club, nameless):
    owner = Membership.objects.get(user=nameless, club=club)
    return Character.objects.create(club=club, owner=owner, name="Nobody")


@pytest.fixture
def played_session(club, nameless_char):
    session = PlaySession.objects.create(
        club=club, title="Goblin cave", starts_at=timezone.now() - timedelta(days=1)
    )
    SessionAttendance.objects.create(session=session, character=nameless_char, played=True)
    return session


@pytest.fixture
def reward_request(club, nameless_char, played_session):
    message = Message.objects.create(
        club=club,
        sender=nameless_char.owner,
        character=nameless_char,
        body="Rewards earned in play.",
        kind=Message.Kind.REWARD_REQUEST,
    )
    return RewardRequest.objects.create(
        club=club, message=message, character=nameless_char, session=played_session
    )


def body(response):
    assert response.status_code == 200
    return response.content.decode()


def page_url(name, club, **objects):
    """Resolve each page's URL from the fixtures it needs."""
    if name == "attendance":
        return reverse("play_sessions:attendance", args=[club.slug, objects["session"].pk])
    if name == "table_sheets":
        return reverse("play_tracker:table_sheets", args=[club.slug])
    if name == "slips":
        return reverse("characters:slips", args=[club.slug])
    if name == "points":
        return reverse("downtime:points_award", args=[club.slug])
    if name == "pets":
        return reverse("pets:manage", args=[club.slug])
    if name == "bulk_award":
        return reverse("characters:bulk_award", args=[club.slug])
    if name == "grant":
        return reverse("rewards:grant", args=[club.slug, objects["rr"].pk])
    raise AssertionError(name)


@pytest.fixture
def pages_ready(club, nameless, nameless_char, played_session, reward_request):
    AttendanceChange.objects.create(
        session=played_session,
        character=nameless_char,
        old_played=False,
        new_played=True,
        changed_by=nameless,
    )
    Pet.objects.create(character=nameless_char, name="Rex", kind="dog", symbol="d")
    return {"session": played_session, "rr": reward_request}


PAGES = ["attendance", "table_sheets", "slips", "points", "pets", "bulk_award", "grant"]


@pytest.mark.parametrize("page", PAGES)
def test_gm_page_hides_email(page, login, club, game_master, pages_ready):
    html = body(login(game_master).get(page_url(page, club, **pages_ready)))
    assert NAMELESS not in html
    assert "Member" in html


@pytest.mark.parametrize("page", PAGES)
def test_admin_page_shows_email(page, login, club, club_admin, pages_ready):
    html = body(login(club_admin).get(page_url(page, club, **pages_ready)))
    assert NAMELESS in html


def test_owner_sees_own_email_on_slips(login, club, nameless, nameless_char):
    html = body(login(nameless).get(page_url("slips", club)))
    assert NAMELESS in html


def test_owner_sees_own_email_on_table_sheets(login, club, nameless, nameless_char):
    html = body(login(nameless).get(page_url("table_sheets", club)))
    assert NAMELESS in html


def test_decided_grant_hides_granter_email_from_gm(
    login, club, game_master, nameless, reward_request
):
    reward_request.message.status = Message.Status.HANDLED
    reward_request.message.save()
    RewardGrant.objects.create(
        request=reward_request,
        character=reward_request.character,
        session=reward_request.session,
        created_by=nameless,
    )
    # The asker is nameless too; the email must not show anywhere.
    html = body(login(game_master).get(page_url("grant", club, rr=reward_request)))
    assert NAMELESS not in html


def test_rsvp_select_tells_nameless_members_apart(login, club, game_master, nameless_char):
    other = get_user_model().objects.create_user("other-nameless@example.com", display_name="")
    owner = Membership.objects.create(user=other, club=club)
    Character.objects.create(club=club, owner=owner, name="Somebody")
    session = PlaySession.objects.create(
        club=club, title="Future", starts_at=timezone.now() + timedelta(days=3)
    )
    url = reverse("play_sessions:session_detail", args=[club.slug, session.pk])
    html = body(login(game_master).get(url))
    assert NAMELESS not in html
    assert "other-nameless@example.com" not in html
    assert "Member — Nobody" in html
    assert "Member — Somebody" in html
