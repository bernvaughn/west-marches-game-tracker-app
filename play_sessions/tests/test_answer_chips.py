"""Character chips on the manager Answers card: three at most, the rest behind "+N more"."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from play_sessions.models import PlayerRSVP, PlaySession
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2380")]


def _setup(client, names):
    club = Club.objects.create(name="Chip Club", slug="chip-club", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    player_user = User.objects.create_user(
        email="p@test.com", password="pass12345678", display_name="Pat"
    )
    player = Membership.objects.create(user=player_user, club=club)
    session = PlaySession.objects.create(
        club=club, title="S", starts_at=timezone.now() + timedelta(days=1)
    )
    PlayerRSVP.objects.create(
        session=session, member=player, answer=PlayerRSVP.Answer.YES, answered_by=player_user
    )
    for name in names:
        Character.objects.create(club=club, owner=player, name=name)
    client.force_login(gm_user)
    url = reverse("play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk})
    content = client.get(url).content.decode()
    start = content.find('id="rsvp-section"')
    return content[start : content.find("</section>", start)]


def test_four_characters_show_three_chips_and_more(client):
    html = _setup(client, ["Aaa", "Bbb", "Ccc", "Ddd"])
    before_more, _, inside = html.partition('<details class="wm-answer-more"')
    assert before_more.count('class="wm-badge wm-answer-chip"') == 3
    assert "+1 more</summary>" in inside
    assert 'aria-label="Show 1 more character"' in inside
    assert "Ddd" in inside
    assert "Ddd" not in before_more
    assert before_more.index("Aaa") < before_more.index("Bbb") < before_more.index("Ccc")


def test_three_characters_have_no_more_chip(client):
    html = _setup(client, ["Aaa", "Bbb", "Ccc"])
    assert html.count('class="wm-badge wm-answer-chip"') == 3
    assert "wm-answer-more" not in html
    assert "more</summary>" not in html


def test_no_character_shows_only_the_name(client):
    html = _setup(client, [])
    assert "wm-answer-chips" not in html
    assert "Pat" in html


def test_long_name_chip_has_full_name_title(client):
    name = "Sir Bartholomew Featherstonehaugh the Third"
    html = _setup(client, [name])
    assert f'title="{name}"' in html
