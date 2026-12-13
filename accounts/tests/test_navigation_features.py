"""Tests for hiding off features from navigation surfaces (U228).

Covers:
- _visible_entries skips entries whose feature is off for the club.
- Top bar, side menu, club home tiles, shortcuts all read the same list.
- An emptied menu group disappears.
- No rendered link points to an off feature (template sweep).
- Registry-driven: unknown namespaces are kept, fake entries are hidden.
"""

import re
from html.parser import HTMLParser

import pytest
from django.test import RequestFactory
from django.urls import reverse

from accounts import navigation
from accounts.features import FEATURE_KEYS, TOWN_FEATURES, feature_for_url_name

pytestmark = [pytest.mark.django_db, pytest.mark.story("U228")]

# (feature key, url_name that maps to it)
FEATURE_CASES = [
    ("shops", "shops:index"),
    ("quests", "quests:index"),
    ("downtime", "downtime:play"),
    ("map", "map:index"),
    ("sessions", "play_sessions:calendar"),
    ("stats", "characters:stats"),
    ("graveyard", "characters:fallen"),
]

# Shortcut id expected for each feature (from keyboard_shortcuts.SHORTCUTS)
SHORTCUT_FOR_FEATURE = {
    "shops": "shops",
    "quests": "quests",
    "downtime": "downtime",
    "map": "map",
    "sessions": "sessions",
}

# URL prefix for each feature (derived from the namespace index reverse)
FEATURE_PREFIX = {
    "shops": "/shops/",
    "quests": "/quests/",
    "downtime": "/downtime/",
    "map": "/map/",
    "sessions": "/sessions/",
    "stats": "/characters/stats",
    "graveyard": "/characters/fallen",
}


def page(login, user, club):
    return login(user).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()


def nav_html(body):
    start = body.index('id="site-menu"')
    return body[start : body.index("wm-menu-logout", start)]


def bar_html(body):
    start = body.index('<nav class="site-header')
    return body[start : body.index("</nav>", start)]


def hrefs_in(body, needle):
    """Return True if any href in ``body`` starts with ``needle``."""
    return any(h.startswith(needle) for h in re.findall(r'href="([^"]+)"', body))


class _NavParser(HTMLParser):
    """Collect menu group keys and hrefs from the side menu HTML."""

    def __init__(self):
        super().__init__()
        self.group_keys = set()
        self.hrefs = []
        self.stack = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        for cls in classes:
            if cls.startswith("wm-menu-group-"):
                self.group_keys.add(cls.replace("wm-menu-group-", ""))
        if tag == "a":
            self.hrefs.append(a.get("href", ""))
        self.stack.append((tag, classes))

    def handle_endtag(self, tag):
        while self.stack:
            if self.stack.pop()[0] == tag:
                break


def parse_nav(body):
    parser = _NavParser()
    parser.feed(nav_html(body))
    return parser.group_keys, parser.hrefs


def _make_request(user, club, path="/c/club-a/"):
    """Build a request-like object with user, club, and membership attributes."""
    from accounts.models import Membership

    factory = RequestFactory()
    request = factory.get(path)
    request.user = user
    request.club = club
    request.membership = (
        Membership.objects.filter(user=user, club=club).first() if club is not None else None
    )
    return request


# ---------------------------------------------------------------------------
# entries_for / _visible_entries
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("feature_key,url_name", FEATURE_CASES)
def test_entries_for_hides_off_feature(
    login, club, player, club_features_off, feature_key, url_name
):
    """With a feature off, entries_for has no link whose url_name maps to it."""
    club_features_off(club, *(TOWN_FEATURES if feature_key == "shops" else (feature_key,)))
    request = _make_request(player, club)
    nav = navigation.entries_for(request)

    all_url_names = []
    for links in nav.values():
        for link in links:
            all_url_names.append(link.url_name)

    assert url_name not in all_url_names, f"{url_name} still present with {feature_key} off"


@pytest.mark.parametrize("feature_key,url_name", FEATURE_CASES)
def test_other_links_stay_when_feature_off(
    login, club, player, club_features_off, feature_key, url_name
):
    """With one feature off, the other nav links remain."""
    other = "shops" if feature_key != "shops" else "quests"
    club_features_off(club, other)
    request = _make_request(player, club)
    nav = navigation.entries_for(request)

    assert nav["primary"], f"No primary links with {other} off"


# ---------------------------------------------------------------------------
# Top bar
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "feature_key,label",
    [("shops", "Town"), ("sessions", "Sessions"), ("stats", "Stats")],
)
def test_top_bar_shortcut_gone_when_feature_off(
    login, club, player, club_features_off, feature_key, label
):
    """Top bar shortcut icon link is gone when its feature is off."""
    club_features_off(club, *(TOWN_FEATURES if feature_key == "shops" else (feature_key,)))
    body = bar_html(page(login, player, club))
    assert f'aria-label="{label}"' not in body, (
        f"{label} shortcut still present with {feature_key} off"
    )


# ---------------------------------------------------------------------------
# Side menu
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("feature_key,url_name", FEATURE_CASES)
def test_side_menu_no_href_under_off_feature(
    login, club, player, club_features_off, feature_key, url_name
):
    """Side menu HTML has no href under the off feature's URL prefix."""
    club_features_off(club, *(TOWN_FEATURES if feature_key == "shops" else (feature_key,)))
    body = page(login, player, club)
    prefix = f"/c/{club.slug}{FEATURE_PREFIX[feature_key]}"
    assert not hrefs_in(body, prefix), f"href under {prefix} still present with {feature_key} off"


# ---------------------------------------------------------------------------
# Club home tiles
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("feature_key,url_name", FEATURE_CASES)
def test_club_home_no_tile_for_off_feature(
    login, club, player, club_features_off, feature_key, url_name
):
    """Club home shows no tile whose link points to an off feature."""
    club_features_off(club, *(TOWN_FEATURES if feature_key == "shops" else (feature_key,)))
    body = page(login, player, club)
    prefix = f"/c/{club.slug}{FEATURE_PREFIX[feature_key]}"
    assert not hrefs_in(body, prefix), (
        f"club home tile links to off feature {feature_key} ({prefix})"
    )


def test_club_home_quests_heading_gone_when_quests_off(login, club, player, club_features_off):
    """The Quests heading disappears with quests off."""
    club_features_off(club, "quests")
    body = page(login, player, club)
    headings = re.findall(r"<h2[^>]*>(.*?)</h2>", body, re.S)
    headings = [re.sub(r"<[^>]+>", "", h).strip() for h in headings]
    assert "Quests" not in headings, "Quests heading still present with quests off"


def test_club_home_items_stays_with_shops_off(login, club, player, club_features_off):
    """Items and shops section remains with shops off (Items stays)."""
    club_features_off(club, "shops")
    body = page(login, player, club)
    assert "Items and shops" in body, "Items and shops section missing with shops off"


# ---------------------------------------------------------------------------
# Keyboard shortcuts
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "feature_key,shortcut_id",
    [("shops", "shops"), ("quests", "quests"), ("map", "map"), ("downtime", "downtime")],
)
def test_shortcuts_for_omits_off_feature(
    login, club, player, club_features_off, feature_key, shortcut_id
):
    """shortcuts_for omits the off feature's shortcut."""
    club_features_off(club, *(TOWN_FEATURES if feature_key == "shops" else (feature_key,)))
    request = _make_request(player, club)
    from accounts.keyboard_shortcuts import shortcuts_for

    result = shortcuts_for(request)
    by_id = {sc["id"]: sc for sc in result}
    assert shortcut_id not in by_id, f"{shortcut_id} shortcut still present with {feature_key} off"


def test_shortcuts_for_keeps_core_shortcuts(login, club, player, club_features_off):
    """shortcuts_for keeps h, i c, /, ? when nav features are off."""
    club_features_off(club, *FEATURE_KEYS)
    request = _make_request(player, club)
    from accounts.keyboard_shortcuts import shortcuts_for

    result = shortcuts_for(request)
    by_id = {sc["id"]: sc for sc in result}
    for sc_id in ("home", "character", "command_palette", "help"):
        assert sc_id in by_id, f"{sc_id} missing with all features off"


# ---------------------------------------------------------------------------
# Menu search (client-side over rendered menu DOM)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("feature_key,url_name", FEATURE_CASES)
def test_menu_search_no_off_feature_link(
    login, club, player, club_features_off, feature_key, url_name
):
    """Rendered menu contains no off-feature link (menu search reads this DOM)."""
    club_features_off(club, *(TOWN_FEATURES if feature_key == "shops" else (feature_key,)))
    body = page(login, player, club)
    prefix = f"/c/{club.slug}{FEATURE_PREFIX[feature_key]}"
    assert not hrefs_in(body, prefix), (
        f"menu renders off-feature link under {prefix} with {feature_key} off"
    )


# ---------------------------------------------------------------------------
# All nine off: core pages still load
# ---------------------------------------------------------------------------


def _page_for(url_name, user):
    """Pick a user that can reach the page."""
    if url_name in ("club_home", "characters:index"):
        return "game_master"
    return "player"


@pytest.mark.parametrize(
    "url_name",
    ["club_home", "characters:index", "items:index", "ledger:index"],
)
def test_all_nine_off_core_pages_load(
    login, club, player, game_master, club_features_off, url_name
):
    """Club home, character directory, items and ledger load with status 200 when all nine off."""
    club_features_off(club, *FEATURE_KEYS)
    user = game_master if url_name in ("club_home", "characters:index") else player
    client = login(user)
    url = reverse(url_name, args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200, f"{url_name} returned {response.status_code}"


# ---------------------------------------------------------------------------
# Registry-driven
# ---------------------------------------------------------------------------


def test_registry_driven_fake_entry_hidden_without_registration(
    registry_empty, rf, club, player, club_features_off
):
    """A fake nav entry with a shops: url name is hidden without any registration change."""
    club_features_off(club, *TOWN_FEATURES)
    navigation.register("items", "Fake Shop", "shops:index", None, 1)
    request = rf.get("/")
    request.user = player
    request.club = club
    nav = navigation.entries_for(request)
    url_names = [link.url_name for links in nav.values() for link in links]
    assert "shops:index" not in url_names


def test_registry_driven_unknown_namespace_kept(registry_empty, rf, club, player):
    """An unknown namespace is kept (no feature maps to it).

    accounts:index is a real URL whose namespace is not in any feature's
    namespaces and whose name is not in any feature's url_names.
    """
    navigation.register("account", "Odd", "accounts:index", None, 1)
    request = rf.get("/")
    request.user = player
    request.club = club
    nav = navigation.entries_for(request)
    url_names = [link.url_name for links in nav.values() for link in links]
    assert "accounts:index" in url_names


# ---------------------------------------------------------------------------
# Link sweep: no rendered link points to an off feature
# ---------------------------------------------------------------------------


def _off_prefixes(club):
    """Derive off-feature URL prefixes by reversing each namespace index.

    Uses the full reversed URL as the prefix so that always-on sibling URLs
    (e.g. /c/<slug>/characters/mine/) are not wrongly flagged.
    """
    prefixes = []
    for feature_key, url_name in FEATURE_CASES:
        try:
            url = reverse(url_name, args=[club.slug])
        except Exception:
            continue
        prefixes.append((feature_key, url))
    return prefixes


def _collect_hrefs(body):
    return set(re.findall(r'href="([^"]+)"', body))


def _sweep_user(url_name):
    """Pick a user that can reach the page."""
    if url_name == "accounts:club_settings":
        return "club_admin"
    if url_name == "club_home":
        return "game_master"
    return "player"


@pytest.mark.parametrize(
    "url_name",
    ["club_home", "ledger:index", "items:index", "accounts:club_settings", "accounts:index"],
)
def test_link_sweep_all_features_off(
    login, club, player, club_admin, game_master, club_features_off, url_name
):
    """With every feature off, no rendered href starts with an off namespace prefix."""
    club_features_off(club, *FEATURE_KEYS)
    user = _sweep_user(url_name)
    user_obj = {"club_admin": club_admin, "game_master": game_master, "player": player}[user]
    client = login(user_obj)
    url = reverse(url_name, args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200, f"{url_name} returned {response.status_code}"

    body = response.content.decode()
    hrefs = _collect_hrefs(body)
    prefixes = _off_prefixes(club)

    offending = []
    for href in hrefs:
        if href.startswith(("http:", "https:", "//")):
            continue
        for feature_key, prefix in prefixes:
            if href.startswith(prefix):
                offending.append((href, feature_key, prefix))

    assert not offending, f"Links to off features found: {offending}"


@pytest.fixture
def registry_empty(monkeypatch):
    monkeypatch.setattr(navigation, "_entries", [])


# ---------------------------------------------------------------------------
# Template sweep tests
# ---------------------------------------------------------------------------


@pytest.mark.story("U228")
def test_ledger_shop_entry_plain_text_when_shops_off(
    login, club, player, game_master, club_features_off
):
    """Ledger renders shop name as plain text (no link) when shops off."""
    from accounts.models import Membership
    from ledger.models import LedgerEntry
    from player_characters.models import Character
    from shops.models import Shop

    # Create a shop and a ledger entry referencing it
    shop = Shop.objects.create(club=club, name="Test Shop", keeper_name="Bob")
    owner = Membership.objects.get(user=game_master, club=club)
    character = Character.objects.create(club=club, owner=owner, name="Test Char")
    LedgerEntry.objects.create(
        club=club,
        character=character,
        shop=shop,
        kind=LedgerEntry.Kind.SALE,
    )

    client = login(game_master)
    # With shops off
    club_features_off(club, "shops")
    url = reverse("ledger:index", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200
    body = response.content.decode()
    # Shop name should be plain text, not a link
    assert "Test Shop" in body
    assert f"/c/{club.slug}/shops/{shop.pk}/" not in body
    assert f'href="/c/{club.slug}/shops/{shop.pk}/"' not in body

    # With shops on, it should be a link
    from accounts.features import set_feature

    set_feature(club, "shops", True)
    response = client.get(url)
    assert response.status_code == 200
    body = response.content.decode()
    assert f'href="/c/{club.slug}/shops/{shop.pk}/"' in body


@pytest.mark.story("U228")
def test_downtime_agenda_add_choices_hides_shops_quests_when_off(
    login, club, club_admin, club_features_off
):
    """Downtime agenda _add_choices fragment hides shops/quests buttons when off."""
    from accounts.features import set_feature

    client = login(club_admin)

    def get_fragment(**params):
        url = reverse("downtime:agenda_add", args=[club.slug])
        query = "&".join(f"{k}={v}" for k, v in params.items())
        if query:
            url += "?" + query
        return client.get(url, HTTP_HX_REQUEST="true")

    def reset_features():
        set_feature(club, "shops", True)
        set_feature(club, "quests", True)

    # Test with shops off
    reset_features()
    club_features_off(club, "shops")
    response = get_fragment(date="2030-03-04")
    assert response.status_code == 200
    body = response.content.decode()
    assert "Shop rotation" not in body
    assert "Quest" in body  # quests still on
    assert "Downtime action" in body

    # Test with quests off
    reset_features()
    club_features_off(club, "quests")
    response = get_fragment(date="2030-03-04")
    assert response.status_code == 200
    body = response.content.decode()
    assert "Shop rotation" in body  # shops on
    assert "Quest" not in body
    assert "Downtime action" in body

    # Test with both off
    club_features_off(club, "shops", "quests")
    response = get_fragment(date="2030-03-04")
    assert response.status_code == 200
    body = response.content.decode()
    assert "Shop rotation" not in body
    assert "Quest" not in body
    assert "Downtime action" in body

    # Test with both on (default)
    reset_features()
    response = get_fragment(date="2030-03-04")
    assert response.status_code == 200
    body = response.content.decode()
    assert "Shop rotation" in body
    assert "Quest" in body
    assert "Downtime action" in body


# ---------------------------------------------------------------------------
# Link sweep extended
# ---------------------------------------------------------------------------


def test_link_sweep_downtime_agenda_add_choices(login, club, club_admin, club_features_off):
    """Link sweep for downtime agenda add-choices fragment.

    Tests with all features off EXCEPT downtime (which must be on for the
    agenda_add view to be accessible).
    """
    # Disable all features except downtime
    off_keys = [k for k in FEATURE_KEYS if k != "downtime"]
    for key in off_keys:
        club_features_off(club, key)

    client = login(club_admin)
    url = reverse("downtime:agenda_add", args=[club.slug]) + "?date=2030-03-04"
    response = client.get(url, HTTP_HX_REQUEST="true")
    assert response.status_code == 200, f"agenda_add returned {response.status_code}"

    body = response.content.decode()
    hrefs = _collect_hrefs(body)
    # Only check prefixes for features that are actually off
    prefixes = [(fk, p) for fk, p in _off_prefixes(club) if fk in off_keys]

    offending = []
    for href in hrefs:
        if href.startswith(("http:", "https:", "//")):
            continue
        for feature_key, prefix in prefixes:
            if href.startswith(prefix):
                offending.append((href, feature_key, prefix))

    assert not offending, f"Links to off features in add-choices: {offending}"


# ---------------------------------------------------------------------------
# feature_for_url_name unit tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url_name,expected",
    [
        ("shops:index", "shops"),
        ("quests:index", "quests"),
        ("downtime:play", "downtime"),
        ("map:index", "map"),
        ("play_sessions:calendar", "sessions"),
        ("accounts:stock_request_new", "shops"),
        ("characters:stats", "stats"),
        ("characters:fallen", "graveyard"),
        ("mail:reminder_settings", "sessions"),
        ("club_home", None),
        ("home", None),
        ("unknown:page", None),
        ("characters:mine", None),
    ],
)
def test_feature_for_url_name(url_name, expected):
    """feature_for_url_name maps URL names to feature keys."""
    assert feature_for_url_name(url_name) == expected
