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
