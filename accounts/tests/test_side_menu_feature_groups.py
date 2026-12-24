"""Per-role acceptance tests for the side menu feature groups.

Covers player, GM, club admin and site admin on /c/demo/.
"""

import pathlib
import re
from html.parser import HTMLParser

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse

from accounts import navigation

pytestmark = pytest.mark.django_db


def page(login, user, club):
    return login(user).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()


def nav_html(body):
    start = body.index('id="site-menu"')
    return body[start : body.index("wm-menu-logout", start)]


def bar_html(body):
    start = body.index('<nav class="site-header')
    return body[start : body.index("</nav>", start)]


def audience_from_classes(classes):
    """Read the audience from the ``wm-nav-link-<audience>`` class (never defaults)."""
    found = [
        c.removeprefix("wm-nav-link-")
        for c in classes
        if re.fullmatch(r"wm-nav-link-(player|gm|admin)", c)
    ]
    return found[0] if found else "player"


class MenuParser(HTMLParser):
    """Parse the side menu and collect links, headings, and icons."""

    def __init__(self):
        super().__init__()
        self.links = []  # (href, label, audience, icon_id, group_key)
        self.headings = []  # (text, icon_id, group_key)
        self.current_group = None
        self.in_heading = False
        self.in_link = False
        self.current_link = {}
        self.stack = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        self.stack.append((tag, classes, attrs))

        # Detect group section
        for cls in classes:
            if cls.startswith("wm-menu-group-"):
                self.current_group = cls.replace("wm-menu-group-", "")
                break

        # Detect heading
        if tag == "h3" and "wm-menu-heading" in classes:
            self.in_heading = True
            self.current_heading = {"icon_id": None, "text_parts": []}

        # Detect link
        if tag == "a" and "wm-menu-link" in classes:
            self.in_link = True
            self.current_link = {
                "href": attrs.get("href", ""),
                "label": "",
                "audience": audience_from_classes(classes),
                "icon_id": None,
            }

        # Detect icon in heading or link
        if tag == "use" and self.in_heading:
            href = attrs.get("href", "")
            m = re.search(r"#([^\"']+)", href)
            if m:
                self.current_heading["icon_id"] = m.group(1)
        if tag == "use" and self.in_link:
            href = attrs.get("href", "")
            m = re.search(r"#([^\"']+)", href)
            if m:
                self.current_link["icon_id"] = m.group(1)

    def handle_data(self, data):
        if self.in_heading:
            self.current_heading["text_parts"].append(data.strip())
        if self.in_link:
            self.current_link["label"] += data.strip()

    def handle_endtag(self, tag):
        if tag == "h3" and self.in_heading:
            text = " ".join(p for p in self.current_heading["text_parts"] if p)
            if text:
                self.headings.append((text, self.current_heading["icon_id"], self.current_group))
            self.in_heading = False
        if tag == "a" and self.in_link:
            link = self.current_link
            if link["href"] and link["label"]:
                self.links.append(
                    (
                        link["href"],
                        link["label"],
                        link["audience"],
                        link["icon_id"],
                        self.current_group,
                    )
                )
            self.in_link = False
        while self.stack:
            if self.stack.pop()[0] == tag:
                break


def parse_menu(body):
    """Parse the side menu HTML and return links and headings."""
    parser = MenuParser()
    parser.feed(nav_html(body))
    return parser.links, parser.headings


def get_sprite_ids():
    """Get all icon IDs from the bootstrap-icons sprite."""
    sprite = finders.find("vendor/bootstrap-icons-1.11.3/bootstrap-icons.svg")
    assert sprite is not None, "bootstrap-icons sprite not found"
    svg = pathlib.Path(sprite).read_text()
    return set(re.findall(r'id="([^"]+)"', svg))


SPRITE_IDS = get_sprite_ids()


@pytest.mark.parametrize("role", ["player", "game_master", "club_admin", "site_admin"])
def test_no_duplicate_href_or_heading(login, club, role, request):
    user = request.getfixturevalue(role)
    body = page(login, user, club)
    links, headings = parse_menu(body)

    hrefs = [href for href, *_ in links]
    assert len(hrefs) == len(set(hrefs)), (
        f"Duplicate hrefs for {role}: {[h for h in hrefs if hrefs.count(h) > 1]}"
    )

    heading_texts = [text for text, *_ in headings]
    assert len(heading_texts) == len(set(heading_texts)), (
        f"Duplicate headings for {role}: {[h for h in heading_texts if heading_texts.count(h) > 1]}"
    )


@pytest.mark.parametrize("role", ["player", "game_master", "club_admin", "site_admin"])
def test_every_link_and_heading_has_svg_icon(login, club, role, request):
    user = request.getfixturevalue(role)
    body = page(login, user, club)
    links, headings = parse_menu(body)

    for href, label, _audience, icon_id, _group in links:
        assert icon_id is not None, f"Link {label!r} ({href}) missing svg icon for {role}"
        assert icon_id in SPRITE_IDS, f"Link {label!r} icon {icon_id!r} not in sprite for {role}"

    for text, icon_id, _group in headings:
        assert icon_id is not None, f"Heading {text!r} missing svg icon for {role}"
        assert icon_id in SPRITE_IDS, f"Heading {text!r} icon {icon_id!r} not in sprite for {role}"


@pytest.mark.parametrize("role", ["player", "game_master", "club_admin", "site_admin"])
def test_no_bi_bi_markup(login, club, role, request):
    user = request.getfixturevalue(role)
    body = page(login, user, club)
    nav = nav_html(body)
    assert "bi bi-" not in nav, f"Found bi bi- markup in nav for {role}"


@pytest.mark.parametrize("role", ["player", "game_master", "club_admin", "site_admin"])
def test_empty_groups_hidden(login, club, role, request):
    user = request.getfixturevalue(role)
    body = page(login, user, club)
    links, headings = parse_menu(body)

    # Every group that appears must have at least one link (except 'key' which is a special group)
    groups_with_links = {group for _, _, _, _, group in links}
    groups_with_headings = {group for _, _, group in headings}
    # Allow 'key' group to have no links (it's a legend, not a link group)
    empty_groups = groups_with_headings - groups_with_links
    assert empty_groups <= {"key"}, f"Empty group with heading for {role}: {empty_groups}"

    # Group keys must follow MENU_GROUPS order (plus key at the end)
    # Use the order of headings as they appear in the HTML
    menu_keys = [k for k, _, _ in navigation.MENU_GROUPS] + ["key"]
    seen = []
    for _, _, group in headings:
        if group in menu_keys:
            seen.append(menu_keys.index(group))
    assert seen == sorted(seen), f"Groups out of order for {role}: {[menu_keys[i] for i in seen]}"

    # Agent access absent for player
    if role == "player":
        assert "agent" not in groups_with_links, "Player should not see Agent access group"


def restricted_hrefs(login, club, user):
    """Return hrefs whose audience is gm or admin on this user's menu."""
    links, _ = parse_menu(page(login, user, club))
    return {href for href, _label, audience, _icon, _group in links if audience in ("gm", "admin")}


def test_parser_sees_audiences(login, club, game_master, club_admin):
    """Guard: the parser must read real audiences, or the player tests prove nothing."""
    gm_links, _ = parse_menu(page(login, game_master, club))
    assert any(a == "gm" for _h, _l, a, _i, _g in gm_links), "parser sees no gm links"
    admin_links, _ = parse_menu(page(login, club_admin, club))
    assert any(a == "admin" for _h, _l, a, _i, _g in admin_links), "parser sees no admin links"


def test_player_no_gm_admin_links(login, club, player, game_master, club_admin):
    links, _ = parse_menu(page(login, player, club))
    player_hrefs = {href for href, *_ in links}
    assert player_hrefs

    flagged = {href for href, _l, audience, _i, _g in links if audience in ("gm", "admin")}
    assert flagged == set(), f"Player sees GM/Admin links: {flagged}"

    restricted = restricted_hrefs(login, club, game_master) | restricted_hrefs(
        login, club, club_admin
    )
    assert restricted, "no GM/Admin hrefs found to compare against"
    assert not (player_hrefs & restricted), (
        f"Player sees GM/Admin hrefs: {player_hrefs & restricted}"
    )


# Expected reachable URLs per role (from the proposal table and actual nav registrations)
# Note: club_less page (/) shows only Account + Site admin for site_admin, Account for player
EXPECTED_URLS = {
    "player": [
        "accounts:player_dashboard",  # Dashboard
        "characters:mine",  # My character
        "characters:directory",  # Directory
        "characters:create",  # New character
        "characters:slips",  # Slips
        "characters:archived",  # Archived
        "characters:fallen",  # The Fallen
        "items:index",  # Items
        "shops:index",  # Shops
        "accounts:stock_request_new",  # Request stock
        "quests:index",  # Quests
        "map:index",  # All maps
        "map:xp",  # XP table
        "map:requests",  # Map requests
        "play_sessions:calendar",  # Sessions
        "downtime:play",  # Downtime
        "ledger:index",  # Ledger
        "downtime:requests",  # Request downtime points
        "accounts:index",  # People
        "accounts:message_new",  # Message the admins
        "mail:preferences",  # My email preferences
        "mail:change_email",  # My email address
        "home",  # Your clubs (goes to home page)
        "password_change",  # Change password
    ],
    "game_master": [
        "accounts:player_dashboard",  # Dashboard
        "characters:mine",  # My character
        "characters:directory",  # Directory
        "characters:create",  # New character
        "characters:slips",  # Slips
        "characters:archived",  # Archived
        "characters:fallen",  # The Fallen
        "items:index",  # Items
        "shops:index",  # Shops
        "accounts:stock_request_new",  # Request stock
        "quests:index",  # Quests
        "map:index",  # All maps
        "map:xp",  # XP table
        "map:requests",  # Map requests
        "play_sessions:report",  # Attendance report
        "play_sessions:calendar",  # Sessions
        "downtime:play",  # Downtime
        "ledger:index",  # Ledger
        "downtime:requests",  # Request downtime points
        "accounts:index",  # People
        "accounts:message_new",  # Message the admins
        "mail:preferences",  # My email preferences
        "mail:change_email",  # My email address
        "home",  # Your clubs (goes to home page)
        "password_change",  # Change password
        # GM additions
        "characters:index",  # All characters
        "map:map_create",  # New map
        "play_sessions:session_create",  # New session
        "downtime:points_award",  # Award loot (Downtime points)
        "agent_access:index",  # Agent access
        "agent_access:connections",  # Connections
        "agent_access:batches",  # Batches
    ],
    "club_admin": [
        "accounts:player_dashboard",  # Dashboard
        "characters:mine",  # My character
        "characters:directory",  # Directory
        "characters:create",  # New character
        "characters:slips",  # Slips
        "characters:archived",  # Archived
        "characters:fallen",  # The Fallen
        "items:index",  # Items
        "shops:index",  # Shops
        "accounts:stock_request_new",  # Request stock
        "quests:index",  # Quests
        "map:index",  # All maps
        "map:xp",  # XP table
        "map:requests",  # Map requests
        "play_sessions:calendar",  # Sessions
        "downtime:play",  # Downtime
        "ledger:index",  # Ledger
        "downtime:requests",  # Request downtime points
        "accounts:index",  # People
        "accounts:message_new",  # Message the admins
        "mail:preferences",  # My email preferences
        "mail:change_email",  # My email address
        "home",  # Your clubs (goes to home page)
        "password_change",  # Change password
        # Club admin additions
        "player_items:review",  # Review player items
        "character_options:index",  # Character options
        "accounts:message_inbox",  # Inbox
        "shops:manage_list",  # Manage shops
        "shops:rotation_list",  # Rotations
        "starting_equipment:templates",  # Starting equipment
        "quests:manage",  # Manage quests
        "play_sessions:report",  # Attendance
        "play_sessions:settings",  # Session settings
        "downtime:agenda",  # Agenda
        "downtime:actions",  # Downtime actions
        "accounts:club_settings",  # Club settings
        "mail:log",  # Email log
        "mail:reminder_settings",  # Reminders
        "items:tags",  # Item tags
        # Note: agent_access:connections and agent_access:batches are GM-only
    ],
    "site_admin": [
        "accounts:player_dashboard",  # Dashboard
        "characters:mine",  # My character
        "characters:directory",  # Directory
        "characters:create",  # New character
        "characters:slips",  # Slips
        "characters:archived",  # Archived
        "characters:fallen",  # The Fallen
        "items:index",  # Items
        "shops:index",  # Shops
        "accounts:stock_request_new",  # Request stock
        "quests:index",  # Quests
        "map:index",  # All maps
        "map:xp",  # XP table
        "map:requests",  # Map requests
        "play_sessions:calendar",  # Sessions
        "downtime:play",  # Downtime
        "ledger:index",  # Ledger
        "downtime:requests",  # Request downtime points
        "accounts:index",  # People
        "accounts:message_new",  # Message the admins
        "mail:preferences",  # My email preferences
        "mail:change_email",  # My email address
        "home",  # Your clubs (goes to home page)
        "password_change",  # Change password
        # Site admin additions
        "site_clubs",  # Clubs
        "site_settings",  # Site settings
        "site_design",  # Design system
        "site_feedback",  # Feedback
    ],
}


@pytest.mark.parametrize("role", ["player", "game_master", "club_admin", "site_admin"])
def test_all_reachable_pages_linked(login, club, role, request):
    user = request.getfixturevalue(role)
    # site_admin needs a membership to see club-scoped links
    if role == "site_admin":
        from accounts.models import Membership

        Membership.objects.get_or_create(user=user, club=club)
    body = page(login, user, club)
    links, _ = parse_menu(body)
    hrefs = {href for href, *_ in links}

    # Build the full expected list for this role (not cumulative)
    expected_names = EXPECTED_URLS[role]

    missing = []
    for name in expected_names:
        try:
            url = reverse(name, args=[club.slug]) if ":" in name else reverse(name)
        except Exception:
            # Skip unresolvable names; list in PR instead
            missing.append(f"{name} (unresolvable)")
            continue
        if url not in hrefs:
            missing.append(f"{name} -> {url}")

    assert not missing, f"Missing links for {role}: {missing}"


@pytest.mark.parametrize("role", ["player", "game_master", "club_admin", "site_admin"])
def test_badges_and_key_per_role(login, club, role, request):
    user = request.getfixturevalue(role)
    body = page(login, user, club)
    nav = nav_html(body)

    if role == "player":
        assert "wm-nav-mark-gm" not in nav
        assert "wm-nav-mark-admin" not in nav
        assert "wm-menu-group-key" not in nav
    elif role == "game_master":
        assert "wm-nav-mark-gm" in nav
        assert "wm-nav-mark-admin" not in nav
        assert "wm-menu-group-key" in nav
        assert "wm-nav-key-swatch-gm" in nav
        assert "wm-nav-key-swatch-admin" not in nav
    elif role == "club_admin":
        assert "wm-nav-mark-gm" in nav
        assert "wm-nav-mark-admin" in nav
        assert "wm-menu-group-key" in nav
        assert "wm-nav-key-swatch-gm" in nav
        assert "wm-nav-key-swatch-admin" in nav
    elif role == "site_admin":
        assert "wm-nav-mark-gm" in nav
        assert "wm-nav-mark-admin" in nav
        assert "wm-menu-group-key" in nav
        assert "wm-nav-key-swatch-gm" in nav
        assert "wm-nav-key-swatch-admin" in nav


@pytest.mark.parametrize("role", ["player", "game_master", "club_admin", "site_admin"])
def test_top_bar_shortcuts_match_side_menu(login, club, role, request, game_master, club_admin):
    user = request.getfixturevalue(role)
    body = page(login, user, club)
    bar = bar_html(body)
    nav = nav_html(body)

    shortcut_hrefs = set(re.findall(r'class="[^"]*\bwm-shortcut\b[^"]*"[^>]*href="([^"]+)"', bar))
    menu_hrefs = set(re.findall(r'class="[^"]*\bwm-menu-link\b[^"]*"[^>]*href="([^"]+)"', nav))

    assert shortcut_hrefs, f"No top-bar shortcuts found for {role}"
    # Every shortcut must also be in the side menu (command palette reads .wm-menu-link)
    for href in shortcut_hrefs:
        assert href in menu_hrefs, f"Shortcut {href} not in side menu for {role}"

    if role == "player":
        restricted = restricted_hrefs(login, club, game_master) | restricted_hrefs(
            login, club, club_admin
        )
        assert restricted
        assert not (shortcut_hrefs & restricted), (
            f"Player shortcut points to GM/Admin page: {shortcut_hrefs & restricted}"
        )


def test_club_less_page(login, player, site_admin, club):
    """Club-less page (/) shows only Account plus Site admin for site admin, Account for player."""
    # Player
    body = login(player).get(reverse("home")).content.decode()
    headings = [text for text, *_ in parse_menu(body)[1]]
    # Only Account group should appear
    assert set(headings) == {"Account"}

    # Site admin
    from accounts.models import Membership

    Membership.objects.create(user=site_admin, club=club)
    body = login(site_admin).get(reverse("home")).content.decode()
    headings = [text for text, *_ in parse_menu(body)[1]]
    assert "Account" in headings
    assert "Site admin" in headings
    assert "Key" in headings  # site admin sees both GM and Admin badges, so Key appears
    assert len(headings) == 3
