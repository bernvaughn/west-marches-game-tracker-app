"""Bulk retire from the items list (U659)."""

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from downtime.models import AdventureChoice, AdventurePrompt, DowntimeAction
from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item

pytestmark = [pytest.mark.story("U659"), pytest.mark.django_db]

HX = {"HTTP_HX_REQUEST": "true"}


def url(club):
    return reverse("items:bulk_retire", args=[club.slug])


def msgs(response):
    return [str(m) for m in get_messages(response.wsgi_request)]


@pytest.fixture
def three(club):
    return [Item.objects.create(club=club, name=f"Ruby {n}", value_cp=100) for n in range(3)]


def test_preview_retires_nothing(login, club_admin, club, three):
    r = login(club_admin).post(url(club), {"items": [i.pk for i in three]}, **HX)
    assert r.status_code == 200
    body = r.content.decode()
    assert "Ruby 0" in body and 'name="confirm" value="1"' in body
    assert body.count('name="items"') == 3
    assert Item.objects.filter(club=club, retired=True).count() == 0


def test_preview_without_htmx_renders_page(login, club_admin, club, three):
    r = login(club_admin).post(url(club), {"items": [three[0].pk]})
    assert r.status_code == 200
    assert "<html" in r.content.decode()
    assert Item.objects.filter(retired=True).count() == 0


def test_confirm_retires_and_counts(login, club_admin, club, three):
    three[2].retired = True
    three[2].save()
    r = login(club_admin).post(
        url(club), {"items": [i.pk for i in three], "confirm": "1", "next": "/x/"}
    )
    assert r.status_code == 302 and r["Location"] == "/x/"
    assert Item.objects.filter(club=club, retired=True).count() == 3
    assert msgs(r) == ["Retired 2 items. 1 were already retired."]


def test_htmx_confirm_redirects(login, club_admin, club, three):
    r = login(club_admin).post(
        url(club), {"items": [three[0].pk], "confirm": "1", "next": "/x/"}, **HX
    )
    assert r["HX-Redirect"] == "/x/"


def _gate(club, item):
    action = DowntimeAction.objects.create(club=club, name="Act", cost=1)
    prompt = AdventurePrompt.objects.create(action=action, text="P", order=1, is_root=True)
    AdventureChoice.objects.create(
        prompt=prompt, label="C", order=1, gate_kind="item", gate_item=item, next_prompt=prompt
    )


def test_gated_item_skipped(login, club_admin, club, three):
    _gate(club, three[0])
    r = login(club_admin).post(url(club), {"items": [i.pk for i in three[:2]], "confirm": "1"})
    three[0].refresh_from_db()
    three[1].refresh_from_db()
    assert not three[0].retired and three[1].retired
    assert "1 skipped: they gate an adventure choice." in msgs(r)[0]


def test_generated_children_cascade(login, club_admin, club):
    base = Item.objects.create(club=club, name="Base", value_cp=1)
    generated = make_generated_item(base, make_enchantment(club))
    login(club_admin).post(url(club), {"items": [base.pk], "confirm": "1"})
    generated.refresh_from_db()
    assert generated.retired


def test_other_club_untouched(login, club_admin, club, other_club):
    other = Item.objects.create(club=other_club, name="Far", value_cp=1)
    login(club_admin).post(url(club), {"items": [other.pk], "confirm": "1"})
    other.refresh_from_db()
    assert not other.retired


@pytest.mark.parametrize("who", ["game_master", "player"])
def test_non_admin_gets_403(request, login, club, three, who):
    r = login(request.getfixturevalue(who)).post(
        url(club), {"items": [three[0].pk], "confirm": "1"}
    )
    assert r.status_code == 403
    three[0].refresh_from_db()
    assert not three[0].retired


def test_get_is_405(login, club_admin, club):
    assert login(club_admin).get(url(club)).status_code == 405


def test_over_limit_retires_nothing(login, club_admin, club, three):
    ids = [three[0].pk] + list(range(10**6, 10**6 + 500))
    r = login(club_admin).post(url(club), {"items": ids, "confirm": "1"})
    three[0].refresh_from_db()
    assert not three[0].retired
    assert "Tick at most 500 items" in msgs(r)[0]


def test_no_ids_gives_message(login, club_admin, club):
    r = login(club_admin).post(url(club), {"confirm": "1"})
    assert msgs(r) == ["Tick at least one item."]
