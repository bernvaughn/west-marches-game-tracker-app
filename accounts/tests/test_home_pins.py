"""The GM home shows pinned links instead of every tile (U572).

Covers the Pinned / Suggested section, the collapsed All tools list,
pin / unpin / move, the 12-pin cap, per-membership scoping, and hidden
links.
"""

import re

import pytest
from django.urls import reverse

from accounts import navigation
from accounts.models import Membership, NavPin, User
from accounts.templatetags.accounts_tags import menu_sections
from accounts.views.pins import MAX_PINS

pytestmark = [pytest.mark.django_db, pytest.mark.story("U572")]


def home_url(club):
    return reverse("club_home", args=[club.slug])


def pin_url(club):
    return reverse("accounts:home_pin", args=[club.slug])


def unpin_url(club):
    return reverse("accounts:home_unpin", args=[club.slug])


def move_url(club):
    return reverse("accounts:home_pin_move", args=[club.slug])


def pinnable_options(club, user, rf):
    """The url_name -> NavLink this person may pin, as the views compute it."""
    request = rf.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.filter(user=user, club=club).first()
    nav = navigation.entries_for(request)
    options = {}
    for key, _heading, _icon, links in menu_sections(nav):
        if key in ("account", "siteadmin"):
            continue
        for link in links:
            if link.url_name != "club_home":
                options.setdefault(link.url_name, link)
    return options


def pinned_names(body):
    """url_names shown in the Pinned section, in order.

    Each pin renders one link plus up to three forms, each carrying
    ``url_name``, so the finds are deduplicated while keeping first order.
    """
    start = body.index('id="home-pinned"')
    end = body.index("</section>", start)
    found = re.findall(r'name="url_name" value="([^"]+)"', body[start:end])
    return list(dict.fromkeys(found))


# --- The home page itself -------------------------------------------------


def test_gm_home_shows_suggested_instead_of_tiles(login, club, game_master, rf):
    body = login(game_master).get(home_url(club)).content.decode()
    assert "wm-area-card" not in body
    assert "Suggested" in body
    details_start = body.index('<details class="wm-home-tools"')
    assert body.index("<summary>", details_start) > details_start
    options = pinnable_options(club, game_master, rf)
    for link in options.values():
        assert link.url in body, link.url_name
    details_start = body.index('<details class="wm-home-tools"')
    details_end = body.index("</details>", details_start)
    assert body[details_start:details_end].count('class="wm-tool-link"') == len(options)


def test_gm_home_has_no_pin_forms_for_site_admin_without_membership(login, club, site_admin):
    body = login(site_admin).get(home_url(club)).content.decode()
    assert 'name="url_name"' not in body
    assert "hx-post" not in body


def test_suggested_shows_shortcut_links(login, club, game_master):
    body = login(game_master).get(home_url(club)).content.decode()
    start = body.index("Suggested")
    end = body.index("All tools", start)
    suggested = body[start:end]
    assert reverse("map:index", args=[club.slug]) in suggested
    assert reverse("quests:index", args=[club.slug]) in suggested
    assert "<kbd" in suggested


# --- Pin / unpin ----------------------------------------------------------


def test_pin_and_unpin_by_htmx(login, club, game_master, rf):
    client = login(game_master)
    options = pinnable_options(club, game_master, rf)
    url_name = "map:index"
    assert url_name in options
    label = options[url_name].label

    response = client.post(pin_url(club), {"url_name": url_name}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    body = response.content.decode()
    assert "Pinned" in body
    assert reverse("map:index", args=[club.slug]) in body
    assert pinned_names(body) == [url_name]
    # The changed All tools row swaps in out-of-band with the new state.
    assert 'id="tool-mapindex"' in body
    assert 'hx-swap-oob="outerHTML"' in body
    assert f'aria-label="Unpin {label}' in body

    # A normal POST redirects home instead.
    response = client.post(pin_url(club), {"url_name": url_name})
    assert response.status_code == 302
    assert response["Location"].endswith(home_url(club))

    # Unpin via htmx: back to Suggested, row goes back to Pin.
    response = client.post(unpin_url(club), {"url_name": url_name}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    body = response.content.decode()
    assert "Suggested" in body
    assert pinned_names(body) == []
    assert 'id="tool-mapindex"' in body
    assert 'hx-swap-oob="outerHTML"' in body
    assert f'aria-label="Pin {label}' in body

    assert NavPin.objects.filter(membership__user=game_master).count() == 0


def test_pin_redirects_without_htmx(login, club, game_master):
    client = login(game_master)
    response = client.post(pin_url(club), {"url_name": "quests:index"})
    assert response.status_code == 302
    assert response["Location"].endswith(home_url(club))
    body = client.get(home_url(club)).content.decode()
    assert "Pinned" in body
    assert pinned_names(body) == ["quests:index"]


def test_repeat_pin_adds_no_row(login, club, game_master):
    client = login(game_master)
    client.post(pin_url(club), {"url_name": "map:index"}, HTTP_HX_REQUEST="true")
    client.post(pin_url(club), {"url_name": "map:index"}, HTTP_HX_REQUEST="true")
    assert NavPin.objects.filter(membership__user=game_master).count() == 1
    body = login(game_master).get(home_url(club)).content.decode()
    assert pinned_names(body) == ["map:index"]


# --- Move -----------------------------------------------------------------


def test_move_up_and_down(login, club, game_master, rf):
    client = login(game_master)
    options = pinnable_options(club, game_master, rf)
    names = list(options)
    # Pin three links in order.
    for url_name in names[:3]:
        client.post(pin_url(club), {"url_name": url_name}, HTTP_HX_REQUEST="true")

    def order():
        body = login(game_master).get(home_url(club)).content.decode()
        return pinned_names(body)

    assert order() == names[:3]

    # Move the last one up.
    client.post(move_url(club), {"url_name": names[2], "direction": "up"}, HTTP_HX_REQUEST="true")
    assert order() == [names[0], names[2], names[1]]

    # Move the first one down.
    client.post(move_url(club), {"url_name": names[0], "direction": "down"}, HTTP_HX_REQUEST="true")
    assert order() == [names[2], names[0], names[1]]

    # Bottom is a no-op: B is last, moving down does nothing
    client.post(move_url(club), {"url_name": names[1], "direction": "down"}, HTTP_HX_REQUEST="true")
    assert order() == [names[2], names[0], names[1]]

    # Top is a no-op: C is first, moving up does nothing
    client.post(move_url(club), {"url_name": names[2], "direction": "up"}, HTTP_HX_REQUEST="true")
    assert order() == [names[2], names[0], names[1]]


# --- Cap ------------------------------------------------------------------


def test_pin_cap_is_twelve(login, club, game_master, rf):
    client = login(game_master)
    options = pinnable_options(club, game_master, rf)
    assert len(options) >= MAX_PINS + 1, "need at least 13 pinnable links for this test"
    pinned = 0
    for url_name in list(options)[: MAX_PINS + 1]:
        response = client.post(pin_url(club), {"url_name": url_name}, HTTP_HX_REQUEST="true")
        assert response.status_code == 200
        if b"You can pin 12 links" in response.content:
            break
        pinned += 1
    assert pinned == MAX_PINS
    body = login(game_master).get(home_url(club)).content.decode()
    assert len(pinned_names(body)) == MAX_PINS


def test_cap_error_is_inside_home_pinned_and_gone_after_unpin(login, club, game_master, rf):
    client = login(game_master)
    options = pinnable_options(club, game_master, rf)
    assert len(options) >= MAX_PINS + 1, "need at least 13 pinnable links for this test"
    names = list(options)
    # Pin 12 links.
    for url_name in names[:MAX_PINS]:
        response = client.post(pin_url(club), {"url_name": url_name}, HTTP_HX_REQUEST="true")
        assert response.status_code == 200
    # The 13th pin hits the cap: the error fragment swaps #home-pinned.
    response = client.post(pin_url(club), {"url_name": names[MAX_PINS]}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    body = response.content.decode()
    # Nothing precedes the section: the alert is not outside the swap target.
    section_start = body.index('id="home-pinned"')
    assert body.index('<p class="text-danger" role="alert"') > section_start
    # The alert sits inside the section, before the closing </section>.
    section_end = body.index("</section>", section_start)
    inside = body[section_start:section_end]
    assert "You can pin 12 links. Unpin one first." in inside
    assert 'role="alert"' in inside
    # Try the 13th pin again: still exactly one alert, swapped in fresh.
    response = client.post(pin_url(club), {"url_name": names[MAX_PINS]}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    body = response.content.decode()
    assert body.count("You can pin 12 links") == 1
    assert body.count('<p class="text-danger" role="alert"') == 1
    # Unpin one pinned link: the message is gone from the swapped fragment.
    response = client.post(unpin_url(club), {"url_name": names[0]}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    body = response.content.decode()
    assert "You can pin 12 links" not in body
    assert 'role="alert"' not in body
    assert len(pinned_names(body)) == MAX_PINS - 1


# --- Who can pin ----------------------------------------------------------


def test_unknown_url_name_gets_400(login, club, game_master):
    client = login(game_master)
    response = client.post(pin_url(club), {"url_name": "not_a_url_name"}, HTTP_HX_REQUEST="true")
    assert response.status_code == 400


def test_club_home_cannot_be_pinned(login, club, game_master):
    client = login(game_master)
    response = client.post(pin_url(club), {"url_name": "club_home"}, HTTP_HX_REQUEST="true")
    assert response.status_code == 400


def test_admin_only_link_gets_400_for_plain_gm(login, club, game_master):
    client = login(game_master)
    response = client.post(
        pin_url(club), {"url_name": "accounts:whitelist"}, HTTP_HX_REQUEST="true"
    )
    assert response.status_code == 400


def test_player_cannot_pin(login, club, player):
    client = login(player)
    response = client.post(pin_url(club), {"url_name": "map:index"}, HTTP_HX_REQUEST="true")
    assert response.status_code == 403


def test_site_admin_without_membership_cannot_pin(login, club, site_admin):
    client = login(site_admin)
    response = client.post(pin_url(club), {"url_name": "map:index"}, HTTP_HX_REQUEST="true")
    assert response.status_code == 403


# --- Per-membership scoping ----------------------------------------------


def test_pins_are_per_membership(login, club, game_master):
    other_user = User.objects.create_user(
        "othergm@example.com", password="pw", display_name="Other GM"
    )
    Membership.objects.create(user=other_user, club=club, is_game_master=True)
    client = login(game_master)
    client.post(pin_url(club), {"url_name": "map:index"}, HTTP_HX_REQUEST="true")
    client.post(pin_url(club), {"url_name": "quests:index"}, HTTP_HX_REQUEST="true")

    body = login(other_user).get(home_url(club)).content.decode()
    assert pinned_names(body) == []

    body = login(game_master).get(home_url(club)).content.decode()
    assert pinned_names(body) == ["map:index", "quests:index"]


def test_pins_do_not_leak_between_clubs(login, club, other_club, game_master):
    other_user = User.objects.create_user("gm2@example.com", password="pw", display_name="GM 2")
    Membership.objects.create(user=other_user, club=other_club, is_game_master=True)
    client = login(game_master)
    client.post(pin_url(club), {"url_name": "map:index"}, HTTP_HX_REQUEST="true")

    body = login(other_user).get(home_url(other_club)).content.decode()
    assert pinned_names(body) == []

    body = login(game_master).get(home_url(club)).content.decode()
    assert pinned_names(body) == ["map:index"]


# --- Hidden links ---------------------------------------------------------


def test_pin_to_link_whose_feature_is_off_is_hidden(login, club, game_master, club_features_off):
    client = login(game_master)
    client.post(pin_url(club), {"url_name": "quests:index"}, HTTP_HX_REQUEST="true")
    assert NavPin.objects.filter(membership__user=game_master).count() == 1

    club_features_off(club, "quests")
    body = login(game_master).get(home_url(club)).content.decode()
    assert pinned_names(body) == []
    assert "Suggested" in body
    assert NavPin.objects.filter(membership__user=game_master).count() == 1  # row stays
