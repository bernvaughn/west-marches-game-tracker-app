import pathlib
import re
from html.parser import HTMLParser

import pytest
from django.contrib.staticfiles import finders
from django.test import RequestFactory
from django.urls import reverse

from accounts import navigation
from accounts.apps import is_admin, is_gm, is_gm_or_admin, is_member
from accounts.templatetags.accounts_tags import menu_sections

pytestmark = pytest.mark.django_db

ROOT = pathlib.Path(__file__).resolve().parents[2]


def page(login, user, club):
    return login(user).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()


def q(url):
    return f'href="{url}"'


def hrefs(body):
    return set(re.findall(r'href="([^"]+)"', body))


def nav_html(body):
    start = body.index('id="site-menu"')
    return body[start : body.index("wm-menu-logout", start)]


GM_ONLY = ("agent_access:batches", "agent_access:connections")


@pytest.mark.story("U29")
def test_player_sees_menu_only(login, club, player):
    nav = nav_html(page(login, player, club))
    assert "wm-menu-group-character" in nav
    assert "wm-nav-mark-gm" not in nav and "wm-nav-mark-admin" not in nav
    for name in (
        "accounts:whitelist",
        "accounts:message_inbox",
        "shops:manage_list",
        "map:map_create",
        *GM_ONLY,
    ):
        assert q(reverse(name, args=[club.slug])) not in nav
    assert q(reverse("map:requests", args=[club.slug])) in nav


@pytest.mark.story("U29")
def test_game_master_menu(login, club, game_master):
    nav = nav_html(page(login, game_master, club))
    assert "wm-nav-mark-gm" in nav and "wm-nav-mark-admin" not in nav
    for name in (
        "map:requests",
        "agent_access:batches",
    ):
        assert q(reverse(name, args=[club.slug])) in nav
    assert q(reverse("map:map_create", args=[club.slug])) not in nav


@pytest.mark.story("U29")
def test_club_admin_menus(login, club, club_admin):
    nav = nav_html(page(login, club_admin, club))
    assert "wm-nav-mark-gm" in nav and "wm-nav-mark-admin" in nav
    assert q(reverse("accounts:whitelist", args=[club.slug])) in nav
    assert q(reverse("map:map_create", args=[club.slug])) in nav
    assert q(reverse("agent_access:proposed_items", args=[club.slug])) in nav
    assert "Invites" in nav and "Invited people" not in nav
    for name in GM_ONLY:
        assert q(reverse(name, args=[club.slug])) not in nav
    assert q(reverse("site_clubs")) not in nav


@pytest.mark.story("U651")
@pytest.mark.parametrize("name", ["invites:links", "invites:requests"])
def test_invites_menu_entry_stays_active_on_other_tabs(login, club, club_admin, name):
    body = login(club_admin).get(reverse(name, args=[club.slug])).content.decode()
    href = reverse("accounts:whitelist", args=[club.slug])
    link = re.search(rf'<a [^>]*href="{href}"[^>]*>', body)
    assert link and 'aria-current="page"' in link.group(0)


@pytest.mark.story("U29")
def test_site_admin_sees_everything(login, club, site_admin):
    from accounts.models import Membership

    Membership.objects.create(user=site_admin, club=club)
    nav = nav_html(page(login, site_admin, club))
    assert q(reverse("site_clubs")) in nav and reverse("site_settings") in nav
    for name in GM_ONLY:
        assert q(reverse(name, args=[club.slug])) in nav


@pytest.mark.story("U29")
def test_empty_group_hidden(login, club, game_master, monkeypatch):
    monkeypatch.setattr(
        navigation, "_entries", [e for e in navigation._entries if e.audience != "gm"]
    )
    nav = nav_html(page(login, game_master, club))
    assert "wm-menu-group-agent" not in nav
    assert "wm-nav-mark-gm" not in nav


@pytest.mark.story("U29")
def test_old_nav_links_still_reachable(login, club, player, club_admin, game_master):
    expected = {
        "player": [
            "accounts:index",
            "accounts:message_new",
            "characters:mine",
            "characters:directory",
            "characters:create",
            "items:index",
            "shops:index",
            "ledger:index",
            "map:index",
            "map:requests",
            "quests:index",
        ],
        "admin": [
            "accounts:whitelist",
            "accounts:message_inbox",
            "shops:manage_list",
            "shops:rotation_list",
            "quests:manage",
            "agent_access:proposed_items",
            "agent_access:index",
            "items:index",
            "accounts:index",
            "characters:index",
        ],
        "gm": [
            "agent_access:index",
            "agent_access:connections",
            "agent_access:batches",
            "characters:index",
        ],
    }
    users = {"player": player, "admin": club_admin, "gm": game_master}
    for who, names in expected.items():
        links = hrefs(nav_html(page(login, users[who], club)))
        for name in names:
            assert reverse(name, args=[club.slug]) in links, (who, name)
        assert reverse("password_change") in links


@pytest.fixture
def registry(monkeypatch):
    entries = []
    monkeypatch.setattr(navigation, "_entries", entries)
    return entries


class _Tree(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.inside = [], {}

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "input", "img", "hr", "meta", "link"):
            return
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        in_collapse = any(c for _, c in self.stack if "offcanvas" in c)
        for key in (
            "user-name",
            "club-name",
            "character-selector",
            "character-name",
            "approvals-menu",
            "logout",
        ):
            if key in classes:
                self.inside[key] = in_collapse
        self.stack.append((tag, classes))

    def handle_endtag(self, tag):
        while self.stack:
            t, _ = self.stack.pop()
            if t == tag:
                break


@pytest.mark.story("U34")
def test_always_visible_items_outside_collapse(login, club, game_master, character):

    body = page(login, game_master, club)
    header = body[
        body.index('<nav class="site-header') : body.index(
            "</nav>", body.index('<nav class="site-header')
        )
    ]
    tree = _Tree()
    tree.feed(header)
    for key in ("user-name", "club-name", "character-name"):
        assert tree.inside.get(key) is False, key
    assert "logout" not in tree.inside  # U61: Log out lives in the side panel
    for dead in ("nav-menu", "nav-gm", "nav-admin", "navbar-collapse"):
        assert dead not in header


@pytest.mark.story("U34")
def test_busy_header_keeps_everything_outside_collapse(login, club, club_admin, player):
    """A GM/admin with approvals and several characters still gets every top-bar item."""
    from accounts.models import Membership, Message
    from player_characters.models import Character

    admin_m = Membership.objects.get(user=club_admin, club=club)
    admin_m.is_game_master = True
    admin_m.save()
    for name in ("Thaddeus Longername the Third", "Second"):
        Character.objects.create(club=club, owner=admin_m, name=name)
    sender = Membership.objects.get(user=player, club=club)
    Message.objects.create(club=club, sender=sender, body="hi")
    body = page(login, club_admin, club)
    header = body[: body.index("</nav>", body.index('<nav class="site-header'))]
    tree = _Tree()
    tree.feed(header)
    for key in ("user-name", "club-name", "character-selector", "approvals-menu"):
        assert tree.inside.get(key) is False, key
    assert "Sign out" not in header  # U61: in the side panel


@pytest.mark.story("U29")
def test_cross_club_nav_has_no_other_club(login, club, other_club, player):
    assert other_club.slug not in nav_html(page(login, player, club))


@pytest.mark.story("U29")
def test_no_nav_partials_remain():
    skip = {".venv", "node_modules", ".git"}
    found = [p for p in ROOT.rglob("_nav.html") if not skip & set(p.parts)]
    assert found == []


@pytest.mark.story("U168")
def test_nav_entry_and_link_audience_default_to_player():
    assert navigation.NavEntry("club", "People", "accounts:index", None, 100).audience == "player"
    assert navigation.NavLink("People", "/club/", "accounts:index", False).audience == "player"


@pytest.mark.story("U168")
@pytest.mark.parametrize(
    "group,check,expected",
    [
        ("admin", is_admin, "admin"),
        ("gm", is_gm_or_admin, "gm"),  # owner's rule: open to both -> gm
        ("gm", is_gm, "gm"),
        ("club", is_member, "player"),
        ("account", lambda r: True, "player"),
        ("siteadmin", lambda r: True, "admin"),
    ],
)
def test_derive_audience(group, check, expected):
    assert navigation._derive_audience(group, check) == expected


@pytest.mark.story("U168")
def test_registered_entries_keep_their_audience(club, game_master, club_admin):
    from accounts.models import Membership

    factory = RequestFactory()
    for user in (game_master, club_admin):
        request = factory.get(reverse("club_home", args=[club.slug]))
        request.user = user
        request.club = club
        request.membership = Membership.objects.get(user=user, club=club)
        nav = navigation.entries_for(request)
        for _group, links in nav.items():
            assert all(link.audience in {"player", "gm", "admin"} for link in links)

    # Audience is driven by the check, not the group name: admin audience only
    # from an is_admin check or the siteadmin group; player links
    # never carry an is_gm*/is_admin check.
    for entry in navigation._entries:
        if entry.audience == "admin":
            assert entry.check is navigation.is_admin or entry.group == "siteadmin"
        elif entry.audience == "player":
            assert entry.check not in (
                navigation.is_admin,
                navigation.is_gm,
                navigation.is_gm_or_admin,
            )


@pytest.mark.story("U29")
def test_menu_sections_drops_repeat_url_first_section_wins(registry, rf, club, player):
    url = reverse("club_home", args=[club.slug])
    navigation.register("agent", "Late", "club_home", None, 9)
    navigation.register("home", "Early", "club_home", None, 1)
    request = rf.get("/")
    request.user = player
    request.club = club
    nav = navigation.entries_for(request)
    urls_by_section = {k: [link.url for link in links] for k, _h, _i, links in menu_sections(nav)}
    # home comes before agent in MENU_GROUPS: first section wins; empty agent dropped.
    assert urls_by_section.get("home") == [url]
    assert "agent" not in urls_by_section


@pytest.mark.story("U168")
def test_no_font_icon_markup_in_side_menu(login, club, player):
    nav = nav_html(page(login, player, club))
    assert "bi bi-" not in nav


@pytest.mark.story("U168")
def test_side_menu_svg_icons_exist_in_sprite(login, club, player):
    sprite = finders.find("vendor/bootstrap-icons-1.11.3/bootstrap-icons.svg")
    assert sprite is not None, "bootstrap-icons sprite not found"
    svg = pathlib.Path(sprite).read_text()
    nav = nav_html(page(login, player, club))
    for m in re.finditer(r'<svg class="wm-icon"[^>]*><use href="[^"]*#([^"]+)"', nav):
        assert f'id="{m.group(1)}"' in svg, m.group(1)


@pytest.mark.story("U29")
def test_shortcut_skipped_for_non_player_audience(registry, rf, club, game_master):
    from accounts.models import Membership

    navigation.register(
        "agent", "B", "club_home", navigation.is_gm, 5, icon="shop", shortcut_order=2
    )
    request = rf.get("/")
    request.user = game_master
    request.club = club
    request.membership = Membership.objects.get(user=game_master, club=club)
    result = navigation.entries_for(request)
    assert result["primary"] == []


@pytest.mark.story("U168")
def test_superuser_sees_site_admin_group(login, club, site_admin):
    from accounts.models import Membership

    Membership.objects.create(user=site_admin, club=club)
    nav = nav_html(page(login, site_admin, club))
    assert "wm-menu-group-siteadmin" in nav
    assert "Site admin" in nav
    assert reverse("site_clubs") in nav


@pytest.mark.story("U168")
def test_non_superuser_does_not_see_site_admin_group(login, club, game_master):
    nav = nav_html(page(login, game_master, club))
    assert "wm-menu-group-siteadmin" not in nav
    assert "Site admin" not in nav


@pytest.mark.story("U168")
def test_gm_links_carry_gm_colour_and_mark(login, club, game_master):
    nav = nav_html(
        login(game_master).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()
    )
    assert "wm-nav-link-gm" in nav and "wm-nav-mark-gm" in nav
    assert '<span class="wm-nav-mark wm-nav-mark-gm">GM</span>' in nav
    assert "wm-nav-link-admin" not in nav


@pytest.mark.story("U168")
def test_admin_links_carry_admin_colour_and_mark(login, club, club_admin):
    nav = nav_html(
        login(club_admin).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()
    )
    assert "wm-nav-link-admin" in nav and "wm-nav-mark-admin" in nav
    assert '<span class="wm-nav-mark wm-nav-mark-admin">Admin</span>' in nav


@pytest.mark.story("U168")
def test_player_sees_no_colour_mark_or_key(login, club, player):
    nav = nav_html(
        login(player).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()
    )
    assert "wm-nav-link-gm" not in nav and "wm-nav-link-admin" not in nav
    assert "wm-nav-mark" not in nav
    assert "wm-menu-group-key" not in nav


@pytest.mark.story("U168")
def test_key_shows_only_roles_the_person_has(
    login, club, player, game_master, club_admin, site_admin
):
    gm_nav = nav_html(
        login(game_master).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()
    )
    assert "wm-menu-group-key" in gm_nav
    assert "wm-nav-key-swatch-gm" in gm_nav
    assert "wm-nav-key-swatch-admin" not in gm_nav

    admin_nav = nav_html(
        login(club_admin).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()
    )
    assert "wm-nav-key-swatch-admin" in admin_nav

    player_nav = nav_html(
        login(player).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()
    )
    assert "wm-menu-group-key" not in player_nav

    super_nav = nav_html(
        login(site_admin).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()
    )
    assert "wm-nav-key-swatch-gm" in super_nav and "wm-nav-key-swatch-admin" in super_nav


@pytest.mark.story("U168")
def test_gm_or_admin_links_show_as_gm_for_club_admin_too(login, club, club_admin):
    # Owner's rule: a link open to both GMs and club admins shows as GM use.
    nav = nav_html(
        login(club_admin).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()
    )
    assert "wm-nav-link-gm" in nav and "wm-nav-mark-gm" in nav


def h2_texts(body):
    """Extract h2 heading texts from the page body, excluding the site menu title."""
    texts = []
    for match in re.finditer(r"<h2[^>]*>(.*?)</h2>", body, re.DOTALL):
        if 'id="site-menu-title"' in match.group(0):
            continue
        inner = match.group(1)
        text = re.sub(r"<[^>]+>", "", inner)
        text = " ".join(text.split())
        if text:
            texts.append(text)
    return texts


@pytest.mark.story("U60")
def test_club_home_headings_appear_once(login, club, player, game_master, club_admin, site_admin):
    """Each club home section heading appears exactly once (C2 / U60)."""
    for user in (player, game_master, club_admin, site_admin):
        body = page(login, user, club)
        headings = h2_texts(body)
        for heading in headings:
            assert headings.count(heading) == 1, f"Duplicate heading: {heading!r}"
    gm_headings = h2_texts(page(login, game_master, club))
    assert "Downtime and money" not in gm_headings, gm_headings
    admin_headings = h2_texts(page(login, club_admin, club))
    assert "Downtime and money" not in admin_headings, admin_headings
    assert "Downtime and money" in page(login, game_master, club)
    assert "Club admin" not in h2_texts(page(login, player, club))


@pytest.mark.story("U60")
def test_club_home_gm_admin_links_appear_once(login, club, game_master, club_admin):
    """GM and Admin section links still appear on the club home (C2 / U60)."""
    gm_urls = [
        reverse("agent_access:index", args=[club.slug]),
        reverse("map:requests", args=[club.slug]),
        reverse("characters:index", args=[club.slug]),
    ]
    admin_urls = [
        reverse("accounts:whitelist", args=[club.slug]),
        reverse("shops:manage_list", args=[club.slug]),
        reverse("quests:manage", args=[club.slug]),
        reverse("items:index", args=[club.slug]),
    ]

    body = page(login, game_master, club)
    for url in gm_urls:
        assert url in body, f"GM link missing: {url}"

    body = page(login, club_admin, club)
    for url in admin_urls:
        assert url in body, f"Admin link missing: {url}"
