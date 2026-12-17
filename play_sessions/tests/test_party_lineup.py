"""Tests for the "Likely party" section on the session page."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from play_sessions.models import AttendanceHint, PlayerRSVP, PlaySession, SessionAttendance
from play_sessions.services_lineup import level_range_label, role_for
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U524")]

YES = PlayerRSVP.Answer.YES
MAYBE = PlayerRSVP.Answer.MAYBE


def _club():
    club = Club.objects.create(name="Lineup Club", slug="lineup-club", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pass12345678")
    gm = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    session = PlaySession.objects.create(
        club=club, title="S", starts_at=timezone.now() + timezone.timedelta(days=1)
    )
    return club, gm, session


def _member(club, n, answer=YES, session=None):
    user = User.objects.create_user(email=f"p{n}@test.com", password="pass12345678")
    member = Membership.objects.create(user=user, club=club)
    if session is not None and answer is not None:
        PlayerRSVP.objects.create(session=session, member=member, answer=answer, answered_by=user)
    return member


def _char(club, owner, name, char_class="", level=None, **kw):
    return Character.objects.create(
        name=name, club=club, owner=owner, char_class=char_class, level=level, **kw
    )


def _get(client, user, club, session):
    client.force_login(user)
    return client.get(
        reverse("play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk})
    )


def _section(response):
    html = response.content.decode()
    start = html.find('id="section-lineup"')
    if start == -1:
        return None
    return html[start : html.find("</section>", start)]


def test_card_per_yes_member_for_player_and_gm(client):
    club, gm, session = _club()
    m = _member(club, 1, session=session)
    _char(club, m, "Aria", "Fighter", 3)
    _char(club, m, "Wren", "Wizard", 5)
    for user in (m.user, gm.user):
        section = _section(_get(client, user, club, session))
        assert section is not None
        for text in ("Aria", "Wren", "Fighter", "Wizard", "Front line", "Caster", "Levels 3–5"):
            assert text in section
        assert "A preview." in section


def test_hint_narrows_card(client):
    club, gm, session = _club()
    m = _member(club, 1, session=session)
    aria = _char(club, m, "Aria", "Fighter", 3)
    _char(club, m, "Wren", "Wizard", 5)
    AttendanceHint.objects.create(session=session, character=aria)
    section = _section(_get(client, m.user, club, session))
    assert "Aria" in section
    assert "Wren" not in section


def test_hidden_cases(client):
    club, gm, session = _club()
    m = _member(club, 1, answer=MAYBE, session=session)
    c = _char(club, m, "Aria", "Fighter", 3)
    assert _section(_get(client, m.user, club, session)) is None
    PlayerRSVP.objects.filter(member=m).update(answer=YES)
    assert _section(_get(client, m.user, club, session)) is not None
    SessionAttendance.objects.create(session=session, character=c, played=True)
    assert _section(_get(client, m.user, club, session)) is None
    session.attendance.all().delete()
    PlaySession.objects.filter(pk=session.pk).update(cancelled=True)
    assert _section(_get(client, m.user, club, session)) is None


@pytest.mark.parametrize(
    ("name", "role"),
    [
        ("Barbarian", "Front line"),
        ("Fighter", "Front line"),
        ("Paladin", "Front line"),
        ("Bard", "Support"),
        ("Cleric", "Support"),
        ("Druid", "Support"),
        ("Monk", "Striker"),
        ("Ranger", "Striker"),
        ("Rogue", "Striker"),
        ("Sorcerer", "Caster"),
        ("Warlock", "Caster"),
        ("Wizard", "Caster"),
        ("fighter", "Front line"),
        ("Artificer", "Flexible"),
        ("", "Flexible"),
    ],
)
def test_role_map(name, role):
    club, _gm, _session = _club()
    assert role_for(_char(club, _gm, "X", name)) == role


def test_level_labels():
    assert level_range_label([None]) == "Level ?"
    assert level_range_label([4]) == "Level 4"
    assert level_range_label([2, None, 6]) == "Levels 2–6"


def test_unknown_level_header_and_maybe(client):
    club, gm, session = _club()
    a = _member(club, 1, session=session)
    b = _member(club, 2, session=session)
    m = _member(club, 3, answer=MAYBE, session=session)
    _char(club, a, "Aria", "Fighter", 2)
    _char(club, b, "Wren", "Cleric", 6)
    _char(club, m, "Maybe Guy", "Rogue", 4)
    _char(club, _member(club, 4, session=session), "Nolevel", "Wizard")
    section = _section(_get(client, a.user, club, session))
    assert "Levels 2–6 · 1 front line, 1 support, 1 caster" in section
    assert "Level ?" in section
    assert "Maybe Guy" not in section
    assert "1 maybe" in section


def test_dead_archived_and_deactivated_never_show(client):
    club, gm, session = _club()
    m = _member(club, 1, session=session)
    _char(club, m, "Aria", "Fighter", 3)
    _char(club, m, "Ghost", "Rogue", 3, died_on=timezone.now().date())
    _char(club, m, "Shelved", "Rogue", 3, archived_at=timezone.now())
    gone = _member(club, 2, session=session)
    _char(club, gone, "Departed", "Wizard", 3)
    gone.deactivated_at = timezone.now()
    gone.save()
    section = _section(_get(client, m.user, club, session))
    assert "Aria" in section
    for name in ("Ghost", "Shelved", "Departed"):
        assert name not in section


def test_query_count_is_flat():
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from play_sessions.services_lineup import party_lineup

    club, gm, session = _club()

    def add(n):
        m = _member(club, n, session=session)
        c = _char(club, m, f"C{n}", "Fighter", 5)
        return c

    add(1)
    add(2)
    with CaptureQueriesContext(connection) as small:
        party_lineup(session)
    for n in range(3, 8):
        add(n)
    with CaptureQueriesContext(connection) as big:
        party_lineup(session)
    assert len(big) == len(small)


def test_other_club_gets_404(client):
    club, gm, session = _club()
    other = Club.objects.create(name="Other", slug="other", timezone="UTC")
    user = User.objects.create_user(email="x@test.com", password="pass12345678")
    Membership.objects.create(user=user, club=other)
    client.force_login(user)
    url = reverse("play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk})
    assert client.get(url).status_code == 404
