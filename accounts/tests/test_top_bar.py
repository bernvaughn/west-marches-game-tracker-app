import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse

from accounts import navigation

pytestmark = [pytest.mark.django_db, pytest.mark.story("U61")]

SHORTCUTS = {
    "Dashboard": ("accounts:player_dashboard", "home"),
    "Character": ("characters:mine", "character"),
    "Sessions": ("play_sessions:calendar", "sessions"),
    "Town": ("shops:index", "items"),
    "Stats": ("characters:stats", "character"),
}


def home(login, user, club):
    # Follow redirect for players (dashboard)
    return login(user).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()


def site_home(login, user):
    return login(user).get(reverse("your_clubs")).content.decode()


def bar(body):
    start = body.index('<nav class="site-header')
    return body[start : body.index("</nav>", start)]


def panel(body):
    return body[body.index('id="site-menu"') :]


def section(body, key):
    start = body.index(f"wm-menu-group-{key}")
    return body[start : body.index("</section>", start)]


class _Outside(HTMLParser):
    """Collect shortcut anchors and whether each sits inside the offcanvas."""

    def __init__(self):
        super().__init__()
        self.stack, self.found = [], []

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "input", "img", "hr", "meta", "link", "use"):
            return
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if "wm-shortcut" in classes:
            self.found.append((a, any("offcanvas" in c for _, c in self.stack)))
        self.stack.append((tag, classes))

    def handle_endtag(self, tag):
        while self.stack:
            if self.stack.pop()[0] == tag:
                break


def test_shortcuts_have_icon_label_tooltip_outside_collapse(login, club, player):
    body = bar(home(login, player, club))
    tree = _Outside()
    tree.feed(body)
    by_label = {a["aria-label"]: (a, inside) for a, inside in tree.found}
    assert set(by_label) == set(SHORTCUTS)
    for label, (name, _) in SHORTCUTS.items():
        a, inside = by_label[label]
        assert inside is False
        assert "data-wm-tooltip" in a and a["title"] == label
        assert a["href"] == reverse(name, args=[club.slug])
    assert "<svg" in body[body.index("nav-link wm-shortcut") : body.index("wm-shortcut-label")]


def test_each_shortcut_also_in_its_menu_group(login, club, player):
    body = home(login, player, club)
    for name, key in SHORTCUTS.values():
        assert f'href="{reverse(name, args=[club.slug])}"' in section(body, key)


def test_player_menu_groups(login, club, player):
    body = home(login, player, club)
    assert 'href="{}"'.format(reverse("ledger:index", args=[club.slug])) in section(
        body, "downtime"
    )
    assert 'href="{}"'.format(reverse("map:requests", args=[club.slug])) in section(body, "map")
    club_group = section(body, "club")
    for name in ("accounts:index", "accounts:message_new"):
        assert reverse(name, args=[club.slug]) in club_group
    assert "Message the admins" in club_group
    assert reverse("items:index", args=[club.slug]) in section(body, "items")


def test_admin_gets_people_once_and_no_items_in_club_group(login, club, club_admin):
    body = home(login, club_admin, club)
    group = section(body, "club")
    people = f'href="{reverse("accounts:index", args=[club.slug])}"'
    assert group.count(people) == 1
    assert panel(body).split("<main")[0].count(people) == 1  # the old "Members" link is gone
    assert f'href="{reverse("items:index", args=[club.slug])}"' not in group


def test_agent_access_only_in_game_master_menu(login, club, player, game_master):
    url = reverse("agent_access:index", args=[club.slug])
    body = home(login, game_master, club)
    assert url in section(body, "agent")
    assert url not in bar(body)
    assert url not in home(login, player, club)


def test_logout_last_in_panel_by_post(login, club, club_admin):
    body = home(login, club_admin, club)
    account = section(body, "account")
    panel_body = panel(body)
    head = panel_body[: panel_body.index("</form>")]
    form = head[head.index('<form method="post"') :]
    assert reverse("logout") in form
    assert head.count("<form") == 1 and "wm-menu-logout" in form
    assert 'method="post"' in head
    assert "Sign out" not in account
    assert head.rindex("Club admin") < head.index('action="{}"'.format(reverse("logout")))
    client = login(club_admin)
    client.post(reverse("logout"))
    assert client.get(reverse("club_home", args=[club.slug])).status_code == 302


def test_club_home_follows_menu_groups(login, club, game_master):
    # club_home renders one section per non-empty menu group (MENU_GROUPS order),
    # skipping account and siteadmin; headings render once and in group order.
    body = home(login, game_master, club)
    main = body[body.index("<main") :]
    headings = []
    for m in re.finditer(r"<h2[^>]*>(.*?)</h2>", main, re.S):
        text = re.sub(r"<[^>]+>", "", m.group(1)).strip()
        if text:
            headings.append(text)
    assert len(headings) == len(set(headings)), f"duplicate headings: {headings}"
    assert "Account" not in headings
    assert "Site admin" not in headings
    order = {heading: n for n, (_key, heading, _icon) in enumerate(navigation.MENU_GROUPS)}
    seq = [order[h] for h in headings if h in order]
    assert seq == sorted(seq), f"headings out of menu order: {headings}"


def test_registry_icon_adds_shortcut(registry_empty, rf, club, player):
    navigation.register("items", "B", "club_home", None, 5, icon="shop", shortcut_order=2)
    navigation.register("map", "A", "club_home", None, 1, icon="map", shortcut_order=1)
    navigation.register("map", "Plain", "quests:index", None, 3)
    request = rf.get("/")
    request.user, request.club = player, club
    result = navigation.entries_for(request)
    assert [link.label for link in result["primary"]] == ["A", "B"]
    assert [link.label for link in result["items"]] == ["B"]
    assert result["primary"][0].icon == "map"


@pytest.fixture
def registry_empty(monkeypatch):
    monkeypatch.setattr(navigation, "_entries", [])


def test_hamburger_first_club_name_second_no_brand(login, club, player):
    body = home(login, player, club)
    b = bar(body)
    assert b.index("wm-hamburger") < b.index("club-switcher") < b.index("wm-shortcuts")
    assert "Downtime Market" not in b and "West Marches" not in b
    # Title block now includes club name (e.g., "Dashboard - Club A")
    title_start = body.index("<title>") + len("<title>")
    title_end = body.index("</title>")
    title_text = body[title_start:title_end]
    assert title_text.strip() != ""
    assert club.name in title_text
    assert 'id="site-menu-title">Downtime Market<' in body


def test_hamburger_accessibility_and_panel(login, club, player):
    body = home(login, player, club)
    assert 'aria-label="Open menu"' in bar(body)
    assert 'aria-controls="site-menu"' in bar(body)
    assert 'class="offcanvas offcanvas-start' in body and 'id="site-menu"' in body


def test_no_dropdown_menus_in_bar(login, club, club_admin):
    b = bar(home(login, club_admin, club))
    for dead in ("nav-menu", "nav-gm", "nav-admin", ">Menu<", "navbar-collapse", "Club admin"):
        assert dead not in b


def shortcut_labels(body):
    """Labels of the top bar shortcuts, in DOM order."""
    return re.findall(
        r'<a[^>]*class="[^"]*wm-shortcut[^"]*"[^>]*aria-label="([^"]+)"',
        body,
    )


def test_shortcut_ranks_in_order(login, club, player):
    b = bar(home(login, player, club))
    pos = [b.index(f"wm-shortcut-rank-{i}") for i in range(1, 6)]
    assert pos == sorted(pos)
    assert b.count("data-wm-tooltip") >= 5


@pytest.mark.story("U238")
def test_top_bar_exact_label_order(login, club, player):
    """The bar shows exactly Dashboard, Character, Town, Sessions, Stats."""
    labels = shortcut_labels(bar(home(login, player, club)))
    assert labels == ["Dashboard", "Character", "Town", "Sessions", "Stats"]


@pytest.mark.story("U239")
def test_top_bar_five_links_rest_in_side_menu(login, club, player):
    """Only five links are in the bar; Quests, Downtime, Map and The Fallen
    live in the side menu. There is no Shops entry; Town is in Items."""
    labels = shortcut_labels(bar(home(login, player, club)))
    assert labels == ["Dashboard", "Character", "Town", "Sessions", "Stats"]
    b = bar(home(login, player, club))
    for missing in ("Quests", "Downtime", "Map", "The Fallen"):
        assert f'aria-label="{missing}"' not in b
    assert 'aria-label="Shops"' not in b
    assert 'aria-label="Town"' in b
    panel_body = panel(home(login, player, club))
    menu_links = re.findall(r'<a class="wm-menu-link[^>]*>.*?</a>', panel_body, re.S)
    menu_labels = {re.sub(r"<[^>]+>", "", m).strip() for m in menu_links}
    assert "Shops" not in menu_labels
    assert "Town" in menu_labels
    assert reverse("quests:index", args=[club.slug]) in section(home(login, player, club), "quests")
    assert reverse("downtime:play", args=[club.slug]) in section(
        home(login, player, club), "downtime"
    )
    assert reverse("map:index", args=[club.slug]) in section(home(login, player, club), "map")
    assert reverse("characters:fallen", args=[club.slug]) in section(
        home(login, player, club), "character"
    )
    assert reverse("shops:index", args=[club.slug]) in section(home(login, player, club), "items")


@pytest.mark.story("U238")
def test_shortcuts_for_still_reaches_moved_links(rf, login, club, player):
    """shortcuts_for still lists quests, map, downtime and shops with URLs,
    even though they are no longer top bar shortcuts."""
    from accounts.keyboard_shortcuts import shortcuts_for
    from accounts.models import Membership

    request = rf.get("/")
    request.user = player
    request.club = club
    request.membership = Membership.objects.filter(user=player, club=club).first()
    result = shortcuts_for(request)
    by_id = {sc["id"]: sc for sc in result}
    for sc_id in ("quests", "map", "downtime", "shops"):
        assert sc_id in by_id, f"{sc_id} shortcut missing"
        assert by_id[sc_id]["url"] is not None, f"{sc_id} shortcut has no URL"


@pytest.mark.story("U121")
def test_dashboard_is_first_shortcut(login, club, player):
    b = bar(home(login, player, club))
    # Dashboard is rank 1, should appear first
    assert b.index("wm-shortcut-rank-1") < b.index("wm-shortcut-rank-2")
    # Verify it has the right href and attributes
    assert 'aria-label="Dashboard"' in b
    assert f'href="/c/{club.slug}/accounts/dashboard/"' in b
    assert 'title="Dashboard"' in b
    assert "data-wm-tooltip" in b


@pytest.mark.story("U121")
def test_dashboard_current_on_dashboard_page(login, club, player, character):
    body = (
        login(player)
        .get(reverse("accounts:player_dashboard", args=[club.slug]), follow=True)
        .content.decode()
    )
    b = bar(body)
    dash_rank1 = b[b.index("wm-shortcut-rank-1") : b.index("wm-shortcut-rank-2")]
    assert 'aria-current="page"' in dash_rank1


@pytest.mark.story("U121")
def test_dashboard_current_on_club_home_for_gm_admin(login, club, game_master, club_admin):
    # GMs and admins with no selected character see club_home instead of dashboard
    for user in (game_master, club_admin):
        body = (
            login(user).get(reverse("club_home", args=[club.slug]), follow=False).content.decode()
        )
        b = bar(body)
        dash_rank1 = b[b.index("wm-shortcut-rank-1") : b.index("wm-shortcut-rank-2")]
        assert 'aria-current="page"' in dash_rank1, f"Dashboard not current for {user}"


@pytest.mark.story("U121")
def test_dashboard_shows_for_gm_and_admin(login, club, game_master, club_admin):
    for user in (game_master, club_admin):
        body = home(login, user, club)
        b = bar(body)
        assert 'aria-label="Dashboard"' in b
        assert f'href="/c/{club.slug}/accounts/dashboard/"' in b


def test_groups_per_role(login, club, player, game_master, club_admin):
    p = panel(home(login, player, club))
    assert "wm-nav-mark-gm" not in p and "wm-nav-mark-admin" not in p
    assert "wm-nav-mark-gm" in panel(home(login, game_master, club))
    assert "wm-nav-mark-admin" in panel(home(login, club_admin, club))


def test_empty_group_hidden(login, club, player, monkeypatch):
    monkeypatch.setattr(
        navigation, "_entries", [e for e in navigation._entries if e.group != "map"]
    )
    assert "wm-menu-group-map" not in home(login, player, club)


def test_no_club_user_gets_panel_and_logout(login, player):
    body = login(player).get(reverse("your_clubs")).content.decode()
    assert 'aria-label="Open menu"' in bar(body)
    assert "Sign out" not in bar(body)
    # User without club gets account section in panel
    assert "wm-menu-group-account" in panel(body)
    assert reverse("logout") in panel(body)


def test_site_admin_without_club_sees_site_links(login, site_admin):
    p = panel(login(site_admin).get(reverse("home")).content.decode())
    assert reverse("site_clubs") in p and reverse("site_settings") in p


def test_nowrap_beats_bootstrap_flex_wrap_inherit(login, club, player):
    """Bootstrap sets flex-wrap: inherit at (0,2,0); our nowrap rule must match it."""
    b = bar(home(login, player, club))
    assert re.match(r'<nav class="site-header[^>]*>\s*<div class="container-fluid wm-topbar"', b)
    css = (Path(settings.BASE_DIR) / "static/css/components.css").read_text()
    rule = re.search(r"\.site-header > \.wm-topbar \{([^}]*)\}", css)
    assert rule and "flex-wrap: nowrap" in rule.group(1)


def test_skip_link_and_main_id(login, player):
    html = site_home(login, player)
    assert 'href="#main"' in html
    assert html.index('href="#main"') < html.index('<nav class="site-header')
    assert '<main id="main"' in html


def test_icon_only_buttons_have_tooltips(login, player):
    html = site_home(login, player)
    assert 'title="Open menu" data-wm-tooltip' in html
    assert 'title="Close menu" data-wm-tooltip' in html


@pytest.mark.story("U121")
def test_character_picker_and_club_name_truncate_on_phone():
    css = Path("static/css/components.css").read_text()
    picker = css[css.index(".site-header .character-selector .character-name-text {") :]
    picker = picker[: picker.index("}")]
    for rule in ("overflow: hidden", "text-overflow: ellipsis", "white-space: nowrap"):
        assert rule in picker
    assert ".site-header .character-selector .dropdown-toggle { display: inline-flex" in css
    phone = css[css.index("@media (max-width: 575.98px) {\n  .site-header") :]
    phone = phone[: phone.index("\n}")]
    # The club name stays on a phone (U32); it is cut short, not hidden.
    assert ".club-switcher { display: none" not in phone
    assert ".club-name { max-width:" in phone
    assert ".character-selector .dropdown-toggle { max-width:" in phone


def _chars(club, player, *names):
    from accounts.models import Membership
    from player_characters.models import Character

    owner = Membership.objects.get(user=player, club=club)
    for name in names:
        Character.objects.create(club=club, owner=owner, name=name)


@pytest.mark.story("U685")
def test_one_club_shows_name_as_plain_text(club, player, login):
    top = bar(home(login, player, club))
    assert '<span class="navbar-text club-name"' in top
    assert "dropdown-toggle club-name" not in top
    assert 'dropdown-menu"><li><a class="dropdown-item' not in top


@pytest.mark.story("U685")
def test_two_clubs_keep_the_switcher(club, other_club, player, login):
    from accounts.models import Membership

    Membership.objects.create(user=player, club=other_club)
    top = bar(home(login, player, club))
    assert "dropdown-toggle club-name" in top
    assert top.count('class="dropdown-item') >= 2


@pytest.mark.story("U684")
def test_switcher_button_shows_portrait_with_accessible_name(club, player, login):
    _chars(club, player, "Aria", "Wren")
    top = bar(home(login, player, club))
    button = top[top.index("dropdown-toggle d-inline-flex") :]
    button = button[: button.index("</button>")]
    assert "wm-portrait--sm" in button
    assert 'aria-label="Acting as ' in button
    assert 'title="' in button
    assert "d-none d-sm-inline-flex" not in button


@pytest.mark.story("U684")
def test_single_character_has_phone_portrait_and_text_wrapper(club, player, login):
    _chars(club, player, "Aria")
    top = bar(home(login, player, club))
    span = top[top.index('<span class="navbar-text character-name"') :]
    assert '<span class="d-sm-none">' in span
    assert '<span class="character-name-text">Acting as Aria</span>' in span


@pytest.mark.story("U684")
def test_phone_top_bar_css_gives_club_name_room():
    css = Path("static/css/components.css").read_text()
    phone = css[css.index("@media (max-width: 575.98px) {\n  .site-header") :]
    phone = phone[: phone.index("\n}")]
    assert ".wm-avatar { display: none" not in phone
    assert ".club-switcher { flex: 1 1 auto" in phone
