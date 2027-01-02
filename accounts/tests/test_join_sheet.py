from datetime import UTC, date, datetime, timedelta

import pytest

from accounts import invites, join_sheet
from accounts.models import ClubPosterSettings, Membership
from downtime.models import DowntimeAction, DowntimeEntry
from play_sessions.models import PlaySession
from player_characters.models import Character
from quests.models import Quest, QuestCompletion
from shops.models import Shop

pytestmark = pytest.mark.story("U2468")

TODAY = date(2027, 1, 1)
NOW = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def link(club, club_admin):
    return invites.create_link(club, created_by=club_admin, label="Flyer")


def action(club, name, **kw):
    a = DowntimeAction.objects.create(club=club, name=name, **kw)
    DowntimeEntry.objects.create(action=a, label="Found a coin")
    return a


def cell_map(sheet):
    return {c.key: c for c in sheet.cells}


def full_club(club):
    action(club, "Fish")
    Quest.objects.create(club=club, name="Rats")
    Shop.objects.create(club=club, name="Emporium")


def test_everything_on(club, link):
    full_club(club)
    join_sheet.save_choices(club, tagline="  Friendly   games  ", examples={})
    sheet = join_sheet.build(club, link, NOW)
    assert sheet.tagline == "Friendly games"
    assert [c.key for c in sheet.cells] == ["downtime", "quests", "shops", "grow"]
    cells = cell_map(sheet)
    assert cells["downtime"].example == "Fish"
    assert cells["quests"].lead == "Now on:"
    assert cells["shops"].lead == "First stop:"
    assert cells["shops"].example == "Emporium"
    assert cells["grow"].example == ""


def test_downtime_off(club, link, club_features_off):
    full_club(club)
    club_features_off(club, "downtime")
    assert [c.key for c in join_sheet.build(club, link, NOW).cells] == ["quests", "shops", "grow"]


def test_no_session_and_sessions_off(club, link, club_features_off):
    assert join_sheet.build(club, link, NOW).next_game is None
    PlaySession.objects.create(club=club, title="G", starts_at=NOW + timedelta(days=3))
    sheet = join_sheet.build(club, link, NOW)
    assert sheet.next_game is not None
    assert sheet.next_game.place == ""
    club_features_off(club, "sessions")
    assert join_sheet.build(club, link, NOW).next_game is None


def test_cancelled_and_past_sessions_skipped(club, link):
    PlaySession.objects.create(club=club, title="Old", starts_at=NOW - timedelta(days=1))
    PlaySession.objects.create(
        club=club, title="X", starts_at=NOW + timedelta(days=1), cancelled=True
    )
    PlaySession.objects.create(
        club=club, title="Y", starts_at=NOW + timedelta(days=2), location="  The Inn "
    )
    game = join_sheet.build(club, link, NOW).next_game
    assert game.starts_at == NOW + timedelta(days=2)
    assert game.place == "The Inn"


def test_ended_saved_example_replaced(club, link):
    old = Quest.objects.create(club=club, name="Old", end_date=date(2020, 1, 1))
    Quest.objects.create(club=club, name="Live")
    join_sheet.save_choices(club, tagline="", examples={"quests": old.pk})
    assert join_sheet.build(club, link, NOW).cells[0].example == "Live"
    assert join_sheet.choice(club, "quests") == old.pk


def test_deleted_saved_example_replaced(club, link):
    gone = Shop.objects.create(club=club, name="Gone")
    Shop.objects.create(club=club, name="Here")
    join_sheet.save_choices(club, tagline="", examples={"shops": gone.pk})
    gone.delete()
    assert cell_map(join_sheet.build(club, link, NOW))["shops"].example == "Here"


def test_saved_live_example_used(club, link):
    Quest.objects.create(club=club, name="A")
    b = Quest.objects.create(club=club, name="B")
    join_sheet.save_choices(club, tagline="", examples={"quests": b.pk})
    assert cell_map(join_sheet.build(club, link, NOW))["quests"].example == "B"


def test_hidden_part(club, link):
    full_club(club)
    join_sheet.save_choices(club, tagline="", examples={"shops": "hide"})
    assert "shops" not in cell_map(join_sheet.build(club, link, NOW))


def test_no_live_example_leaves_cell_out(club, link):
    sheet = join_sheet.build(club, link, NOW)
    assert [c.key for c in sheet.cells] == ["grow"]


def test_full_quest_not_offered(club, link, player):
    q = Quest.objects.create(club=club, name="Full", max_completions=1)
    owner = Membership.objects.get(user=player, club=club)
    ch = Character.objects.create(club=club, owner=owner, name="Hero")
    QuestCompletion.objects.create(quest=q, character=ch, date=TODAY)
    assert join_sheet.live_examples(club, "quests", TODAY) == []


def test_pick_order(club):
    Quest.objects.create(club=club, name="Starter", is_starter=True)
    Quest.objects.create(club=club, name="Zed")
    Quest.objects.create(club=club, name="Ends", end_date=date(2027, 2, 1))
    names = [n for _, n in join_sheet.live_examples(club, "quests", TODAY)]
    assert names == ["Ends", "Zed", "Starter"]
    Shop.objects.create(club=club, name="B", building="inn", street_position=0)
    Shop.objects.create(club=club, name="A", building="general_store", street_position=5)
    assert [n for _, n in join_sheet.live_examples(club, "shops", TODAY)] == ["A", "B"]


def test_steps_by_approval(club, club_admin):
    auto = invites.create_link(club, created_by=club_admin, auto_approve=True)
    manual = invites.create_link(club, created_by=club_admin, auto_approve=False)
    assert join_sheet.build(club, auto, NOW).steps[2] == "Make your character"
    third = join_sheet.build(club, manual, NOW).steps[2]
    assert third == "Make your character when a club admin lets you in"
    assert join_sheet.build(club, auto, NOW).steps[:2] == (
        "Make an account",
        "Open the email we send you",
    )


def test_link_expires_first(club, link):
    PlaySession.objects.create(club=club, title="G", starts_at=NOW + timedelta(days=10))
    type(link).objects.filter(pk=link.pk).update(expires_at=NOW + timedelta(days=2))
    link.refresh_from_db()
    assert join_sheet.build(club, link, NOW).link_expires_first is True
    type(link).objects.filter(pk=link.pk).update(expires_at=NOW + timedelta(days=20))
    link.refresh_from_db()
    assert join_sheet.build(club, link, NOW).link_expires_first is False


def test_other_club_never_shows(club, other_club, link):
    Quest.objects.create(club=other_club, name="Theirs")
    Shop.objects.create(club=other_club, name="Theirs")
    action(other_club, "Theirs")
    PlaySession.objects.create(club=other_club, title="G", starts_at=NOW + timedelta(days=1))
    sheet = join_sheet.build(club, link, NOW)
    assert [c.key for c in sheet.cells] == ["grow"]
    assert sheet.next_game is None


def test_saved_other_club_id_falls_back(club, other_club, link):
    theirs = Quest.objects.create(club=other_club, name="Theirs")
    Quest.objects.create(club=club, name="Mine")
    join_sheet.save_choices(club, tagline="", examples={"quests": theirs.pk})
    assert cell_map(join_sheet.build(club, link, NOW))["quests"].example == "Mine"


@pytest.mark.parametrize(
    ("start", "end", "text"),
    [
        ((13, 0), (16, 0), "Sunday, January 10, 1 to 4 PM"),
        ((11, 0), (14, 0), "Sunday, January 10, 11 AM to 2 PM"),
        ((18, 30), (21, 0), "Sunday, January 10, 6:30 to 9 PM"),
        ((13, 0), None, "Sunday, January 10, 1 PM"),
        ((13, 0), "next", "Sunday, January 10, 1 PM"),
    ],
)
def test_game_time_text(club, start, end, text):
    club.timezone = "UTC"
    s = datetime(2027, 1, 10, *start, tzinfo=UTC)
    if end == "next":
        e = datetime(2027, 1, 11, 2, 0, tzinfo=UTC)
    else:
        e = end and datetime(2027, 1, 10, *end, tzinfo=UTC)
    assert join_sheet.game_time_text(club, s, e) == text


def test_game_time_uses_club_zone(club):
    club.timezone = "America/New_York"
    s = datetime(2027, 1, 10, 18, 0, tzinfo=UTC)
    assert join_sheet.game_time_text(club, s, None) == "Sunday, January 10, 1 PM"


def test_save_choices_keeps_stats_and_cleans(club):
    ClubPosterSettings.objects.create(club=club, stats=["top_level"])
    join_sheet.save_choices(
        club, tagline="x", examples={"quests": 4, "shops": "bad", "other": 1, "downtime": True}
    )
    row = ClubPosterSettings.objects.get(club=club)
    assert row.stats == ["top_level"]
    assert row.examples == {"quests": 4}
    assert join_sheet.choice(club, "shops") == "auto"


def test_save_choices_new_row(club):
    join_sheet.save_choices(club, tagline="", examples={"downtime": "hide"})
    row = ClubPosterSettings.objects.get(club=club)
    assert row.stats == []
    assert join_sheet.choice(club, "downtime") == "hide"


@pytest.mark.story("U2468")
def test_auto_pick_skips_examples_that_end_before_next_game(club, link):
    PlaySession.objects.create(club=club, title="Game", starts_at=NOW + timedelta(days=7))
    Quest.objects.create(club=club, name="Short", end_date=date(2027, 1, 3))
    Quest.objects.create(club=club, name="Long", end_date=date(2027, 1, 20))
    action(club, "Fish", end_date=date(2027, 1, 3))
    action(club, "Hike")

    cells = cell_map(join_sheet.build(club, link, NOW))
    assert cells["quests"].example == "Long"
    assert cells["downtime"].example == "Hike"


@pytest.mark.story("U2468")
def test_game_day_is_inclusive_in_club_time(club, link):
    club.timezone = "America/New_York"
    # January 9 UTC is still January 8 at the club.
    PlaySession.objects.create(
        club=club, title="Game", starts_at=datetime(2027, 1, 9, 1, tzinfo=UTC)
    )
    Quest.objects.create(club=club, name="Last chance", end_date=date(2027, 1, 8))
    assert cell_map(join_sheet.build(club, link, NOW))["quests"].example == "Last chance"


@pytest.mark.story("U2468")
def test_cancelled_game_does_not_set_cutoff(club, link):
    action(club, "Fish", end_date=date(2027, 1, 3))
    action(club, "Hike")
    PlaySession.objects.create(
        club=club, title="Off", starts_at=NOW + timedelta(days=1), cancelled=True
    )
    assert cell_map(join_sheet.build(club, link, NOW))["downtime"].example == "Fish"

    PlaySession.objects.create(club=club, title="Game", starts_at=NOW + timedelta(days=7))
    assert cell_map(join_sheet.build(club, link, NOW))["downtime"].example == "Hike"


@pytest.mark.story("U2468")
def test_omit_when_nothing_live_today_lasts_until_game(club, link):
    PlaySession.objects.create(club=club, title="Game", starts_at=NOW + timedelta(days=7))
    Quest.objects.create(club=club, name="Short", end_date=date(2027, 1, 3))
    Quest.objects.create(club=club, name="Future", start_date=date(2027, 1, 5))
    action(club, "Fish", end_date=date(2027, 1, 7))
    assert [c.key for c in join_sheet.build(club, link, NOW).cells] == ["grow"]
