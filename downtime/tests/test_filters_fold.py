import pytest
from django.urls import reverse

from downtime.models import DowntimeAction, DowntimeEntry, DowntimeEntryItem

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2360")]


def make_plain(club, item, count):
    for n in range(count):
        action = DowntimeAction.objects.create(club=club, name=f"Job {n:02d}", cost=1)
        entry = DowntimeEntry.objects.create(action=action, label=f"Plain {n}", weight=1)
        DowntimeEntryItem.objects.create(entry=entry, item=item)


def page(club, player, login, query=""):
    url = reverse("downtime:play", args=[club.slug]) + query
    response = login(player).get(url)
    assert response.status_code == 200
    return response


def test_few_actions_show_the_filters_closed(club, player, character, login, item):
    make_plain(club, item, 3)
    response = page(club, player, login)
    html = response.content.decode()
    assert response.context["filters_fold"] is True
    assert "Filter and sort" in html
    assert '<details class="wm-downtime-filters-fold">' in html


def test_six_actions_still_fold(club, player, character, login, item):
    make_plain(club, item, 6)
    assert page(club, player, login).context["filters_fold"] is True


def test_many_actions_show_the_chips_open(club, player, character, login, item):
    make_plain(club, item, 7)
    response = page(club, player, login)
    assert response.context["filters_fold"] is False
    assert "Filter and sort" not in response.content.decode()
    assert 'name="cost"' in response.content.decode()


@pytest.mark.parametrize("query", ["?cost=1", "?sort=cost", "?type=simple", "?availability=now"])
def test_an_active_filter_shows_the_chips_open(club, player, character, login, item, query):
    make_plain(club, item, 3)
    response = page(club, player, login, query)
    assert response.context["filters_fold"] is False
    assert "Filter and sort" not in response.content.decode()
