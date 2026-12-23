"""Tests for downtime and ending suggestions in the pre-session newsletter."""

from datetime import UTC, date, datetime

import pytest
from django.urls import reverse

from accounts.features import set_feature
from downtime.models import DowntimeAction
from newsletter.access import get_or_create_draft
from newsletter.models import NewsletterIssue
from newsletter.pre_content import build, suggestions
from play_sessions.models import PlaySession
from quests.models import Quest

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1013")]

PREV = date(2027, 3, 1)
DAY = date(2027, 3, 15)
NEXT = date(2027, 4, 12)


def _day(offset_from, days=0):
    from datetime import timedelta

    return offset_from + timedelta(days=days)


def _session(club, day, cancelled=False):
    return PlaySession.objects.create(
        club=club,
        title="S",
        starts_at=datetime(day.year, day.month, day.day, 18, 0, tzinfo=UTC),
        cancelled=cancelled,
    )


@pytest.fixture
def club(nl_club):
    nl_club.timezone = "UTC"
    nl_club.save(update_fields=["timezone"])
    set_feature(nl_club, "downtime", True)
    set_feature(nl_club, "quests", True)
    return nl_club


def _issue(session):
    issue, _ = get_or_create_draft(session, "pre")
    return issue


def _keys(group):
    return [it["key"] for it in group]


def _action(club, name, **kw):
    return DowntimeAction.objects.create(club=club, name=name, **kw)


def test_new_downtime_window(club):
    _session(club, PREV)
    session = _session(club, DAY)
    ok = _action(club, "Ok", start_date=_day(PREV, 1))
    on_day = _action(club, "OnDay", start_date=DAY)
    _action(club, "OnPrev", start_date=PREV)
    _action(club, "After", start_date=_day(DAY, 1))
    _action(club, "Undated")
    _action(club, "Held", start_date=_day(PREV, 2), held_by_goal=True)
    assert _keys(suggestions(_issue(session))["downtime"]) == [
        f"downtime:{ok.pk}",
        f"downtime:{on_day.pk}",
    ]


def test_new_downtime_without_previous_session(club):
    session = _session(club, DAY)
    old = _action(club, "Old", start_date=date(2020, 1, 1))
    _action(club, "After", start_date=_day(DAY, 1))
    assert _keys(suggestions(_issue(session))["downtime"]) == [f"downtime:{old.pk}"]


def test_ending_with_next_session(club):
    session = _session(club, DAY)
    _session(club, NEXT)
    on_day = _action(club, "OnDay", end_date=DAY)
    last = Quest.objects.create(club=club, name="Last", end_date=_day(NEXT, -1))
    _action(club, "OnNext", end_date=NEXT)
    _action(club, "Before", end_date=_day(DAY, -1))
    _action(club, "Held", end_date=DAY, held_by_goal=True)
    Quest.objects.create(club=club, name="HeldQ", end_date=DAY, held_by_goal=True)
    assert _keys(suggestions(_issue(session))["ending"]) == [
        f"ending:downtime:{on_day.pk}",
        f"ending:quest:{last.pk}",
    ]


def test_ending_without_next_session_uses_28_days(club):
    session = _session(club, DAY)
    _session(club, NEXT, cancelled=True)
    inside = _action(club, "In", end_date=_day(DAY, 27))
    _action(club, "Out", end_date=_day(DAY, 28))
    assert _keys(suggestions(_issue(session))["ending"]) == [f"ending:downtime:{inside.pk}"]


def test_feature_switches(club):
    session = _session(club, DAY)
    act = _action(club, "A", start_date=DAY, end_date=DAY)
    quest = Quest.objects.create(club=club, name="Q", end_date=DAY)
    issue = _issue(session)

    set_feature(club, "downtime", False)
    sections = {s["key"]: s for s in build(issue)["sections"]}
    assert "downtime" not in sections
    assert _keys(sections["ending"]["items"]) == [f"ending:quest:{quest.pk}"]
    assert suggestions(issue)["downtime"] == []

    set_feature(club, "downtime", True)
    set_feature(club, "quests", False)
    sections = {s["key"]: s for s in build(issue)["sections"]}
    assert _keys(sections["ending"]["items"]) == [f"ending:downtime:{act.pk}"]
    assert _keys(sections["downtime"]["items"]) == [f"downtime:{act.pk}"]

    set_feature(club, "downtime", False)
    sections = {s["key"]: s for s in build(issue)["sections"]}
    assert "ending" not in sections
    assert suggestions(issue)["ending"] == []


def test_editor_drop_and_keep(client, club, nl_gm):
    session = _session(club, DAY)
    act = _action(club, "Fishing", start_date=DAY)
    quest = Quest.objects.create(club=club, name="Dragon", end_date=DAY)
    client.force_login(nl_gm.user)
    url = reverse("newsletter:pre_edit", kwargs={"club_slug": club.slug, "session_pk": session.pk})
    page = client.get(url).content.decode()
    assert "New downtime actions" in page
    assert "Ending soon" in page

    keys = [f"downtime:{act.pk}", f"ending:quest:{quest.pk}"]
    for key in keys:
        assert client.post(url, {"action": "drop", "key": key}).status_code == 302
    issue = NewsletterIssue.objects.get(session=session, kind="pre")
    built = {it["key"] for s in build(issue)["sections"] for it in s["items"]}
    assert not built & set(keys)
    assert set(keys) <= {it["key"] for g in suggestions(issue).values() for it in g}
    assert "Keep" in client.get(url).content.decode()

    client.post(url, {"action": "keep", "key": keys[0]})
    issue.refresh_from_db()
    built = {it["key"] for s in build(issue)["sections"] for it in s["items"]}
    assert keys[0] in built
