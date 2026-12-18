"""Tests for bulk tagging in the item catalogue (U319)."""

import pytest
from bs4 import BeautifulSoup
from django.contrib.messages import get_messages
from django.urls import reverse

from items.models import Item
from items.tests.factories import ItemTagFactory, make_enchantment, make_generated_item

pytestmark = [pytest.mark.story("U319"), pytest.mark.django_db]


def post_url(club):
    return reverse("items:bulk_tag", args=[club.slug])


def index_url(club):
    return reverse("items:index", args=[club.slug])


def msgs(response):
    return [str(m) for m in get_messages(response.wsgi_request)]


@pytest.fixture
def gem_tag(club):
    return ItemTagFactory.create(club, name="gem")


@pytest.fixture
def three(club):
    return [Item.objects.create(club=club, name=f"Ruby {n}", value_cp=100) for n in range(3)]


def test_admin_tags_all_and_redirects_to_next(login, club_admin, club, gem_tag, three):
    c = login(club_admin)
    nxt = index_url(club) + "?q=Ruby"
    r = c.post(
        post_url(club),
        {"items": [i.pk for i in three], "tag": gem_tag.pk, "next": nxt},
    )
    assert r.status_code == 302
    assert r["Location"] == nxt
    assert gem_tag.items.count() == 3
    assert msgs(r) == ["Tagged 3 items with gem."]


def test_unsafe_next_falls_back_to_index(login, club_admin, club, gem_tag, three):
    c = login(club_admin)
    r = c.post(
        post_url(club),
        {"items": [three[0].pk], "tag": gem_tag.pk, "next": "https://evil.example/"},
    )
    assert r["Location"] == index_url(club)
    assert msgs(r) == ["Tagged 1 item with gem."]


def test_already_tagged_and_generated_are_counted(login, club_admin, club, gem_tag, three):
    three[0].tags.add(gem_tag)
    generated = make_generated_item(three[1], make_enchantment(club))
    c = login(club_admin)
    r = c.post(
        post_url(club),
        {"items": [three[0].pk, three[1].pk, generated.pk], "tag": gem_tag.pk},
    )
    assert msgs(r) == [
        "Tagged 1 item with gem. 1 already had it. "
        "1 skipped: generated items take their tags from the base item."
    ]
    # The base got the tag, and the signal copied it to the generated item.
    assert set(gem_tag.items.values_list("pk", flat=True)) == {
        three[0].pk,
        three[1].pk,
        generated.pk,
    }


@pytest.mark.parametrize("who", ["game_master", "player"])
def test_non_admin_gets_403(request, login, club, gem_tag, three, who):
    c = login(request.getfixturevalue(who))
    r = c.post(post_url(club), {"items": [three[0].pk], "tag": gem_tag.pk})
    assert r.status_code == 403
    assert gem_tag.items.count() == 0


def test_get_is_not_allowed(login, club_admin, club):
    assert login(club_admin).get(post_url(club)).status_code == 405


def test_bad_tags_are_refused(login, club_admin, club, other_club, three):
    retired = ItemTagFactory.create(club, name="Old", retired=True)
    foreign = ItemTagFactory.create(other_club, name="Foreign")
    c = login(club_admin)
    for tag in (retired.pk, foreign.pk, "", "abc"):
        r = c.post(post_url(club), {"items": [three[0].pk], "tag": tag})
        assert msgs(r)[-1] == "Choose an active tag."
    assert not three[0].tags.exists()


def test_other_club_item_is_ignored(login, club_admin, club, other_club, gem_tag):
    foreign = Item.objects.create(club=other_club, name="Pearl", value_cp=1)
    r = login(club_admin).post(post_url(club), {"items": [foreign.pk], "tag": gem_tag.pk})
    assert msgs(r) == ["Tagged 0 items with gem."]
    assert not foreign.tags.exists()


def test_no_ids(login, club_admin, club, gem_tag):
    r = login(club_admin).post(post_url(club), {"tag": gem_tag.pk})
    assert msgs(r) == ["Tick at least one item."]


def test_over_limit_tags_nothing(login, club_admin, club, gem_tag, three):
    ids = [three[0].pk, *range(10_000, 10_500)]
    r = login(club_admin).post(post_url(club), {"items": ids, "tag": gem_tag.pk})
    assert msgs(r) == ["Tick at most 500 items at a time. Search to narrow the list."]
    assert gem_tag.items.count() == 0


def test_too_many_fields_gives_message_not_400(login, club_admin, club, gem_tag):
    ids = list(range(1, 1101))
    r = login(club_admin).post(post_url(club), {"items": ids, "tag": gem_tag.pk})
    assert r.status_code == 302
    assert msgs(r) == ["Tick at most 500 items at a time. Search to narrow the list."]


def _cols(club, user, login, empty=True):
    r = login(user).get(index_url(club) + "?q=zzzznomatch")
    soup = BeautifulSoup(r.content, "html.parser")
    return int(soup.select_one("tbody td[colspan]")["colspan"]), soup


def test_index_markup_for_admin(login, club_admin, club, gem_tag, three):
    r = login(club_admin).get(index_url(club))
    soup = BeautifulSoup(r.content, "html.parser")
    form = soup.select_one("form.wm-bulk-tag")
    assert form is not None
    assert len(form.select('input[name="items"]')) == 3
    assert form.select_one('[data-wm-check-all][data-wm-check-all-for="items"]')
    assert form.select_one('select[name="tag"]')


@pytest.mark.parametrize("who", ["game_master", "player"])
def test_index_markup_hidden_from_others(request, login, club, three, who):
    r = login(request.getfixturevalue(who)).get(index_url(club))
    soup = BeautifulSoup(r.content, "html.parser")
    assert soup.select_one("form.wm-bulk-tag") is None
    assert not soup.select('input[name="items"]')
    assert b"check_all.js" not in r.content


def test_empty_row_colspan(login, club_admin, game_master, player, club):
    assert _cols(club, club_admin, login)[0] == 9
    assert _cols(club, game_master, login)[0] == 8
    assert _cols(club, player, login)[0] == 6


def untag_url(club):
    return reverse("items:bulk_untag", args=[club.slug])


@pytest.mark.story("U659")
def test_untag_removes_and_counts(login, club_admin, club, gem_tag, three):
    three[0].tags.add(gem_tag)
    three[1].tags.add(gem_tag)
    generated = make_generated_item(three[2], make_enchantment(club))
    c = login(club_admin)
    r = c.post(
        untag_url(club),
        {"items": [i.pk for i in three] + [generated.pk], "tag": gem_tag.pk},
    )
    assert r.status_code == 302
    assert gem_tag.items.count() == 0
    text = msgs(r)[0]
    assert text.startswith("Removed gem from 2 items. 1 did not have it. 1 skipped")


@pytest.mark.story("U659")
def test_untag_accepts_retired_tag(login, club_admin, club, gem_tag, three):
    three[0].tags.add(gem_tag)
    gem_tag.retired = True
    gem_tag.save()
    r = login(club_admin).post(untag_url(club), {"items": [three[0].pk], "tag": gem_tag.pk})
    assert gem_tag.items.count() == 0
    assert msgs(r) == ["Removed gem from 1 item."]


@pytest.mark.story("U659")
@pytest.mark.parametrize("who", ["game_master", "player"])
def test_untag_non_admin_gets_403(request, login, club, gem_tag, three, who):
    three[0].tags.add(gem_tag)
    c = login(request.getfixturevalue(who))
    assert c.post(untag_url(club), {"items": [three[0].pk], "tag": gem_tag.pk}).status_code == 403
    assert gem_tag.items.count() == 1


@pytest.mark.story("U659")
def test_untag_get_is_405(login, club_admin, club):
    assert login(club_admin).get(untag_url(club)).status_code == 405


@pytest.mark.story("U659")
def test_untag_other_club_untouched(login, club_admin, club, other_club, gem_tag):
    other = Item.objects.create(club=other_club, name="Far", value_cp=1)
    other_tag = ItemTagFactory.create(other_club, name="gem")
    other.tags.add(other_tag)
    login(club_admin).post(untag_url(club), {"items": [other.pk], "tag": other_tag.pk})
    assert other_tag.items.count() == 1


@pytest.mark.story("U659")
def test_untag_over_limit_removes_nothing(login, club_admin, club, gem_tag, three, settings):
    three[0].tags.add(gem_tag)
    ids = [three[0].pk] + list(range(10**6, 10**6 + 500))
    r = login(club_admin).post(untag_url(club), {"items": ids, "tag": gem_tag.pk})
    assert gem_tag.items.count() == 1
    assert "Tick at most 500 items" in msgs(r)[0]


@pytest.mark.story("U659")
def test_bar_has_remove_tag_and_retire(login, club_admin, club, gem_tag, three):
    r = login(club_admin).get(index_url(club))
    soup = BeautifulSoup(r.content.decode(), "html.parser")
    remove = soup.find("button", string="Remove tag")
    assert remove["formaction"] == untag_url(club)
    retire = soup.find("button", string="Retire")
    assert retire["hx-post"] == reverse("items:bulk_retire", args=[club.slug])
