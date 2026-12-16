import pytest
from django.urls import reverse

from map.models import HexMap

pytestmark = pytest.mark.django_db

LIST = "admin:map_hexmap_changelist"


def _maps(club, n, archived):
    return [HexMap.objects.create(club=club, name=f"M{i}", archived=archived) for i in range(n)]


def _post(client, action, maps):
    return client.post(
        reverse(LIST),
        {"action": action, "_selected_action": [m.pk for m in maps]},
        follow=True,
    )


@pytest.mark.story("M1")
def test_changelist_and_change_form_load(club, site_admin, login):
    client = login(site_admin)
    m = _maps(club, 1, False)[0]
    response = client.get(reverse(LIST))
    assert response.status_code == 200
    content = response.content.decode()
    assert "archive_selected" in content
    assert "unarchive_selected" in content
    assert client.get(reverse("admin:map_hexmap_change", args=[m.pk])).status_code == 200


@pytest.mark.story("M1")
def test_archive_selected_changes_only_selected(club, site_admin, login):
    a, b, c = _maps(club, 3, False)
    response = _post(login(site_admin), "archive_selected", [a, b])
    for m in (a, b, c):
        m.refresh_from_db()
    assert (a.archived, b.archived, c.archived) == (True, True, False)
    assert "Archived 2." in [str(m) for m in response.context["messages"]]


@pytest.mark.story("M1")
def test_unarchive_selected_changes_only_selected(club, site_admin, login):
    a, b, c = _maps(club, 3, True)
    response = _post(login(site_admin), "unarchive_selected", [a])
    for m in (a, b, c):
        m.refresh_from_db()
    assert (a.archived, b.archived, c.archived) == (False, True, True)
    assert "Unarchived 1." in [str(m) for m in response.context["messages"]]
