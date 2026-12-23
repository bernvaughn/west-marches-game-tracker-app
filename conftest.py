import json
import re
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from django.test import Client
from django.test.testcases import LiveServerThread, ThreadedWSGIServer

from accounts.models import Club, Membership, User
from agent_access.tokens import create_token
from character_options.models import Background, CharacterClass, Species
from items.models import Item
from items.tests.factories import make_container as _make_container
from items.tests.factories import make_diplomats_pack
from play_sessions.core import club_zone, to_club_local
from player_characters.models import Character

# Configure shared browser environment for all browser tests
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import use_shared_browser  # noqa: E402

use_shared_browser()


class _OneRequestAtATimeServer(ThreadedWSGIServer):
    """Run one request at a time when the threads share an in-memory SQLite connection.

    The live server hands every thread the same connection. Two requests at once read
    each other's rows. The lock wraps each request, not each socket: the browser keeps
    sockets open.
    """

    def set_app(self, application):
        if not self.connections_override:
            return super().set_app(application)
        lock = threading.Lock()

        def app(environ, start_response):
            with lock:
                return application(environ, start_response)

        return super().set_app(app)


LiveServerThread.server_class = _OneRequestAtATimeServer


_SHEET_PATH = re.compile(r"^/c/[^/]+/characters/\d+/$")
_SHEET_PLACEHOLDER = re.compile(r'<div role="tabpanel"[^>]*data-wm-lazy-panel[^>]*></div>')
_SHEET_PANEL_URL = re.compile(r'hx-get="([^"]+)"')


@pytest.fixture(autouse=True)
def _sheet_loads_every_tab(request, monkeypatch):
    """Fill the lazy tab panels of a bare sheet GET, as the page does once every tab is shown.

    The sheet sends only the open tab and loads the others on tap. Most tests read the
    whole sheet, so a plain GET of the sheet here also fetches each placeholder's panel.
    A test that checks the lazy page itself passes `tab` or uses `@pytest.mark.sheet_lazy`.
    The query budget test measures the real page, so it is left alone.
    """
    if request.node.get_closest_marker("sheet_lazy") or request.node.path.name in (
        "test_query_budgets.py",
    ):
        return
    original = Client.get

    def get(self, path, data=None, *args, **extra):
        response = original(self, path, data, *args, **extra)
        if (
            response.status_code != 200
            or not _SHEET_PATH.match(path.split("?")[0])
            or (data and ("tab" in data or "panel" in data))
            or "tab=" in path
            or "text/html" not in response.get("Content-Type", "")
        ):
            return response
        html = response.content.decode()

        def fill(match):
            url = _SHEET_PANEL_URL.search(match.group(0)).group(1).replace("&amp;", "&")
            return original(self, url).content.decode()

        response.content = _SHEET_PLACEHOLDER.sub(fill, html).encode()
        return response

    monkeypatch.setattr(Client, "get", get)


@pytest.fixture(autouse=True)
def _fast_password_hasher(settings):
    """Hash passwords with MD5 in tests.

    Django's default PBKDF2 hasher is deliberately slow, and every user-creating
    fixture pays that cost. Tests only need passwords to round-trip, not to be secure.
    """
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def club(db):
    return Club.objects.create(name="Club A", slug="club-a")


@pytest.fixture
def other_club(db):
    return Club.objects.create(name="Club B", slug="club-b")


def _user(email, name, **extra):
    return User.objects.create_user(email, password="pw", display_name=name, **extra)


@pytest.fixture
def site_admin(db):
    return User.objects.create_superuser("site@example.com", password="pw", display_name="Site")


def _member(club, email, name, **flags):
    user = _user(email, name)
    Membership.objects.create(user=user, club=club, **flags)
    return user


@pytest.fixture
def club_admin(club):
    return _member(club, "admin@example.com", "Admin", is_club_admin=True)


@pytest.fixture
def game_master(club):
    return _member(club, "gm@example.com", "GM", is_game_master=True)


@pytest.fixture
def player(club):
    return _member(club, "player@example.com", "Player")


@pytest.fixture
def other_player(club):
    return _member(club, "other@example.com", "Other")


@pytest.fixture
def character(club, player):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(club=club, owner=owner, name="Aria")


@pytest.fixture
def item(club):
    return Item.objects.create(club=club, name="Rope", value_cp=100)


@pytest.fixture
def login():
    def _login(user):
        client = Client()
        client.force_login(user)
        return client

    return _login


@pytest.fixture
def club_admin_client(club_admin, login):
    """Club admin client. Not pytest-django's superuser ``admin_client``."""
    return login(club_admin)


@pytest.fixture
def make_container(db):
    """Create a container item in a club; delegates to the shared factory."""

    def _make(club, name="Mystery Box", **kw):
        return _make_container(club, name=name, **kw)

    return _make


@pytest.fixture
def diplomats_pack(db, club):
    """Diplomat's Pack fixture: fixed, ranged, 50%, weighted and unknown slots."""

    return make_diplomats_pack(club)


@pytest.fixture
def species(club):
    return Species.objects.create(club=club, name="Elf")


@pytest.fixture
def char_class(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.fixture
def background(club):
    return Background.objects.create(club=club, name="Soldier")


@pytest.fixture
def make_pure_item():
    """Factory for pure ``SimpleNamespace`` items used by property tests."""

    def _make(value_cp, value_units, name="Thing", unit_name="unit", stacked=True):
        return SimpleNamespace(
            name=name,
            unit_name=unit_name,
            value_cp=value_cp,
            value_units=value_units,
            is_stacked=stacked,
        )

    return _make


@pytest.fixture
def make_db_item(club):
    """Factory for DB-backed stacked items used by property tests."""

    def _make(value_cp, value_units, name="Thing", unit_name="unit"):
        return Item.objects.create(
            club=club,
            name=name,
            is_stacked=True,
            unit_name=unit_name,
            value_cp=value_cp,
            value_units=value_units,
        )

    return _make


@pytest.fixture
def club_features_off(db):
    """Return a callable to disable features for a club.

    Usage:
        club_features_off(club, "shops", "quests")
    """
    from accounts.features import set_feature

    def _off(club, *keys):
        for key in keys:
            set_feature(club, key, False)
        # Reload the club to pick up the change
        club.refresh_from_db()
        return club

    return _off


# --- Test helpers for date formatting ----------------------------------------


@pytest.fixture
def club_local_date(club):
    """Return a function that converts an aware UTC datetime to the club's local date string.

    Uses the project's DATE_FORMAT ("j M Y") so it matches template output like
    ``{{ value|date }}``.
    """
    from django.utils import dateformat

    def _format(dt):
        return dateformat.format(to_club_local(club, dt), "j M Y")

    return _format


@pytest.fixture
def club_local_date_only(club):
    """Return a function that converts a date (already club-local) to the formatted string.

    Uses the project's DATE_FORMAT ("j M Y").
    """
    from django.utils import dateformat

    def _format(d):
        return dateformat.format(d, "j M Y")

    return _format


@pytest.fixture
def club_timezone(club):
    """Return the club's ZoneInfo timezone."""
    return club_zone(club)


MCP_HEADERS = {
    "HTTP_ACCEPT": "application/json, text/event-stream",
    "HTTP_MCP_PROTOCOL_VERSION": "2025-11-25",
}


@pytest.fixture
def gm_connection(game_master, club):
    return create_token(game_master, club, "Test agent")


@pytest.fixture
def mcp_raw():
    def call(secret, body, headers=None):
        extra = dict(MCP_HEADERS)
        if secret is not None:
            extra["HTTP_AUTHORIZATION"] = f"Bearer {secret}"
        extra.update(headers or {})
        return Client().post(
            "/mcp", data=json.dumps(body), content_type="application/json", **extra
        )

    return call


@pytest.fixture
def mcp(mcp_raw):
    def call(secret, tool, **arguments):
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        }
        response = mcp_raw(secret, body)
        data = response.json()
        return response.status_code, data.get("result", data)

    return call


def csp_violations(texts):
    """Return texts that look like CSP violations.

    Matches "Content Security Policy" (inline script/style violations) and
    "Refused to" (blocked loads, form-action, etc.), case-sensitive.
    """
    return [t for t in texts if "Content Security Policy" in t or "Refused to" in t]


@pytest.fixture(autouse=True)
def _csp_guard(request, monkeypatch):
    """Fail browser tests on any CSP violation in console messages or page errors.

    Only active for tests marked ``@pytest.mark.browser``. Patches
    ``Browser.new_context`` and ``Browser.new_page`` to attach console and
    pageerror listeners that record every message. On teardown, fails the test
    if any recorded text contains "Content Security Policy" or "Refused to".

    Yields the list of recorded texts so a self-test can read and clear it.
    """
    if request.node.get_closest_marker("browser") is None:
        yield []
        return

    from playwright.sync_api import Browser, BrowserContext

    violations = []

    def _console_handler(msg):
        violations.append(msg.text)

    def _pageerror_handler(err):
        violations.append(str(err))

    # Patch Browser.new_context: attach console listener at context level
    # (catches console from all pages in the context) and track new pages
    # for pageerror.
    orig_new_context = Browser.new_context

    def _patched_new_context(self, *args, **kwargs):
        context = orig_new_context(self, *args, **kwargs)
        context.on("console", _console_handler)

        def _on_page(page):
            page.on("pageerror", _pageerror_handler)

        context.on("page", _on_page)
        return context

    monkeypatch.setattr(Browser, "new_context", _patched_new_context)

    # Patch Browser.new_page: attach console and pageerror listeners.
    orig_new_page = Browser.new_page

    def _patched_new_page(self, *args, **kwargs):
        page = orig_new_page(self, *args, **kwargs)
        page.on("console", _console_handler)
        page.on("pageerror", _pageerror_handler)
        return page

    monkeypatch.setattr(Browser, "new_page", _patched_new_page)

    # Patch BrowserContext.new_page: attach console and pageerror listeners.
    orig_context_new_page = BrowserContext.new_page

    def _patched_context_new_page(self, *args, **kwargs):
        page = orig_context_new_page(self, *args, **kwargs)
        page.on("console", _console_handler)
        page.on("pageerror", _pageerror_handler)
        return page

    monkeypatch.setattr(BrowserContext, "new_page", _patched_context_new_page)

    yield violations

    bad = csp_violations(violations)
    if bad:
        joined = "\n  ".join(bad)
        pytest.fail(f"CSP violation detected:\n  {joined}")


@pytest.fixture
def locked_character(club, player):
    """A locked character: regular starting equipment step is open.

    Builds a club with an active template, a Fighter class entry (levels 1-20,
    100 cp), and a level-1 character with that class option and starting
    equipment not yet claimed. `would_grant` is true and no magic entitlement
    exists at level 1, so the regular step is open and the character is locked.
    """
    from character_options.models import CharacterClass
    from starting_equipment.models import (
        StartingEquipmentClassEntry,
        StartingEquipmentTemplate,
    )

    owner = Membership.objects.get(user=player, club=club)

    template = StartingEquipmentTemplate.objects.create(club=club, name="Default", is_active=True)

    fighter, _ = CharacterClass.objects.get_or_create(club=club, name="Fighter")

    StartingEquipmentClassEntry.objects.create(
        template=template,
        class_option=fighter,
        min_level=1,
        max_level=20,
        coins_cp=100,
    )

    return Character.objects.create(
        club=club,
        owner=owner,
        name="Locked",
        level=1,
        class_option=fighter,
        starting_equipment_claimed=False,
    )


@pytest.fixture(autouse=True)
def _no_demo_room_network(monkeypatch):
    """Tests never reach the demo site. sandbox/tests/test_room.py patches httpx.get itself."""

    def refuse(*args, **kwargs):
        raise httpx.ConnectError("Tests do not reach the network.")

    monkeypatch.setattr("sandbox.room.httpx.get", refuse)
