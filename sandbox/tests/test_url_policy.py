import types

import pytest
from django.urls import URLPattern, URLResolver, get_resolver

from sandbox import policy

DEMO_PAGES = [
    "club_home",
    "accounts:player_dashboard",
    "characters:create",
    "characters:detail",
    "shops:index",
    "shops:buy",
    "ledger:index",
    "quests:index",
    "downtime:play",
    "wishlist:toggle",
    "starting_equipment:choices",
    "pets:corral",
    "items:index",
    "logout",
    "about",
    "changelog",
    "sandbox:end",
]


def _walk(resolver, prefix="", namespaces=()):
    for entry in resolver.url_patterns:
        route = prefix + str(entry.pattern)
        if isinstance(entry, URLResolver):
            ns = namespaces + ((entry.namespace,) if entry.namespace else ())
            yield from _walk(entry, route, ns)
        elif isinstance(entry, URLPattern):
            name = entry.name or entry.lookup_str
            view_name = ":".join(list(namespaces) + [name])
            yield view_name, route, list(namespaces)


PATTERNS = list(_walk(get_resolver()))


def _match(view_name, namespaces):
    return types.SimpleNamespace(view_name=view_name, namespaces=namespaces, kwargs={})


def _words(*words):
    return lambda name, route: any(w in name or w in route for w in words)


BLOCKED_CATEGORIES = [
    (
        "agent",
        lambda n, r: n.startswith("agent_access:") or "agent/" in r,
    ),
    ("mcp", lambda n, r: n == "mcp" or r.startswith("mcp")),
    (
        "oauth",
        lambda n, r: (
            n.startswith("oauth2_provider:") or r.startswith("oauth/") or ".well-known" in r
        ),
    ),
    ("calendar feed", lambda n, r: ".ics" in r or "feed" in n),
    ("print and export", _words("print", "export", "csv")),
    ("site feedback", lambda n, r: n.startswith("feedback")),
    (
        "messages and stock requests",
        lambda n, r: n.startswith("accounts:message") or n == "accounts:stock_request_new",
    ),
    ("newsletter", lambda n, r: n.startswith("newsletter:")),
    ("login", lambda n, r: n == "login" or n.endswith(":login")),
    (
        "password",
        lambda n, r: "password" in n or n.endswith(("forgot_password", "reset_password")),
    ),
    ("email change", lambda n, r: n in {"mail:change_email", "mail_public:confirm_email"}),
    ("preferences", lambda n, r: n == "mail:preferences"),
    (
        "profile and account",
        lambda n, r: (
            n
            in {
                "accounts:index",
                "accounts:member_roles",
                "accounts:whitelist",
                "accounts:club_settings",
            }
            or n.startswith("mail:")
        ),
    ),
    ("club admin and site", lambda n, r: r.startswith("site/") or n.startswith("site_")),
    ("django admin", lambda n, r: r.startswith("admin/") or n.startswith("admin:")),
]


@pytest.mark.story("U344")
def test_no_blocked_category_is_allowed():
    offenders = []
    for view_name, route, namespaces in PATTERNS:
        match = _match(view_name, namespaces)
        for label, predicate in BLOCKED_CATEGORIES:
            if predicate(view_name, route) and policy.is_allowed(match, True):
                offenders.append(f"{label}: {view_name} ({route})")
    assert not offenders, "\n".join(offenders)


@pytest.mark.story("U344")
def test_categories_match_something():
    for label, predicate in BLOCKED_CATEGORIES:
        assert any(predicate(n, r) for n, r, _ in PATTERNS), label


@pytest.mark.story("U344")
def test_policy_names_exist():
    names = {n for n, _, _ in PATTERNS}
    namespaces = {ns for _, _, nss in PATTERNS for ns in nss}
    assert policy.ANONYMOUS_NAMES <= names
    assert policy.VISITOR_NAMES <= names
    assert policy.VISITOR_NAMESPACES <= namespaces


@pytest.mark.story("U344")
@pytest.mark.parametrize("name", DEMO_PAGES)
def test_demo_pages_allowed(name):
    by_name = {n: ns for n, _, ns in PATTERNS}
    assert name in by_name
    assert policy.is_allowed(_match(name, by_name[name]), True)


@pytest.mark.story("U344")
def test_without_sandbox_only_anonymous_names():
    allowed = {n for n, _, ns in PATTERNS if policy.is_allowed(_match(n, ns), False)}
    assert allowed == set(policy.ANONYMOUS_NAMES)


@pytest.mark.story("U344")
def test_unresolved_url_refused():
    assert policy.is_allowed(None, True) is False


@pytest.mark.story("U344")
def test_club_matches():
    sandbox = types.SimpleNamespace(club=types.SimpleNamespace(slug="mine"))
    same = types.SimpleNamespace(kwargs={"club_slug": "mine"})
    other = types.SimpleNamespace(kwargs={"club_slug": "theirs"})
    none = types.SimpleNamespace(kwargs={})
    assert policy.club_matches(same, sandbox)
    assert not policy.club_matches(other, sandbox)
    assert not policy.club_matches(same, None)
    assert policy.club_matches(none, sandbox)
    assert policy.club_matches(none, None)
