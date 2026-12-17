"""Tests for the Achievements section of the post-session newsletter issue."""

import datetime as dt

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import Club, Membership
from achievements.models import CharacterAchievement
from newsletter import post_content
from newsletter.core import to_club_local
from newsletter.document import display_document, freeze
from player_characters.models import Character

pytestmark = pytest.mark.story("U538")


def _day(club, session):
    return to_club_local(club, session.starts_at).date()


def _char(club, owner, name="Aria"):
    return Character.objects.create(club=club, owner=owner, name=name)


def _row(club, character, day, **kw):
    kw.setdefault("key", "first-steps")
    return CharacterAchievement.objects.create(club=club, character=character, earned_on=day, **kw)


def _section(doc, key):
    return next(s for s in doc["sections"] if s["key"] == key)


def _url(club, session):
    return reverse(
        "newsletter:post_edit", kwargs={"club_slug": club.slug, "session_pk": session.pk}
    )


@pytest.mark.django_db
def test_build_lists_achievement_after_awards(issue, nl_club, nl_gm, nl_session):
    day = _day(nl_club, nl_session)
    row = _row(nl_club, _char(nl_club, nl_gm), day)
    doc = post_content.build(issue)
    keys = [s["key"] for s in doc["sections"]]
    assert keys.index("achievements") == keys.index("awards") + 1
    sec = _section(doc, "achievements")
    assert sec["heading"] == "Achievements"
    (it,) = sec["items"]
    assert it["key"] == f"achievement:{row.pk}"
    assert it["title"] == row.display_title
    assert it["detail"] == f"Aria earned {row.display_title}"


@pytest.mark.django_db
def test_gm_given_row_shows_note(issue, nl_club, nl_gm, nl_session):
    day = _day(nl_club, nl_session)
    _row(
        nl_club,
        _char(nl_club, nl_gm),
        day,
        key="",
        title="Survived",
        note="At 1 HP",
        given_by=nl_gm,
    )
    (it,) = _section(post_content.build(issue), "achievements")["items"]
    assert it["title"] == "Survived"
    assert it["detail"] == "Aria earned Survived: At 1 HP"


@pytest.mark.django_db
def test_backfilled_other_day_other_club_left_out(issue, nl_club, nl_gm, nl_session):
    day = _day(nl_club, nl_session)
    char = _char(nl_club, nl_gm)
    _row(nl_club, char, day, backfilled=True)
    _row(nl_club, char, day - dt.timedelta(days=1), key="", title="Yesterday")
    other = Club.objects.create(name="Other", slug="other")
    other_owner = Membership.objects.create(user=nl_gm.user, club=other)
    other_char = Character.objects.create(club=other, owner=other_owner, name="Zed")
    _row(other, other_char, day)
    assert _section(post_content.build(issue), "achievements")["items"] == []


@pytest.mark.django_db
def test_uses_club_local_day(issue, nl_club, nl_gm, nl_session):
    nl_club.timezone = "Pacific/Auckland"
    nl_club.save()
    nl_session.starts_at = dt.datetime(2026, 12, 18, 12, 0, tzinfo=dt.UTC)
    nl_session.ends_at = nl_session.starts_at + dt.timedelta(hours=4)
    nl_session.save()
    local = _day(nl_club, nl_session)
    utc = nl_session.starts_at.astimezone(dt.UTC).date()
    assert local != utc
    char = _char(nl_club, nl_gm)
    keep = _row(nl_club, char, local, key="", title="Local")
    _row(nl_club, char, utc, key="", title="Utc")
    issue = type(issue).objects.get(pk=issue.pk)
    (it,) = _section(post_content.build(issue), "achievements")["items"]
    assert it["key"] == f"achievement:{keep.pk}"


@pytest.mark.django_db
def test_editor_lists_drops_and_keeps(issue, nl_club, nl_gm, nl_session):
    row = _row(nl_club, _char(nl_club, nl_gm), _day(nl_club, nl_session))
    key = f"achievement:{row.pk}"
    client = Client()
    client.force_login(nl_gm.user)
    url = _url(nl_club, nl_session)
    assert row.display_title in client.get(url).content.decode()

    client.post(url, {"drop_achievement": key})
    issue.refresh_from_db()
    assert key in issue.selection["dropped"]
    assert _section(post_content.build(issue), "achievements")["items"] == []

    client.post(url, {"keep_achievement": key})
    issue.refresh_from_db()
    assert key not in issue.selection["dropped"]
    assert len(_section(post_content.build(issue), "achievements")["items"]) == 1


@pytest.mark.django_db
def test_drop_without_prefix_changes_nothing(issue, nl_club, nl_gm, nl_session):
    client = Client()
    client.force_login(nl_gm.user)
    client.post(_url(nl_club, nl_session), {"drop_achievement": "death:1"})
    issue.refresh_from_db()
    assert "death:1" not in (issue.selection or {}).get("dropped", [])


@pytest.mark.django_db
def test_member_cannot_edit(issue, nl_club, nl_member, nl_session):
    client = Client()
    client.force_login(nl_member.user)
    assert client.get(_url(nl_club, nl_session)).status_code == 403


@pytest.mark.django_db
def test_frozen_issue_keeps_text(issue, nl_club, nl_gm, nl_session):
    row = _row(nl_club, _char(nl_club, nl_gm), _day(nl_club, nl_session))
    freeze(issue, nl_gm.user)
    key = f"achievement:{row.pk}"
    row.delete()
    (it,) = _section(display_document(issue), "achievements")["items"]
    assert it["key"] == key
