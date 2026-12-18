"""Guard tests that keep every page on the shared look (One look L, U665).

Each rule is a pure checker ``check_<rule>(rel, text) -> list[str]``. A guard test runs the
checker over every template and fails on any hit that is not on the rule's allowlist. Each
allowlist entry carries a reason. ``test_each_rule_catches_a_broken_template`` feeds each
checker a broken snippet, so the rules cannot go quiet by accident.
"""

import pathlib
import re

import pytest
from bs4 import BeautifulSoup

pytestmark = pytest.mark.story("U665")

ROOT = pathlib.Path(__file__).resolve().parents[2]
L2 = "One look L2 (01a28acd) moves it"
SKIP_PARTS = (".venv", "site-packages", "node_modules", "__pycache__")


def _templates():
    found = []
    for pattern in ("*.html", "*.txt"):
        for path in ROOT.rglob(pattern):
            rel = path.relative_to(ROOT).as_posix()
            if "templates/" not in rel and not rel.startswith("templates/"):
                continue
            if any(part in rel for part in SKIP_PARTS):
                continue
            if "django/contrib/admin" in rel or "django/views/templates" in rel:
                continue
            found.append((rel, path.read_text()))
    return sorted(found)


def _line(text, pos):
    return text.count("\n", 0, pos) + 1


def _is_html(rel):
    return rel.endswith(".html")


def _is_component(rel):
    return "templates/components/" in rel or rel.startswith("components/")


def _strip_comments(text):
    text = re.sub(
        r"\{%\s*comment\s*%\}.*?\{%\s*endcomment\s*%\}", lambda m: _blank(m), text, flags=re.S
    )
    return re.sub(r"\{#.*?#\}", lambda m: _blank(m), text)


def _blank(match):
    return re.sub(r"[^\n]", " ", match.group(0))


def _run(check, allowlist):
    problems = []
    for rel, text in _templates():
        for hit in check(rel, text):
            if _allowed(hit, rel, allowlist):
                continue
            problems.append(hit)
    assert not problems, "\n".join(problems)


def _allowed(hit, rel, allowlist):
    for key in allowlist:
        if isinstance(key, tuple):
            if key[0] == rel and key[1] in hit:
                return True
        elif key == rel:
            return True
    return False


# ---- Rule 1: back links (U639) ----

BACK_LINK_ALLOWLIST = {
    "accounts/templates/accounts/inbox/message_new.html": "side menu page (decision 1)",
    "accounts/templates/accounts/inbox/stock_request_new.html": "side menu page (decision 1)",
    "templates/registration/password_change_form.html": "side menu page 'Change password'",
    "accounts/templates/accounts/invites/join_new_account.html": "public join start, no parent",
    "mail/templates/mail/confirm_email.html": "landing page from an email link",
    "mail/templates/mail/email_rsvp_confirm.html": "landing page from an email link",
}
PAGE_WORDS = {"form", "new", "create", "edit", "confirm", "delete"}


def check_back_links(rel, text):
    if not _is_html(rel):
        return []
    hits = []
    body = _strip_comments(text)
    for m in re.finditer(r'back_label="([^"]*)"', body):
        if not m.group(1).startswith("Back to "):
            hits.append(f"{rel}:L{_line(body, m.start())}: back_label must start 'Back to '")
    if "&larr;" in body or "←" in body:
        hits.append(f"{rel}: hand-written arrow; use components/back_link.html")
    name = pathlib.PurePosixPath(rel).name
    stem = name[: -len(".html")]
    is_page = (
        re.search(r'\{%\s*extends\s+"base\.html"', body)
        and not name.startswith("_")
        and not _is_component(rel)
        and PAGE_WORDS & set(stem.split("_"))
    )
    # A variable back_label cannot be checked; only presence of the two args is.
    if is_page and not ("back_url" in body and "back_label" in body):
        hits.append(f"{rel}: create, edit or confirm page has no back_url and back_label")
    return hits


@pytest.mark.story("U639")
def test_create_edit_and_confirm_pages_have_a_back_link():
    _run(check_back_links, BACK_LINK_ALLOWLIST)


# ---- Rule 2: dates (U640) ----

DATE_RE = re.compile(r"\|date:\s*([\"'])(.*?)\1")
ALLOWED_DATE_FORMATS = {"DATE_FORMAT", "DATETIME_FORMAT", "j M Y", "l, j M Y", "F Y", "j M"}
DATE_ALLOWLIST = {
    ("accounts/templates/accounts/clubs/export.html", '"j M Y H:i"'): L2,
    ("play_sessions/templates/play_sessions/_month_grid.html", '"j F Y"'): (
        "spoken aria-label; test_calendar asserts the full month"
    ),
    ("downtime/templates/downtime/agenda/_body.html", '"j F"'): "spoken aria-label",
    ("sandbox/templates/sandbox/_banner.html", '"D j M, H:i T"'): (
        "demo end time needs weekday and time zone"
    ),
}


def check_date_formats(rel, text):
    hits = []
    body = _strip_comments(text)
    for m in DATE_RE.finditer(body):
        fmt = m.group(2)
        if fmt in ALLOWED_DATE_FORMATS:
            continue
        before = body[max(0, m.start() - 100) : m.start()]
        around = body[max(0, m.start() - 100) : m.end() + 100]
        if 'type="date"' in around or 'type="datetime-local"' in around:
            continue
        if re.search(r"[?&][\w.-]+=\{\{[^}]*$", before):
            continue
        if re.search(r'datetime="[^"]*\{\{[^}]*$', before):
            continue
        hits.append(f'{rel}:L{_line(body, m.start())}: raw date format "{fmt}"')
    return hits


@pytest.mark.story("U640")
def test_no_raw_date_formats():
    _run(check_date_formats, DATE_ALLOWLIST)


# ---- Rule 3: status (U641) ----

BADGE_ALLOWLIST = {
    "accounts/templates/accounts/clubs/settings.html": "raw badge; " + L2,
    "accounts/templates/accounts/invites/links.html": "raw badge; " + L2,
    "character_options/templates/character_options/_edition_badge.html": "raw badge; " + L2,
    "downtime/templates/downtime/play/_jobs.html": "raw badge; " + L2,
    "items/templates/items/_picker_results.html": "raw badge; " + L2,
    "items/templates/items/_replacement_preview.html": "raw badge; " + L2,
    "items/templates/items/enchantments/_list.html": "raw badge; " + L2,
    "play_sessions/templates/play_sessions/_bringing_button.html": "raw badge; " + L2,
    "player_items/templates/player_items/_notices.html": "raw badge; " + L2,
    "shops/templates/shops/browse/_enchanting.html": "raw badge; " + L2,
    "shops/templates/shops/browse/_shelves.html": "raw badge; " + L2,
    "shops/templates/shops/browse/_stock.html": "raw badge; " + L2,
    "templates/accounts/_dashboard_consumables.html": "raw badge; " + L2,
    "templates/accounts/_dashboard_map.html": "raw badge; " + L2,
    "templates/accounts/_dashboard_messages.html": "raw badge; " + L2,
    "templates/accounts/_dashboard_notices.html": "raw badge; " + L2,
    "templates/accounts/_dashboard_player_shop.html": "raw badge; " + L2,
    "templates/accounts/_dashboard_section.html": "raw badge; " + L2,
    "templates/accounts/modals/_buy_potions.html": "raw badge; " + L2,
    "templates/starting_equipment/magic/_picker_results.html": "raw badge; " + L2,
    "wishlist/templates/wishlist/_dashboard_wishlist.html": "raw badge; " + L2,
}
STATUS_CELL_RE = re.compile(
    r"<td[^>]*>\s*\{\{\s*[\w.]*(?:\.status|get_status_display|\.state|get_state_display)\s*\}\}\s*</td>"
)
CLASS_RE = re.compile(r'class="([^"]*)"')


def check_status(rel, text):
    if not _is_html(rel) or _is_component(rel):
        return []
    hits = []
    body = _strip_comments(text)
    for m in CLASS_RE.finditer(body):
        if re.search(r"(?<![\w-])badge(?![\w-])", m.group(1)):
            hits.append(f"{rel}:L{_line(body, m.start())}: raw badge; use status_badge")
    for m in STATUS_CELL_RE.finditer(body):
        hits.append(f"{rel}:L{_line(body, m.start())}: bare status in a cell; use status_badge")
    return hits


@pytest.mark.story("U641")
def test_status_uses_the_shared_pill():
    _run(check_status, BADGE_ALLOWLIST)


# ---- Rule 4: empty mark (U642) ----

EMPTY_ALLOWLIST = {}
EMPTY_MARKS = r"(?:-|–|&ndash;|n/a)"
DEFAULT_RE = re.compile(r"\|default(?:_if_none)?:\s*([\"'])\s*" + EMPTY_MARKS + r"\s*\1", re.I)
EMPTY_CELL_RE = re.compile(r"<(td|dd|span)\b[^>]*>\s*" + EMPTY_MARKS + r"\s*</\1>", re.I)


def check_empty_mark(rel, text):
    hits = []
    body = _strip_comments(text)
    for m in DEFAULT_RE.finditer(body):
        hits.append(f"{rel}:L{_line(body, m.start())}: empty value; use |or_dash")
    if _is_html(rel):
        for m in EMPTY_CELL_RE.finditer(body):
            hits.append(f"{rel}:L{_line(body, m.start())}: hand-written empty mark")
    return hits


@pytest.mark.story("U642")
def test_empty_value_uses_the_em_dash():
    _run(check_empty_mark, EMPTY_ALLOWLIST)


# ---- Rule 5: empty lists (U660) ----

EMPTY_LIST_ALLOWLIST = {
    "accounts/templates/accounts/clubs/export.html": L2,
    "achievements/templates/achievements/year_review.html": L2,
    "play_sessions/templates/play_sessions/initiative_picker.html": L2,
    "templates/accounts/dashboard_no_character.html": L2,
    "quests/templates/quests/index.html": "themed quest board (decision 8)",
    "downtime/templates/downtime/play/_jobs.html": "themed chalk board",
    "templates/starting_equipment/magic/step.html": ("sheet notice with role=status"),
    "character_build/templates/character_build/_choice_preview.html": (
        "sentence in a preview, not a list page"
    ),
    "items/templates/items/_replacement_preview.html": "sentence in a preview, not a list page",
    "goals/templates/goals/_reward_card.html": "sentence in a card, not a list page",
}
NO_TEXT_RE = re.compile(r"^\s*(No |None|Nothing|You don't have|There are no)")
BLOCK_TAG_RE = re.compile(r"<(p|div|tr|li|ul|section)\b")
TAG_RE = re.compile(r"\{%\s*(\w+)[^%]*?%\}")


def _branch_ok(rel, branch):
    if "empty_state" in branch or "data_table_empty" in branch:
        return True
    if "empty_mark" in branch or "or_dash" in branch:
        return True
    if "dropdown-item-text" in branch:
        return True
    if "print" in rel.rsplit("/", 1)[-1]:
        return True
    return not BLOCK_TAG_RE.search(branch)


def _empty_branches(body):
    """Yield (pos, text) of each {% empty %} branch and each no-items {% else %} branch."""
    stack = []
    pieces = []
    for m in re.finditer(r"\{%\s*(\w+)([^%]*?)%\}", body):
        tag, args = m.group(1), m.group(2)
        if tag in ("for", "if"):
            stack.append({"tag": tag, "args": args, "start": m.end(), "branch": None})
        elif tag in ("empty", "else") and stack:
            top = stack[-1]
            if top["tag"] == "for" and tag == "empty":
                top["branch"] = ("empty", m.end())
            elif top["tag"] == "if" and tag == "else" and top["branch"] is None:
                top["branch"] = ("else", m.end())
                top["true_text"] = body[top["start"] : m.start()]
        elif tag in ("endfor", "endif") and stack:
            top = stack.pop()
            if top["branch"] is None:
                continue
            kind, start = top["branch"]
            text = body[start : m.start()]
            if kind == "empty":
                pieces.append((start, text))
            else:
                cond = top["args"].strip()
                cond = re.sub(r"\|length|\s*>\s*0", "", cond).strip()
                loop = re.search(
                    r"\{%\s*for\s+.*?\s+in\s+" + re.escape(cond) + r"\b", top["true_text"]
                )
                visible = re.sub(r"\{%.*?%\}|\{\{.*?\}\}|<[^>]*>", "", text, flags=re.S)
                if loop and NO_TEXT_RE.match(visible):
                    pieces.append((start, text))
    return pieces


def check_empty_list(rel, text):
    if not _is_html(rel) or _is_component(rel):
        return []
    body = _strip_comments(text)
    hits = []
    for pos, branch in _empty_branches(body):
        if not _branch_ok(rel, branch):
            hits.append(f"{rel}:L{_line(body, pos)}: empty list; use empty_state")
    return hits


@pytest.mark.story("U660")
def test_empty_lists_use_the_empty_state():
    _run(check_empty_list, EMPTY_LIST_ALLOWLIST)


# ---- Rule 6: print button (U644) ----

PRINT_ALLOWLIST = {
    "player_characters/templates/player_characters/characters/print.html": (
        "shadowed by the templates/ copy"
    ),
    "player_characters/templates/player_characters/characters/print_item_choose.html": (
        "layout chooser, no print action"
    ),
    "templates/accounts/_print_session_pack_modal.html": "chooser modal",
}


def check_print_button(rel, text):
    if not _is_html(rel) or _is_component(rel):
        return []
    name = rel.rsplit("/", 1)[-1]
    if "print" not in name and "data-wm-print" not in text:
        return []
    body = _strip_comments(text)
    n = len(re.findall(r"components/print_button\.html", body))
    if n != 1:
        return [f"{rel}: print page has {n} print buttons, expected 1"]
    return []


@pytest.mark.story("U644")
def test_print_pages_have_one_print_button():
    _run(check_print_button, PRINT_ALLOWLIST)


# ---- Rule 7: header (U643) ----

HEADER_ALLOWLIST = {}


def check_header(rel, text):
    if not _is_html(rel):
        return []
    body = _strip_comments(text)
    hits = []
    for m in re.finditer(r"(?<![\w-])page-header(?![\w-])", body):
        hits.append(f"{rel}:L{_line(body, m.start())}: old page-header class")
    for m in re.finditer(r"\{%\s*include\s+\"components/page_header\.html\"[^%]*%\}", body):
        tag = m.group(0)
        label = re.search(r'action_label="New ', tag)
        if label and 'action_icon="plus-lg"' not in tag:
            hits.append(f"{rel}:L{_line(body, m.start())}: New X action needs the plus icon")
    for m in re.finditer(r"<(a|button)\b[^>]*\bbtn\b[^>]*>(.*?)</\1>", body, re.S):
        inner = m.group(2).strip()
        visible = re.sub(r"\{%.*?%\}|\{\{.*?\}\}", "", inner, flags=re.S)
        visible = re.sub(r"<[^>]*>", "", visible).strip()
        if visible.startswith("New ") and "plus-lg" not in inner:
            hits.append(f"{rel}:L{_line(body, m.start())}: New X button needs the plus icon")
    return hits


@pytest.mark.story("U643")
def test_header_uses_page_header_and_plus_icon():
    _run(check_header, HEADER_ALLOWLIST)


# ---- Rule 8: words (U661) ----

WORDS_ALLOWLIST = {}
WORDS_RE = re.compile(r"\b(?:log in|log out|logged out|colors?)\b|(?-i:\bGm notes\b)", re.I)
VISIBLE_ATTRS = ("title", "aria-label", "placeholder", "alt", "value")


def _visible_strings(rel, text):
    body = _strip_comments(text)
    body = re.sub(r"\{%.*?%\}|\{\{.*?\}\}", " ", body, flags=re.S)
    if not _is_html(rel):
        return [body]
    soup = BeautifulSoup(body, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    out = [soup.get_text(" ")]
    for el in soup.find_all(True):
        for attr in VISIBLE_ATTRS:
            value = el.get(attr)
            if isinstance(value, str):
                out.append(value)
    return out


def check_words(rel, text):
    hits = []
    for chunk in _visible_strings(rel, text):
        for m in WORDS_RE.finditer(chunk):
            hits.append(f"{rel}: house words: found {m.group(0)!r}")
    return hits


@pytest.mark.story("U661")
def test_house_words():
    _run(check_words, WORDS_ALLOWLIST)


# ---- The allowlists and the checkers themselves ----


def test_allowlisted_paths_still_exist():
    rels = {rel for rel, _ in _templates()}
    lists = [
        BACK_LINK_ALLOWLIST,
        DATE_ALLOWLIST,
        BADGE_ALLOWLIST,
        EMPTY_ALLOWLIST,
        EMPTY_LIST_ALLOWLIST,
        PRINT_ALLOWLIST,
        HEADER_ALLOWLIST,
        WORDS_ALLOWLIST,
    ]
    stale = []
    for allowlist in lists:
        for key, reason in allowlist.items():
            path = key[0] if isinstance(key, tuple) else key
            assert reason, f"allowlist entry {key} has no reason"
            if not any(r == path or r.endswith("/" + path) for r in rels):
                stale.append(path)
    assert not stale, f"stale allowlist entries: {stale}"


BROKEN = [
    (check_back_links, "a/templates/a/thing_edit.html", '{% extends "base.html" %}no link'),
    (check_back_links, "a/templates/a/x.html", '{% include "c" with back_label="Items" %}'),
    (check_date_formats, "a/templates/a/x.html", '{{ d|date:"Y-m-d" }}'),
    (check_date_formats, "a/templates/a/x.html", "{{ d|date:'d/m' }}"),
    (check_status, "a/templates/a/x.html", '<span class="badge bg-info">x</span>'),
    (check_status, "a/templates/a/x.html", "<td>{{ o.status }}</td>"),
    (check_empty_mark, "a/templates/a/x.html", '{{ v|default:"-" }}'),
    (check_empty_mark, "a/templates/a/x.html", "<td>&ndash;</td>"),
    (
        check_empty_list,
        "a/templates/a/x.html",
        "{% for i in xs %}<li>{{ i }}</li>{% empty %}<p>No xs.</p>{% endfor %}",
    ),
    (
        check_empty_list,
        "a/templates/a/x.html",
        "{% if xs %}{% for i in xs %}{{ i }}{% endfor %}{% else %}<p>No xs.</p>{% endif %}",
    ),
    (check_print_button, "a/templates/a/print_x.html", "<button>Print</button>"),
    (check_header, "a/templates/a/x.html", '<div class="page-header">x</div>'),
    (
        check_header,
        "a/templates/a/x.html",
        '{% include "components/page_header.html" with action_label="New cat" %}',
    ),
    (check_words, "a/templates/a/x.html", "<p>Log in to continue</p>"),
    (check_words, "a/templates/a/x.html", '<input placeholder="Pick a color">'),
]


@pytest.mark.parametrize("check,rel,text", BROKEN)
def test_each_rule_catches_a_broken_template(check, rel, text):
    assert check(rel, text)


def test_clean_snippets_pass():
    assert not check_date_formats("a/templates/a/x.html", '{{ d|date:"j M Y" }}')
    assert not check_date_formats("a/templates/a/x.html", '<a href="?d={{ d|date:"Y-m-d" }}">')
    assert not check_header("a/templates/a/x.html", '<div class="wm-page-header">x</div>')
    assert not check_words("a/templates/a/x.html", "<p>{# Log in #}Sign in</p>")
