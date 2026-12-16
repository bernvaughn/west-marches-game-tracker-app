"""Bulk show and hide actions on the DowntimeEntry admin."""

import pytest
from django.urls import reverse

from downtime.models import DowntimeEntry

LIST_URL = "admin:downtime_downtimeentry_changelist"


def _post(client, action, rows):
    response = client.post(
        reverse(LIST_URL),
        {"action": action, "_selected_action": [e.pk for e in rows]},
        follow=True,
    )
    return [str(m) for m in response.context["messages"]]


@pytest.mark.django_db
@pytest.mark.story("D14")
def test_changelist_and_change_form_load(site_admin, login, entries):
    client = login(site_admin)
    response = client.get(reverse(LIST_URL))
    assert response.status_code == 200
    html = response.content.decode()
    assert 'value="show_to_players"' in html
    assert 'value="hide_from_players"' in html
    url = reverse("admin:downtime_downtimeentry_change", args=[entries[0].pk])
    assert client.get(url).status_code == 200


@pytest.mark.django_db
@pytest.mark.story("D14")
def test_hide_from_players(site_admin, login, entries):
    client = login(site_admin)
    messages = _post(client, "hide_from_players", entries)
    assert "Hidden from players: 2." in messages
    for e in entries:
        e.refresh_from_db()
        assert e.shown is False


@pytest.mark.django_db
@pytest.mark.story("D14")
def test_show_to_players_changes_only_selected(site_admin, login, entries):
    DowntimeEntry.objects.update(shown=False)
    client = login(site_admin)
    messages = _post(client, "show_to_players", entries[:1])
    assert "Shown to players: 1." in messages
    for e in entries:
        e.refresh_from_db()
    assert entries[0].shown is True
    assert entries[1].shown is False


@pytest.mark.django_db
@pytest.mark.story("D14")
def test_shown_filter(site_admin, login, entries):
    DowntimeEntry.objects.filter(pk=entries[1].pk).update(shown=False)
    client = login(site_admin)
    hidden = client.get(reverse(LIST_URL), {"shown__exact": "0"})
    assert [e.pk for e in hidden.context["cl"].result_list] == [entries[1].pk]
    shown = client.get(reverse(LIST_URL), {"shown__exact": "1"})
    assert [e.pk for e in shown.context["cl"].result_list] == [entries[0].pk]
