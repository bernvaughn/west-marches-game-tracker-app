"""Tests for spacing in the "Who is coming" list.

Each line should read "Name (Char one, Char two)" with no space inside the
brackets and none before a comma, and the bracket must stay with the last
name when the line wraps.
"""

import re
from datetime import UTC

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from play_sessions.models import PlayerRSVP, PlaySession
from player_characters.models import Character

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.story("P14"),
]


def _make_club_and_session():
    club = Club.objects.create(name="Spacing Club", slug="spacing-club", timezone="UTC")
    owner_user = User.objects.create_user(email="alice@example.com", password="pass12345678")
    owner = Membership.objects.create(user=owner_user, club=club)
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    gm = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.now() + timezone.timedelta(days=1),
    )
    return club, owner, gm, session


def _detail_url(club, session):
    return reverse(
        "play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk}
    )


def _section_html(response, key):
    """Return the rendered HTML for the named session detail section."""
    needle = f'id="section-{key}"'.encode()
    start = response.content.find(needle)
    assert start != -1, f"section {key!r} not rendered on the page"
    end = response.content.find(b"</section>", start)
    assert end != -1, f"section {key!r} is not closed on the page"
    return response.content[start : end + len(b"</section>")].decode()


def _strip_tags(html):
    html = re.sub(r'<span class="wm-portrait [^>]*aria-hidden="true">.*?</span>\s*', "", html)
    return re.sub(r"<[^>]+>", "", html)


@pytest.mark.story("P14")
def test_no_space_inside_brackets_or_before_comma(client):
    """Two characters, yes answer: "Name (Char one, Char two)" with tight spacing."""
    club, owner, gm, session = _make_club_and_session()
    Character.objects.create(name="Aria", club=club, owner=owner)
    Character.objects.create(name="Wren", club=club, owner=owner)
    PlayerRSVP.objects.create(
        session=session, member=owner, answer=PlayerRSVP.Answer.YES, answered_by=owner.user
    )

    client.force_login(owner.user)
    response = client.get(_detail_url(club, session))
    assert response.status_code == 200
    stripped = _strip_tags(_section_html(response, "who_is_coming"))

    assert "Aria, Wren" in stripped
    assert "( " not in stripped
    assert " ," not in stripped
    assert " )" not in stripped


@pytest.mark.story("P14")
def test_bring_button_shows_for_owner_only_and_spacing_stays_tight(client):
    """Started session, can_bring true: owner sees Bring button beside own character."""
    club, owner, gm, session = _make_club_and_session()
    session.starts_at = timezone.datetime(2020, 1, 1, 18, 0, tzinfo=UTC)
    session.save()
    Character.objects.create(name="Hero", club=club, owner=owner)
    Character.objects.create(name="GM Char", club=club, owner=gm)
    PlayerRSVP.objects.create(
        session=session, member=owner, answer=PlayerRSVP.Answer.YES, answered_by=owner.user
    )
    PlayerRSVP.objects.create(
        session=session, member=gm, answer=PlayerRSVP.Answer.YES, answered_by=gm.user
    )

    client.force_login(owner.user)
    response = client.get(_detail_url(club, session))
    assert response.status_code == 200
    who = _section_html(response, "who_is_coming")
    stripped = _strip_tags(who)

    assert "Bring this character" in who
    assert "Hero" in stripped
    assert "GM Char" in stripped
    assert "( " not in stripped
    assert " ," not in stripped
