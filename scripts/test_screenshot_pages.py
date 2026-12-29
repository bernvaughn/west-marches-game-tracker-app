"""Smoke test: every page in the screenshot page list reaches its target. No browser.
Browser tests: no FAIL line, no OVERFLOW at 390px, no CLIPPED input.form-control at 390px.
"""

import functools
import os
import re
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from django.core.management import call_command
from django.urls import get_resolver, resolve, reverse

from accounts.models import Membership, User
from scripts.screenshot_pages import (
    EXCLUDED,
    MODAL_ACTIONS,
    MODAL_OPENERS,
    MODAL_SELECTORS,
    PAGE_ACTIONS,
    PAGES,
    ROLES,
    demo_objects,
    extra_fixtures,
)


@pytest.fixture
def demo(db):
    call_command("seed_demo", verbosity=0)
    extra_fixtures()
    return demo_objects()


def test_names_are_unique():
    names = [p.name for p in PAGES]
    assert len(names) == len(set(names))


def test_has_required_pages():
    names = {p.name for p in PAGES}
    assert {
        "shops-buy-modal",
        "map-tile-modal",
        "inbox-grant-modal",
        "topbar-menu-open",
        "shops-sell-junk-modal",
        "shops-sell-modal",
        "characters-junk-modal",
        "inbox-give-items-modal",
    } <= names


def _url_names(resolver=None, ns=""):
    """Every named non-admin URL pattern, as `namespace:name`."""
    resolver = resolver or get_resolver()
    out = set()
    for p in resolver.url_patterns:
        if hasattr(p, "url_patterns"):
            if p.namespace == "admin":
                continue
            out |= _url_names(p, f"{ns}{p.namespace}:" if p.namespace else ns)
        elif p.name:
            out.add(f"{ns}{p.name}")
    return out


def _covered(demo):
    names = set()
    for p in PAGES:
        for url in (p.url, p.modal_url):
            if url:
                names.add(resolve(urlsplit(url(demo)).path).view_name)
    return names


def test_every_get_url_is_covered_or_excluded(demo):
    missing = _url_names() - _covered(demo) - EXCLUDED.keys()
    assert not missing, f"Add to PAGES, or to EXCLUDED with a reason: {sorted(missing)}"


# Pages added for the screenshot coverage story. Dropping one must fail the guard.
NEW_PAGES = {
    "home-anon", "join", "join-new-account", "join-waiting", "join-check-email",
    "characters-guided", "characters-guided-details", "goals-index", "goals-detail",
    "goals-create", "goals-edit", "goals-close", "starting-equipment-choices",
    "characters-starting-reveal", "play-sessions-detail-haul",
    "play-sessions-detail-haul-player", "invites-links", "invites-link-poster",
    "invites-requests", "review-inbox", "play-sessions-wrapup", "ledger-parcels",
    "ledger-parcel-create", "ledger-parcel-edit", "items-sheet-grid", "items-sheet-import",
    "command-palette-search",
}  # fmt: skip


# Pages added by the second coverage story.
NEW_PAGES_2 = {
    "achievements-give",
    "characters-bulk-award",
    "downtime-adventure-start",
    "forgot-password",
    "items-convert",
    "items-enchantment-delete",
    "items-tag-create",
    "items-tag-delete",
    "items-tag-rename",
    "messages-detail",
    "newsletter-correct",
    "options-class-create",
    "options-class-delete",
    "options-class-edit",
    "options-classes",
    "options-custom-values",
    "options-feat-create",
    "options-subclass-create",
    "pets-copy",
    "pets-create",
    "pets-detail",
    "pets-edit",
    "pets-manage",
    "pets-reassign",
    "pets-remove",
    "pets-sell",
    "pets-shared",
    "play-sessions-attendance",
    "play-sessions-calendar",
    "play-sessions-calendar-player",
    "play-sessions-create",
    "play-sessions-edit",
    "play-sessions-feed-reset-confirm",
    "play-sessions-recap-edit",
    "rumour-create",
    "starting-equipment-background-entries",
    "starting-equipment-background-entry-create",
    "starting-equipment-background-entry-edit",
    "starting-equipment-class-entries",
    "starting-equipment-class-entry-create",
    "starting-equipment-class-entry-edit",
    "starting-equipment-level-coins",
    "starting-equipment-level-coins-create",
    "starting-equipment-level-coins-edit",
    "starting-equipment-magic-entitlement-create",
    "starting-equipment-magic-entitlement-edit",
    "starting-equipment-magic-entitlements",
    "starting-equipment-template-create",
    "starting-equipment-template-detail",
    "starting-equipment-template-edit",
    "starting-equipment-templates",
}  # fmt: skip


# Pages added for the rewards demo.
NEW_PAGES_3 = {
    "rewards-request-new",
    "rewards-character",
    "rewards-grant",
    "rewards-decline-modal",
    "play-sessions-wrapup-rewards",
    "play-sessions-detail-rewards",
}

# Pages added for the third screenshot coverage story.
NEW_PAGES_4 = {
    "agent-bundle-detail",
    "options-feature-create",
    "options-feature-delete",
    "options-feat-delete",
    "options-feat-edit",
    "options-spell-delete",
    "options-spell-detail",
    "options-spell-edit",
    "options-subclass-delete",
    "options-subclass-edit",
    "rumour-edit",
    "shops-buy-entry-edit",
    "shops-enchantment-line-edit",
}  # fmt: skip


NEW_PAGES_5 = {
    "play-sessions-table-update": "gm",
    "play-sessions-table-update-club-admin": "club_admin",
}


@pytest.mark.story("U2373")
def test_table_update_pages_are_in_the_list(demo):
    pages = {page.name: page for page in PAGES}
    for name, role in NEW_PAGES_5.items():
        page = pages[name]
        assert page.role == role
        assert resolve(page.url(demo)).view_name == "play_sessions:table_update"


@pytest.mark.story("U701")
@pytest.mark.story("U702")
@pytest.mark.story("U704")
@pytest.mark.story("U705")
@pytest.mark.story("U706")
@pytest.mark.story("U707")
def test_reward_pages_are_in_the_list():
    assert NEW_PAGES_3 <= {p.name for p in PAGES}


@pytest.mark.story("U666")
@pytest.mark.story("U698")
def test_new_pages_are_in_the_list():
    assert NEW_PAGES | NEW_PAGES_2 | NEW_PAGES_3 <= {p.name for p in PAGES}


@pytest.mark.story("U872")
def test_coverage_3_pages_are_in_the_list():
    assert NEW_PAGES_4 <= {p.name for p in PAGES}


@pytest.mark.story("U666")
@pytest.mark.story("U698")
def test_removing_a_page_is_caught(demo):
    """Without a new page, its view is in neither list, unless another page covers it."""
    all_views = _url_names()

    def views(page):
        return {resolve(urlsplit(u(demo)).path).view_name for u in (page.url, page.modal_url) if u}

    for name in NEW_PAGES | NEW_PAGES_2 | NEW_PAGES_3 | NEW_PAGES_4 | NEW_PAGES_5.keys():
        page = next(p for p in PAGES if p.name == name)
        others = set().union(*(views(p) for p in PAGES if p.name != name))
        lost = views(page) - others
        missing = all_views - others - EXCLUDED.keys()
        assert lost <= missing, name


def test_excluded_is_clean(demo):
    names = _url_names()
    for name, reason in EXCLUDED.items():
        assert reason.strip() and "\n" not in reason, name
        assert name in names, f"stale EXCLUDED entry {name}"
    assert not EXCLUDED.keys() & _covered(demo)


# Each EXCLUDED reason that says "404" or "Stub" needs a URL here, so a stale reason fails.
SANDBOX_404 = {
    "sandbox:landing": lambda d: reverse("sandbox:landing"),
    "sandbox:start": lambda d: reverse("sandbox:start"),
    "sandbox:end": lambda d: reverse("sandbox:end"),
    "sandbox:room": lambda d: reverse("sandbox:room"),
}


def _stale_404_reasons(client, demo, excluded, urls):
    """Name each EXCLUDED entry whose reason claims a 404 that a GET does not give."""
    client.force_login(User.objects.get(email=ROLES["alice"]))
    out = []
    for name, reason in excluded.items():
        if "404" not in reason and "stub" not in reason.lower():
            continue
        if name not in urls:
            out.append(f"{name}: reason says 404 or stub but the guard has no URL for it")
            continue
        status = client.get(urls[name](demo)).status_code
        if status != 404:
            out.append(f"{name}: reason says 404 but GET gave {status}")
    return out


@pytest.mark.story("U839")
def test_excluded_404_reasons_are_true(client, demo):
    assert _stale_404_reasons(client, demo, EXCLUDED, SANDBOX_404) == []


@pytest.mark.story("U839")
def test_a_stale_404_reason_is_caught(client, demo):
    fake = {
        "spells:choose": "Stub that answers 404 until the pick pages land.",
        "unknown:page": "Answers 404.",
    }
    urls = {"spells:choose": lambda d: reverse("spells:choose", args=[d.slug, d.aria.pk])}
    problems = _stale_404_reasons(client, demo, fake, urls)
    assert len(problems) == 2
    assert "GET gave 200" in problems[0]
    assert "no URL" in problems[1]


@pytest.mark.story("U839")
def test_new_live_pages_are_in_the_list():
    assert {
        "spells-choose", "spells-history", "play-tracker-list", "play-tracker-play-copy",
        "play-tracker-delete", "play-tracker-table-sheets", "play-tracker-table-sheets-print",
        "character-hit-points", "character-hit-points-history", "shops-enchant",
        "character-ac-method", "character-ac-worn",
    } <= {p.name for p in PAGES}  # fmt: skip


@pytest.mark.story("U503")
def test_modal_actions_have_selectors():
    actions = {p.action for p in PAGES} - {None} - PAGE_ACTIONS
    assert actions <= set(MODAL_SELECTORS)
    assert actions <= MODAL_ACTIONS
    assert set(MODAL_SELECTORS) <= actions
    assert set(MODAL_OPENERS) <= set(MODAL_SELECTORS)
    assert all(p.modal_url for p in PAGES if p.action and p.action not in PAGE_ACTIONS)
    assert all(p.modal_url for p in PAGES if p.action == "search_open")


def test_extra_fixtures_idempotent(db):
    from downtime.models import DowntimePointRequest, DowntimeResult
    from play_tracker.models import PlayCopy
    from player_characters.models import JunkMark

    call_command("seed_demo", verbosity=0)
    assert not User.objects.filter(email__in=["gm-only@example.com", "clubadmin@example.com"])
    extra_fixtures()
    counts = lambda: (  # noqa: E731
        User.objects.count(),
        Membership.objects.count(),
        JunkMark.objects.count(),
        DowntimePointRequest.objects.count(),
        DowntimeResult.objects.count(),
        PlayCopy.objects.count(),
    )
    first = counts()
    extra_fixtures()
    assert counts() == first
    gm_only = Membership.objects.get(user__email="gm-only@example.com")
    assert gm_only.is_game_master and not gm_only.is_club_admin
    admin = Membership.objects.get(user__email="clubadmin@example.com")
    assert admin.is_club_admin and not admin.is_game_master


VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}
_SIMPLE = re.compile(r"^(?P<tag>[a-z0-9]*)(?P<rest>(?:[.#][\w-]+|\[[^\]]+\])*)$")
_PART = re.compile(r"[.#][\w-]+|\[[^\]]+\]")


def _matches(selector, tag, attrs):
    """Does one compound selector (tag, .class, [attr], [attr="v"], [attr*="v"]) match?"""
    m = _SIMPLE.match(selector)
    assert m, f"unsupported selector {selector!r}"
    if m["tag"] and m["tag"] != tag:
        return False
    for part in _PART.findall(m["rest"]):
        if part[0] == ".":
            if part[1:] not in (attrs.get("class") or "").split():
                return False
        elif part[0] == "#":
            if attrs.get("id") != part[1:]:
                return False
        else:
            body = part[1:-1]
            name, op, value = re.match(r"([\w-]+)(\*?=)?(.*)", body).groups()
            if name not in attrs:
                return False
            if op:
                value = value.strip("\"'")
                have = attrs[name] or ""
                if (op == "=" and have != value) or (op == "*=" and value not in have):
                    return False
    return True


class _Finder(HTMLParser):
    """Collect the tags that match the last part of a selector, with an ancestor stack."""

    def __init__(self, selector):
        super().__init__()
        self.selector = selector.split()[-1]
        self.stack = []
        self.found = []  # one list of ancestor class strings per match

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if _matches(self.selector, tag, attrs):
            self.found.append([a.get("class") or "" for _, a in self.stack])
        if tag not in VOID:
            self.stack.append((tag, attrs))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


def _find(html, selector):
    finder = _Finder(selector)
    finder.feed(html)
    return finder.found


def _in_dropdown(ancestors):
    return any("dropdown-menu" in c.split() for c in ancestors)


def _problems(client, demo, page):
    """Everything wrong with one page, as the real screenshot run would meet it."""
    out = []
    client.logout()
    email = ROLES[page.role]
    if email:
        client.force_login(User.objects.get(email=email))
    follow = page.role in ("alice", "bob") and (
        page.name.startswith("club-home-") or page.name == "topbar-menu-open"
    )
    resp = client.get(page.url(demo), follow=follow)
    if resp.status_code != 200:
        return [f"{page.name}: GET {page.url(demo)} gave {resp.status_code}"]
    if page.action == "search_open":
        if "wm-command-input" not in resp.content.decode():
            out.append(f"{page.name}: no command palette input")
    elif page.action and page.action not in PAGE_ACTIONS:
        html = resp.content.decode()
        selector = MODAL_SELECTORS.get(page.action)
        matches = _find(html, selector) if selector else []
        if not matches:
            out.append(f"{page.name}: no trigger {selector}")
        elif all(_in_dropdown(m) for m in matches):
            opener = MODAL_OPENERS.get(page.action)
            if not opener:
                out.append(f"{page.name}: trigger is in a closed dropdown, no MODAL_OPENERS entry")
            elif not _find(html, opener):
                out.append(f"{page.name}: no opener {opener}")
    if page.modal_url:
        resp = client.get(page.modal_url(demo), HTTP_HX_REQUEST="true")
        if resp.status_code != 200:
            out.append(f"{page.name}: modal {page.modal_url(demo)} gave {resp.status_code}")
    return out


@pytest.mark.story("U503")
def test_every_page_reaches_its_target(client, demo):
    """Same role, URL and trigger as the real run; names every broken page at once."""
    problems = [line for page in PAGES for line in _problems(client, demo, page)]
    assert not problems, "\n".join(problems)


@pytest.mark.story("U503")
def test_matcher_finds_triggers():
    html = (
        '<div class="dropdown-menu"><a data-app-modal hx-get="/x/archive/">a</a></div>'
        '<br><a data-app-modal href="/y/">b</a>'
    )
    assert _find(html, 'a[data-app-modal][hx-get*="/archive/"]') == [["dropdown-menu"]]
    assert _find(html, 'a[data-app-modal][hx-get*="/unarchive/"]') == []
    assert _find(html, 'a[data-app-modal][href*="/y/"]') == [[]]


# ---- Browser guard-rail tests (run with pytest -m browser) ----

# Pages that are allowed to have OVERFLOW at 390px with a reason.
OVERFLOW_ALLOWLIST = {
    # Print pages are fixed by scaling (N-17), but the tool may still flag them
    "characters-print-items",
    "characters-print-item-full",
    "characters-print-item-grid",
    "characters-slips-print-aria",
    "characters-print-item-choose",
    "characters-print-items-per-item",
    "characters-print-item-grid-per-item",
}


# Pages that are allowed to have CLIPPED input.form-control at 390px with a reason.
CLIPPED_INPUT_ALLOWLIST = {
    "agent-batch-detail",
    "agent-proposed-item-detail",
}


ROOT = Path(__file__).resolve().parent.parent


def _fail_lines(stdout):
    return [line for line in stdout.splitlines() if line.startswith("FAIL ")]


@functools.cache
def _run_screenshots_audit(pages_glob="*", extra_args=()):
    """Run screenshots.py at 390 and 768 px as a subprocess and return its output.

    OVERFLOW and CLIPPED lines print only at those two widths, so the other audit
    widths would only add time. The result is cached: every test reads one run.
    """
    cmd = [
        sys.executable,
        "scripts/screenshots.py",
        "--widths",
        "390,768",
        "--out",
        tempfile.mkdtemp(prefix="audit-shots-"),
    ]
    if pages_glob != "*":
        cmd.extend(["--pages", pages_glob])
    if extra_args:
        cmd.extend(extra_args)

    result = subprocess.run(
        cmd,
        cwd=ROOT,
        capture_output=True,
        text=True,
        env=os.environ.copy(),
        timeout=1800,
    )
    return result.stdout, result.stderr, result.returncode


@pytest.mark.browser
def test_no_overflow_at_390px():
    """No page has horizontal overflow at 390px (B-01, B-04).

    Reads the 390/768 px screenshots run and fails on any OVERFLOW line at 390px.
    """
    stdout, stderr, returncode = _run_screenshots_audit()

    # Parse OVERFLOW lines
    overflow_pages = []
    for line in stdout.splitlines():
        if line.startswith("OVERFLOW "):
            page_name = line.split("OVERFLOW ")[1].split("@")[0]
            if page_name not in OVERFLOW_ALLOWLIST:
                overflow_pages.append(page_name)

    assert not overflow_pages, f"OVERFLOW at 390px on pages: {', '.join(overflow_pages)}"
    assert not _fail_lines(stdout), "\n".join(_fail_lines(stdout))
    assert returncode == 0, stderr[-2000:]


@pytest.mark.browser
def test_no_clipped_input_form_control_at_390px():
    """No page has CLIPPED input.form-control at 390px (B-45, B-41).

    Reads the 390/768 px screenshots run and fails on any CLIPPED line naming input.form-control.
    """
    stdout, stderr, returncode = _run_screenshots_audit()

    # Parse CLIPPED lines that mention input.form-control
    clipped_pages = []
    for line in stdout.splitlines():
        if line.startswith("CLIPPED ") and "input.form-control" in line:
            page_name = line.split("CLIPPED ")[1].split("@")[0].split(" ")[0]
            if page_name not in CLIPPED_INPUT_ALLOWLIST:
                clipped_pages.append(page_name)

    msg = f"CLIPPED input.form-control at 390px on pages: {', '.join(clipped_pages)}"
    assert not clipped_pages, msg
    assert not _fail_lines(stdout), "\n".join(_fail_lines(stdout))


@pytest.mark.browser
def test_agent_batch_detail_clipped_check():
    """Check the two open CLIPPED lines on agent-batch-detail and agent-proposed-item-detail.

    These are tracked in the audit as open checks. Fix them if they are real.
    """
    stdout, stderr, returncode = _run_screenshots_audit(
        pages_glob="agent-batch-detail,agent-proposed-item-detail"
    )

    # Check for any CLIPPED or OVERFLOW on these specific pages
    issues = []
    for line in stdout.splitlines():
        if line.startswith("CLIPPED ") or line.startswith("OVERFLOW "):
            if "agent-batch-detail" in line or "agent-proposed-item-detail" in line:
                issues.append(line)

    # If there are issues, they need to be fixed in the agent templates
    if issues:
        pytest.fail(f"Agent pages have CLIPPED/OVERFLOW issues: {'; '.join(issues)}")
