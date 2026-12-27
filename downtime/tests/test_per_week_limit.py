"""U1270-U1274: a downtime action can have a per-week limit per character."""

from datetime import UTC, date, datetime

import pytest
from django.urls import reverse

from downtime import services
from downtime.forms import DowntimeActionForm
from downtime.models import AdventureRun, DowntimeAction, DowntimePointEntry

pytestmark = pytest.mark.django_db

SIMPLE_TREE = {
    "text": "Start",
    "choices": [{"label": "Go", "goes_to": {"outcome": {"entries": [{"label": "Prize"}]}}}],
}


def play(login, user, club):
    return login(user).get(reverse("downtime:play", args=[club.slug])).content.decode()


@pytest.fixture
def limited(action, entries):
    action.per_week_limit = 1
    action.save()
    return action


@pytest.mark.story("U1270")
def test_form_saves_clears_and_refuses_zero(club):
    data = {"name": "Job", "description": "", "cost": 1, "per_week_limit": "2"}
    form = DowntimeActionForm(data, club=club)
    assert form.is_valid(), form.errors
    assert form.save(commit=False).per_week_limit == 2
    assert DowntimeActionForm({**data, "per_week_limit": ""}, club=club).is_valid()
    zero = DowntimeActionForm({**data, "per_week_limit": "0"}, club=club)
    assert not zero.is_valid()
    assert "per_week_limit" in zero.errors
    assert DowntimeActionForm(club=club).fields["per_week_limit"].help_text == (
        "Leave empty for no limit."
    )


@pytest.mark.story("U1271")
def test_spend_refuses_at_limit_and_spends_nothing(limited, character, player):
    services.award(character, 5)
    services.spend(character, limited, player)
    assert services.balance(character) == 4
    with pytest.raises(services.WeeklyLimitReached):
        services.spend(character, limited, player)
    assert services.balance(character) == 4
    assert DowntimePointEntry.objects.filter(kind="spend").count() == 1


@pytest.mark.story("U1271")
def test_start_run_refuses_at_limit(club, character, player, make_adventure):
    adventure = DowntimeAction.objects.create(club=club, name="Quest", per_week_limit=1)
    make_adventure(adventure, SIMPLE_TREE)
    services.award(character, 5)
    services.start_run(character, adventure, player)
    with pytest.raises(services.WeeklyLimitReached, match="Quest"):
        services.start_run(character, adventure, player)
    assert services.balance(character) == 4


@pytest.mark.story("U1272")
def test_starts_left_counts_own_starts_of_this_action_only(club, limited, character, player):
    other = DowntimeAction.objects.create(club=club, name="Other", per_week_limit=3)
    assert services.starts_left_this_week(character, other) == 3
    free = DowntimeAction.objects.create(club=club, name="Free")
    assert services.starts_left_this_week(character, free) is None
    services.award(character, 5)
    from downtime.models import DowntimeEntry

    DowntimeEntry.objects.create(action=other, label="X", weight=1)
    services.spend(character, other, player)
    assert services.starts_left_this_week(character, other) == 2
    assert services.starts_left_this_week(character, limited) == 1


@pytest.mark.story("U1272")
def test_card_shows_left_then_done(login, club, limited, character, player):
    limited.per_week_limit = 2
    limited.save()
    services.award(character, 5)
    html = play(login, player, club)
    assert "2 left this week" in html
    services.spend(character, limited, player)
    html = play(login, player, club)
    assert "1 left this week" in html
    assert "Done this week" not in html


@pytest.mark.story("U1272")
def test_card_without_limit_shows_nothing(login, club, action, entries, character, player):
    services.award(character, 5)
    html = play(login, player, club)
    assert "this week" not in html
    assert "Start<span" in html


@pytest.mark.story("U1273")
def test_card_done_has_no_start(login, club, limited, character, player):
    services.award(character, 5)
    services.spend(character, limited, player)
    html = play(login, player, club)
    assert "Done this week" in html
    assert reverse("downtime:spend", args=[club.slug, limited.pk]) not in html


@pytest.mark.story("U1273")
def test_done_adventure_with_unfinished_run_can_continue(
    login, club, character, player, make_adventure
):
    adventure = DowntimeAction.objects.create(club=club, name="Quest", per_week_limit=1)
    make_adventure(adventure, SIMPLE_TREE)
    services.award(character, 5)
    html = play(login, player, club)
    assert "Start adventure" in html
    services.start_run(character, adventure, player)
    assert AdventureRun.objects.filter(character=character, result_id=None).exists()
    html = play(login, player, club)
    assert "Done this week" in html
    assert "Continue adventure" in html
    assert "Start adventure" not in html


@pytest.mark.story("U1273")
def test_no_spin_again_at_limit(login, club, limited, character, player):
    services.award(character, 5)
    result = services.spend(character, limited, player)
    html = (
        login(player)
        .get(reverse("downtime:result", args=[club.slug, result.pk]), HTTP_HX_REQUEST="true")
        .content.decode()
    )
    assert "wm-spin-again" not in html


@pytest.mark.story("U1274")
def test_week_starts_monday_in_club_zone(club, limited, character, player, monkeypatch):
    club.timezone = "Pacific/Auckland"
    club.save()
    character.refresh_from_db()
    services.award(character, 5)
    # The fixture's start_date follows the real clock; pin it before the clock is pinned.
    limited.start_date = date(2027, 1, 1)
    limited.save()
    # Auckland is UTC+13 in January. 2027-01-10 (Sunday) 10:30 UTC is Sunday 23:30 local.
    monkeypatch.setattr(
        "django.utils.timezone.now", lambda: datetime(2027, 1, 10, 10, 30, tzinfo=UTC)
    )
    services.spend(character, limited, player)
    sunday_late = datetime(2027, 1, 10, 10, 45, tzinfo=UTC)
    monday_early = datetime(2027, 1, 10, 11, 30, tzinfo=UTC)  # Monday 00:30 local
    assert services.starts_left_this_week(character, limited, sunday_late) == 0
    assert services.starts_left_this_week(character, limited, monday_early) == 1
    assert services.week_start(club, monday_early) == datetime(2027, 1, 10, 11, 0, tzinfo=UTC)
