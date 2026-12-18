import pytest
from django.urls import resolve, reverse

from sandbox.policy import is_allowed
from shops.models import Shop


@pytest.mark.story("U560")
def test_invited_page_serves_with_new_labels(club, club_admin, login):
    url = reverse("accounts:whitelist", args=[club.slug])
    assert url.endswith("/accounts/invited/")
    r = login(club_admin).get(url)
    assert r.status_code == 200
    assert b"Invites" in r.content and b"Invited emails" in r.content
    assert b"Whitelist" not in r.content


@pytest.mark.story("U560")
def test_old_path_redirects_with_query(club, club_admin, login):
    r = login(club_admin).get(f"/c/{club.slug}/accounts/whitelist/?a=1")
    assert r.status_code == 301
    assert r["Location"] == reverse("accounts:whitelist", args=[club.slug]) + "?a=1"


@pytest.mark.story("U560")
def test_menu_and_people_action_say_invites(club, club_admin, login):
    c = login(club_admin)
    home = c.get(reverse("club_home", args=[club.slug]))
    assert b"Invites" in home.content and b"Whitelist" not in home.content
    assert b"Invited people" not in home.content
    people = c.get(reverse("accounts:index", args=[club.slug]))
    assert b"Invites" in people.content


@pytest.mark.story("U560")
def test_shop_buy_mode_label_unchanged():
    assert Shop.BuyMode.WHITELIST.label == "Whitelist only"


@pytest.mark.story("U560")
def test_old_path_stays_blocked_for_demo_visitors(club):
    match = resolve(f"/c/{club.slug}/accounts/whitelist/")
    assert match.url_name == "whitelist_old"
    assert not is_allowed(match, True)
