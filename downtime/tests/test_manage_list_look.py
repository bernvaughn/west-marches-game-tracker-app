"""The downtime manage pages use the shared pill, date, empty mark and back link."""

import pytest
from django.urls import reverse
from django.utils.formats import date_format

pytestmark = pytest.mark.django_db


def _get(login, club_admin, name, club, *args):
    return login(club_admin).get(reverse(f"downtime:{name}", args=[club.slug, *args]))


@pytest.mark.story("U641")
def test_list_status_pills(club, club_admin, login, action, upcoming_action, ended_action):
    html = _get(login, club_admin, "actions", club).content.decode()
    assert '<span class="wm-badge wm-badge--success">Live</span>' in html
    assert '<span class="wm-badge wm-badge--info">Upcoming</span>' in html
    assert '<span class="wm-badge wm-badge--neutral">Ended</span>' in html


@pytest.mark.story("U640")
def test_list_start_date_is_formatted(club, club_admin, login, action):
    html = _get(login, club_admin, "actions", club).content.decode()
    assert date_format(action.start_date, "DATE_FORMAT") in html
    assert str(action.start_date) not in html


@pytest.mark.story("U642")
def test_list_missing_date_is_em_dash(club, club_admin, login, action):
    html = _get(login, club_admin, "actions", club).content.decode()
    assert '<td class="wm-date wm-stack-blank" data-label="End">—</td>' in html
    assert 'data-label="End">-</td>' not in html


@pytest.mark.story("U639")
def test_adventure_builder_back_link(club, club_admin, login, action):
    html = _get(login, club_admin, "adventure_builder", club, action.pk).content.decode()
    assert "wm-back-link" in html
    assert f"Back to {action.name}" in html


@pytest.mark.story("U639")
def test_agenda_add_back_link(club, club_admin, login):
    html = _get(login, club_admin, "agenda_add", club).content.decode()
    assert "Back to Agenda" in html


@pytest.mark.story("U660")
def test_points_award_empty_panel(club, club_admin, login):
    html = _get(login, club_admin, "points_award", club).content.decode()
    assert "wm-empty--compact" in html


def _row(html, name):
    from bs4 import BeautifulSoup

    for tr in BeautifulSoup(html, "html.parser").select("table tbody tr"):
        if tr.find("td").get_text(" ", strip=True).startswith(name):
            return tr
    raise AssertionError(name)


def _reward_cell(row):
    return row.select_one('td[data-label="Reward rows"]')


@pytest.mark.story("U2355")
def test_list_plain_action_with_rows_shows_the_count(club, club_admin, login, action, entries):
    row = _row(_get(login, club_admin, "actions", club).content.decode(), action.name)
    assert _reward_cell(row).get_text(strip=True) == "2"
    assert row.select_one("a.btn")["href"] == reverse(
        "downtime:action_edit", args=[club.slug, action.pk]
    )


@pytest.mark.story("U2355")
def test_list_live_plain_action_without_rows_warns(club, club_admin, login, action):
    row = _row(_get(login, club_admin, "actions", club).content.decode(), action.name)
    assert "Hidden from players: no rewards yet" in _reward_cell(row).get_text()


@pytest.mark.story("U2355")
def test_list_upcoming_plain_action_without_rows_has_no_warning(
    club, club_admin, login, upcoming_action
):
    html = _get(login, club_admin, "actions", club).content.decode()
    assert "Hidden from players" not in html
    assert _reward_cell(_row(html, upcoming_action.name)).get_text(strip=True) == "0"


@pytest.mark.story("U2355")
def test_list_mini_adventure_shows_mark_outcomes_and_builder_link(
    club, club_admin, login, action, make_adventure
):
    outcome = {"outcome": {"entries": [{"label": "Gold", "coins": 5}]}}
    make_adventure(
        action,
        {
            "text": "Enter",
            "choices": [
                {"label": "A", "goes_to": outcome},
                {"label": "B", "goes_to": outcome},
                {"label": "C", "goes_to": outcome},
            ],
        },
    )
    row = _row(_get(login, club_admin, "actions", club).content.decode(), action.name)
    assert "Mini adventure" in row.get_text()
    assert _reward_cell(row).get_text(strip=True) == "3 outcomes"
    assert "Hidden from players" not in row.get_text()
    assert row.select_one("a.btn")["href"] == reverse(
        "downtime:adventure_builder", args=[club.slug, action.pk]
    )


@pytest.mark.story("U2355")
def test_list_query_count_does_not_grow(club, club_admin, login, action, make_adventure):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    client = login(club_admin)
    url = reverse("downtime:actions", args=[club.slug])
    client.get(url)
    with CaptureQueriesContext(connection) as one:
        client.get(url)
    from downtime.models import DowntimeAction

    DowntimeAction.objects.create(club=club, name="Plain two")
    adventure = DowntimeAction.objects.create(club=club, name="Quest")
    make_adventure(
        adventure,
        {"text": "Go", "choices": [{"label": "A", "goes_to": {"outcome": {"entries": []}}}]},
    )
    with CaptureQueriesContext(connection) as three:
        client.get(url)
    assert len(three) == len(one)
