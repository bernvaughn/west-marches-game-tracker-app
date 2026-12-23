"""A guest GM gets a refusal on every GM or admin page, and on every other table's pages."""

import re
import types
import uuid
from datetime import timedelta

import pytest
from django.urls import URLPattern, URLResolver, get_resolver, reverse
from django.utils import timezone

from accounts.permissions import admin_or_gm_required, club_admin_required, game_master_required
from play_sessions.models import PlaySession, SessionTable, TableUpdate

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1003")]

# Patterns whose arguments the sweep cannot build. Each needs a reason.
SKIPPED: dict[str, str] = {}

GUARDS = [
    d.__closure__[0].cell_contents
    for d in (admin_or_gm_required, club_admin_required, game_master_required)
]
MIN_GUARDED = 100
_PARAM = re.compile(r"<(?:(?P<conv>\w+):)?(?P<name>\w+)>")


def _walk(resolver, prefix="", namespaces=()):
    for entry in resolver.url_patterns:
        route = prefix + str(entry.pattern)
        if isinstance(entry, URLResolver):
            ns = namespaces + ((entry.namespace,) if entry.namespace else ())
            yield from _walk(entry, route, ns)
        elif isinstance(entry, URLPattern):
            name = entry.name or entry.lookup_str
            yield ":".join([*namespaces, name]), route, entry.callback


def _is_guarded(view):
    """True when a guard predicate sits in the closure tree of the view's decorators."""
    seen, stack = set(), [(view, 0)]
    while stack:
        fn, depth = stack.pop()
        if id(fn) in seen or depth > 8:
            continue
        seen.add(id(fn))
        for cell in getattr(fn, "__closure__", None) or ():
            try:
                content = cell.cell_contents
            except ValueError:
                continue
            if content in GUARDS:
                return True
            if isinstance(content, types.FunctionType):
                stack.append((content, depth + 1))
        wrapped = getattr(fn, "__wrapped__", None)
        if wrapped is not None:
            stack.append((wrapped, depth + 1))
    return False


def _guarded_patterns():
    found = {}
    for name, route, callback in _walk(get_resolver()):
        if _is_guarded(callback):
            found.setdefault((name, route), callback)
    return sorted(found)


GUARDED = _guarded_patterns()


def _build(route, club, session):
    """Fill a route's converters. Return the path, or None when it cannot be built."""
    if "(" in route or "?" in route:
        return None

    def fill(match):
        conv, name = match.group("conv") or "str", match.group("name")
        if name == "club_slug":
            return club.slug
        if name == "pk" and conv == "int":
            return str(session.pk)
        if conv == "int":
            return "1"
        if conv == "uuid":
            return str(uuid.UUID(int=1))
        if conv in {"str", "slug"}:
            return "x"
        if conv == "signed":
            return "1"
        raise KeyError(conv)

    try:
        return "/" + _PARAM.sub(fill, route).lstrip("^").rstrip("$").lstrip("/")
    except KeyError:
        return None


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() - timedelta(hours=3)
    )


@pytest.fixture
def guest_table(session, player):
    return SessionTable.objects.create(session=session, gm=player, gm_is_guest=True, name="Mine")


def _refused(response, path):
    if response.status_code == 403:
        return True
    return response.status_code == 302 and response["Location"].split("?")[0] != path


def test_detection_finds_the_guarded_views():
    assert len(GUARDED) >= MIN_GUARDED
    names = {name for name, _ in GUARDED}
    assert "play_sessions:session_edit" in names or any(
        n.startswith("play_sessions:") for n in names
    )


def test_skipped_names_exist():
    names = {name for name, _ in GUARDED}
    assert set(SKIPPED) <= names


def test_guest_is_refused_on_every_gm_page(club, session, guest_table, player, login):
    client = login(player)
    built, failures = 0, []
    for name, route in GUARDED:
        if name in SKIPPED:
            continue
        path = _build(route, club, session)
        assert path is not None, f"Cannot build {name} ({route}). Add it to SKIPPED with a reason."
        built += 1
        response = client.get(path)
        if response.status_code == 405:
            response = client.post(path)
        if not _refused(response, path):
            failures.append(f"{name} {path} -> {response.status_code}")
    assert built >= MIN_GUARDED
    assert not failures, failures


@pytest.fixture
def other_table(session, game_master):
    return SessionTable.objects.create(session=session, gm=game_master, name="Other")


@pytest.mark.parametrize("name", ["attendance", "wrapup", "recap_edit"])
def test_guest_is_refused_on_another_tables_pages(
    name, club, session, guest_table, other_table, player, login
):
    url = reverse(f"play_sessions:{name}", args=[club.slug, session.pk])
    assert login(player).get(f"{url}?table={other_table.pk}").status_code == 403


def test_guest_is_refused_on_the_table_update_page(
    club, session, guest_table, player, game_master, login
):
    update = TableUpdate.objects.create(table=guest_table, proposed_by=player, payload={})
    url = reverse("play_sessions:table_update", args=[club.slug, session.pk, update.pk])
    assert login(player).get(url).status_code == 403
    assert login(player).post(url).status_code == 403
