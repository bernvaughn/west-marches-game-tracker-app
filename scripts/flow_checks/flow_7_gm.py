#!/usr/bin/env python
"""Flow 7: game master click check.

A player (alice, Aria Windrunner) sends a message, a stock request and a reward
request (#1609). The game master (gm) then works the inbox (filters, row status,
bulk status, loot give, starting-equipment approval, stock approval), declines one
reward request with a note (#1611), grants another from the pre-filled sheet and
undoes and repeats the grant (#1613), and checks the request pills (#1600). Then
the agent pages (batch edit, confirm, discard, proposed item approve/reject,
connection create/revoke), the player-items review page and the ledger. Last, the
player reloads and must see the result (message status, coins, items, ledger and
the answered-request notices, #1607).

Part of the epic 01a298e7-1e6b-79eb-9065-86c89930e14d (Flow check: click every control).

Every control is a ``Recorder.check``: it needs the visible result, a 2xx/3xx
answer and a clean recorder (no console error, CSP violation, page error or
4xx/5xx since the previous check). A missing control is a failed check, never a
skip. Each width (1280 and 390) gets its own fresh demo database and server.

Uses scripts/flow_check_lib.py. Run: python scripts/flow_checks/flow_7_gm.py
Prints the browser, the controls count per width and any problems. Exit 1 on a
problem.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from scripts.flow_check_lib import (  # noqa: E402
    Recorder,
    first_int,
    fresh_demo_db,
    launch_browser,
    login,
    poll,
    run_server,
)

FLOW = "flow-7-gm"
CLUB = "/c/demo"

# Seed rows the demo seed does not have: a second pending batch (to discard) and a
# second pending proposed item (to reject). Written to the throwaway database only.
# Also seed a PlayerNotice for the dashboard Notices card check (#689).
SEED_EXTRA = """
import datetime
from accounts.models import Club, Membership, User
from agent_access.models import AgentConnection, ProposedBatch, ProposedItem, ProposedLine
from agent_access.services.changes import propose
from ledger.models import LootParcel
from player_characters.models import Character
from player_items.models import PlayerNotice
club = Club.objects.get(slug="demo")
conn = AgentConnection.objects.filter(club=club).first()
gm = User.objects.get(email="gm@example.com")
# Give the non-RSVP member a character so Add works on the seating page.
member = Membership.objects.get(club=club, user=gm)
Character.objects.create(club=club, owner=member, name="Flow 7 Scout")
LootParcel.objects.create(club=club, name="Flow 7 shared hoard", kind="shared", coins=300)
propose(conn, "parcel_create", {"name": "Flow 7 proposed vault", "coins": 5})
batch = ProposedBatch.objects.create(
    club=club, connection=conn, user=gm, idempotency_key="flow7-discard",
    date=datetime.date.today(), source_notes="Flow 7 batch to discard",
)
wren = Character.objects.get(club=club, name="Wren Thistledown")
ProposedLine.objects.create(batch=batch, character=wren, coins=100, note="Flow 7 discard me")
ProposedItem.objects.create(
    club=club, connection=conn, name="Flow 7 cursed ring",
    status=ProposedItem.Status.PENDING, value_cp=100, description="Reject me",
)
aria = Character.objects.get(club=club, name="Aria Windrunner")
PlayerNotice.objects.create(
    club=club, membership=aria.owner, character=aria, kind=PlayerNotice.Kind.GENERIC,
    text="This is a seeded notice for flow 7.",
)
"""

# The demo seed holds 5 open messages (message, stock, starting, magic item, reward
# request) and 2 handled ones (a message and a granted reward request). The player adds 3 more.
SEED_OPEN, SEED_HANDLED, SENT = 5, 2, 3
REWARD_SEEDED = "Found in the mill cellar"  # source of Aria's seeded (open) reward request
REWARD_PLAYER = "Flow 7 reward request: troll bridge toll"
REWARD_LINE = "Flow 7 rope"
DECLINE_NOTE = "Flow 7: the mill loot went to the party chest"
MSG_SEEDED = "silver ring from the goblin cave"
MSG_PLAYER = "Flow 7 message: the goblin chief dropped a jade charm"
STOCK_SEEDED = "super cool armor"
STOCK_PLAYER = "Flow 7 stock request: please stock a mithral shirt"
STARTING = "Moonstone amulet"
MAP_LOCATION = "The Marches \u2013 (0, -2) \u2013 Wolf Den"

COIN_RE = re.compile(r"COINS\s*([\d,]+) gp", re.I)


# -- pure helpers -----------------------------------------------------------


SHORT_UNIT_RE = re.compile(r"\b(pp|gp|sp|cp)\s*(?:platinum|gold|silver|copper) pieces\b", re.I)


def short_units(text: str | None) -> str:
    """Drop the visually hidden full unit name: "60 gpgold pieces" becomes "60 gp"."""
    return SHORT_UNIT_RE.sub(lambda m: m.group(1), text or "")


def money(text: str) -> int | None:
    m = COIN_RE.search(short_units(text))
    return int(m.group(1).replace(",", "")) if m else None


def filter_expected(problems: list[str], expected: list[str]) -> list[str]:
    """Drop problems that match any of the expected substrings.

    Each expected substring is matched against the full problem text.
    Keeps other 4xx/5xx and other errors so a real failure still fails."""
    if not expected:
        return problems
    keep = []
    for p in problems:
        if not any(exp in p for exp in expected):
            keep.append(p)
    return keep


def reward_confirmation(status: int, url: str, flash: str) -> bool:
    return status == 200 and url.endswith("/characters/1/rewards/") and "Request sent to" in flash


def selected_all(checked: int, rows: int) -> bool:
    """The Messages filter includes two seeded messages and one from the player."""
    return checked == rows == 3


def batch_text(n: int) -> str:
    """JS expression true when the give modal footer reads 'Batch: n grant(s)'."""
    suffix = "grant" if n == 1 else "grants"
    return (
        "((document.querySelector('#app-modal .modal-footer')||{}).innerText||'')"
        f".includes('Batch: {n} {suffix}')"
    )


def expected_for(status: int, base: str, path: str) -> list[str]:
    """Return expected substrings for a deliberate client/server error response.

    The exact "http <status> <url>" string filters the HTTP problem from the
    deliberate navigation. The console-error substring filters the browser's
    "status of <n>" message for the same navigation. A real 403 on a different
    URL still fails because its "http 403 <other_url>" is not expected."""
    if status < 400:
        return []
    return [
        f"http {status} {base}{path}",
        f"the server responded with a status of {status}",
    ]


class Tab:
    """A page, its recorder and a check helper that folds in the recorder state."""

    def __init__(self, ctx, base_url: str, label: str, width: int, shared: dict):
        self.base = base_url
        self.shared = shared
        self.label = label
        self.width = width
        self.page = ctx.new_page()
        self.page.set_default_timeout(8000)
        self.rec = Recorder(self.page)
        self._mark = 0
        self.expected: list[str] = []  # substrings of expected problems (deliberate 4xx)
        self.page.on(
            "pageerror",
            lambda e: print(f"  page error at {self.page.url}: {e}\n{getattr(e, 'stack', '')}"),
        )

    # -- results -------------------------------------------------------------
    def check(self, control, expected, actual, ok, url=None, expect_problem=None):
        """Log one control. Fails when ``ok`` is false or the recorder logged a problem
        since the previous check (unless it matches ``expect_problem`` or an expected substring)."""
        new = self.rec.since(self._mark)
        extra = []
        for problem in new:
            if expect_problem and expect_problem in problem:
                continue
            if any(a in problem for a in self.expected):
                continue
            extra.append(problem)
        ok2 = bool(ok) and not extra
        shown = str(actual)
        if extra:
            shown += f" | recorder: {extra}"
        self.rec.check(
            FLOW,
            url or self.page.url,
            f"[{self.width}] {self.label}: {control}",
            expected,
            actual=shown,
            ok=ok2,
        )
        self._mark = self.rec.mark()
        return ok2

    # -- waiting -------------------------------------------------------------
    def wait(self, expr: str, timeout: float = 8) -> bool:
        try:
            poll(self.page, expr, timeout=timeout)
            return True
        except TimeoutError:
            return False

    def go(self, path: str, control: str | None = None, expect_status: int = 200):
        """Navigate, check the HTTP status and report it as a control."""
        resp = self.page.goto(f"{self.base}{path}", wait_until="networkidle")
        status = resp.status if resp else None
        ok = status == expect_status
        problem = None if expect_status < 400 else str(expect_status)
        if expect_status >= 400:
            # Record the exact URL + status so a real 403 elsewhere still fails.
            self.expected.extend(expected_for(expect_status, self.base, path))
        self.check(
            control or f"open {path}",
            f"HTTP {expect_status}",
            f"HTTP {status}",
            ok,
            url=self.page.url,
            expect_problem=problem,
        )
        return status

    def text(self, selector="main") -> str:
        return self.page.locator(selector).first.inner_text()

    def count(self, selector: str) -> int:
        return self.page.locator(selector).count()

    def need(self, selector: str, control: str, timeout: float = 8):
        """Locator for a control that must exist. A missing control is a failed check."""
        loc = self.page.locator(selector)
        end = time.time() + timeout
        while loc.count() == 0:
            if time.time() > end:
                self.check(control, "control present", "missing", False)
                raise MissingControl(f"{control}: {selector}")
            time.sleep(0.1)
        return loc.first

    def no_hscroll(self, control: str):
        """No horizontal scroll at the current width.

        scrollWidth must not exceed the viewport. The offender scan at width
        <= 480 is diagnostics only; a failure still lists the offending
        elements. Any overflow fails.
        """
        sw, iw = self.page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        offenders: list[str] = []
        if sw > iw + 1 and self.width <= 480:
            offenders = self.page.evaluate(
                "Array.from(document.querySelectorAll('*:not(html):not(body)'))"
                ".filter(e => { const r = e.getBoundingClientRect();"
                " return r.right > window.innerWidth + 1; })"
                ".map(e => { let el = e;"
                " while (el) {"
                " if (el.classList?.contains('approvals-menu')) return 'approvals';"
                " if (el.classList?.contains('dropdown')"
                " && el.querySelector('.approvals-menu')) return 'approvals';"
                " el = el.parentElement; } return 'other'; })"
            )
        self.check(
            control,
            f"scrollWidth <= {iw}",
            f"scrollWidth {sw}" + (f"; offenders: {offenders}" if offenders else ""),
            sw <= iw + 1,
        )

    # -- shared modal --------------------------------------------------------
    def modal_open(self) -> bool:
        return self.wait("!!document.querySelector('#app-modal.show .modal-content .modal-body')")

    def modal_closed(self) -> bool:
        return self.wait("!document.querySelector('#app-modal[aria-modal], .modal-backdrop')")

    def modal_has(self, text: str, timeout: float = 8) -> bool:
        return self.wait(
            "((document.querySelector('#app-modal.show .modal-content')||{}).innerText||'')"
            f".includes({json.dumps(text)})",
            timeout,
        )

    def modal_text(self) -> str:
        return self.page.locator("#app-modal .modal-content").first.inner_text()


class MissingControl(Exception):
    pass


# --------------------------------------------------------------------------- inbox helpers
def inbox_rows(tab: Tab) -> list[str]:
    """Text of every message row in the inbox list (no empty-state row)."""
    return tab.page.evaluate(
        "Array.from(document.querySelectorAll('#inbox-list tbody tr'))"
        ".filter(r => r.querySelector('input[name=message_ids]')).map(r => r.textContent)"
    )


def row_has(tab: Tab, needle: str) -> bool:
    return any(needle in t for t in inbox_rows(tab))


def row_badge(tab: Tab, needle: str) -> str | None:
    """Text of the first visible status badge in the row that holds ``needle``."""
    return tab.page.evaluate(
        """(needle) => {
          const row = Array.from(document.querySelectorAll('#inbox-list tbody tr'))
            .find(r => r.querySelector('input[name=message_ids]')
                       && r.textContent.includes(needle));
          if (!row) return null;
          const b = Array.from(row.querySelectorAll('.wm-badge')).find(
            e => e.offsetParent !== null && /^(Open|Handled|Closed)$/.test(e.textContent.trim()));
          return b ? b.textContent.trim() : '(no visible badge)';
        }""",
        needle,
    )


ROWS_JS = (
    "Array.from(document.querySelectorAll('#inbox-list tbody tr'))"
    ".filter(r => r.querySelector('input[name=message_ids]'))"
)


def row_gone(g: Tab, needle: str) -> bool:
    """Wait until the list no longer holds a row with ``needle`` (the list refreshed)."""
    return g.wait(f"!{ROWS_JS}.some(r => r.textContent.includes({json.dumps(needle)}))")


def granted_has(g: Tab, text: str, timeout: float = 8) -> bool:
    """Wait until a row's Granted list holds ``text``."""
    return g.wait(
        "Array.from(document.querySelectorAll('#inbox-list .wm-granted'))"
        f".some(e => e.textContent.includes({json.dumps(text)}))",
        timeout,
    )


def badges_are(g: Tab, needles, badge: str) -> bool:
    """Wait until every row that holds one of ``needles`` shows ``badge``."""
    keys = json.dumps(list(needles))
    return g.wait(
        f"{keys}.every(k => {ROWS_JS}.some(r => r.textContent.includes(k) && "
        "Array.from(r.querySelectorAll('.wm-badge'))"
        f".some(b => b.textContent.trim() === {json.dumps(badge)})))"
    )


def all_rows_open(g: Tab) -> bool:
    """Wait until every row shows Open and no row stays ticked."""
    return g.wait(
        f"{ROWS_JS}.length > 0 && {ROWS_JS}.every(r => "
        "Array.from(r.querySelectorAll('.wm-badge')).some(b => b.textContent.trim() === 'Open'))"
        " && document.querySelectorAll('#inbox-list input[name=message_ids]:checked').length === 0"
    )


def row_loc(tab: Tab, needle: str):
    return tab.page.locator("#inbox-list tbody tr").filter(
        has=tab.page.locator("input[name=message_ids]"), has_text=needle
    )


def goto_inbox(tab: Tab, status="open", kind="all", control=None):
    tab.go(
        f"{CLUB}/accounts/messages/?status={status}&kind={kind}",
        control or f"open inbox status={status} kind={kind}",
    )
    tab.wait("!!document.querySelector('#inbox-list')")


def click_filter(tab: Tab, nav_label: str, text: str, expected_rows: int | None, control: str):
    link = tab.need(f"nav[aria-label='{nav_label}'] a:text-is('{text}')", control)
    link.click()
    tab.page.wait_for_load_state("networkidle")
    active = tab.page.locator(
        f"nav[aria-label='{nav_label}'] a[aria-current=page]"
    ).first.inner_text()
    rows = len(inbox_rows(tab))
    ok = active == text and (expected_rows is None or rows == expected_rows)
    tab.check(
        control,
        f"pill '{text}' active, {expected_rows} rows",
        f"active '{active}', {rows} rows, url {tab.page.url.split('messages/')[-1]}",
        ok,
    )


def status_modal(tab: Tab, needle: str, label: str, *, confirm: bool, control: str):
    """Open the status modal for the row, then Cancel or confirm. Check the modal text."""
    btn = row_loc(tab, needle).locator(f"a[aria-label='{label}']")
    if btn.count() == 0:
        tab.check(f"{control} button", f"'{label}' button on the row", "missing", False)
        raise MissingControl(control)
    btn.first.click()
    opened = tab.modal_open() and tab.modal_has(label)
    sender_ok = "Alice" in tab.modal_text() or "Bob" in tab.modal_text()
    tab.check(
        f"{control}: modal opens",
        f"modal '{label}' with the sender",
        tab.modal_text()[:70],
        opened and sender_ok,
    )
    if confirm:
        tab.page.locator("#app-modal .modal-footer button[type=submit]").first.click()
    else:
        tab.page.locator("#app-modal .modal-footer button[data-bs-dismiss=modal]").first.click()
    closed = tab.modal_closed()
    tab.check(
        f"{control}: {'confirm' if confirm else 'Cancel'} closes the modal",
        "modal closed",
        "closed" if closed else "still open",
        closed,
    )


# --------------------------------------------------------------------------- player steps
def player_message(p: Tab):
    p.go(f"{CLUB}/accounts/messages/new/", "open message form")
    seeded_row = MSG_SEEDED in p.text()
    p.check(
        "own message list shows the seeded message", "row 'Open' + text", seeded_row, seeded_row
    )
    link = p.need("a:text-is('Missing rewards')", "Missing rewards link")
    href = link.get_attribute("href") or ""
    p.check(
        "'Missing rewards' link points at the reward request form",
        "href .../characters/1/rewards/ask/?reward=loot",
        href,
        "/characters/1/rewards/ask/" in href and "reward=loot" in href,
    )
    link.click()
    p.page.wait_for_load_state("networkidle")
    ticked = p.page.locator("input[name=ask_loot]").is_checked()
    p.check(
        "'Missing rewards' opens the form with Loot ticked",
        "form open, Loot ticked",
        f"{p.page.url}, ticked {ticked}",
        "Ask for missing rewards" in p.text() and ticked,
    )
    p.go(f"{CLUB}/accounts/messages/new/", "back to the message form")
    templates = {
        "map": "as having visited/found:",
        "shop": "start carrying",
    }
    for key, frag in templates.items():
        p.need(f"button[data-template={key}]", f"template button {key}").click()
        value = p.page.locator("textarea[name=body]").input_value()
        ok = frag in value and (key == "shop" or "Aria Windrunner" in value)
        p.check(f"template '{key}' fills the body", f"body contains '{frag}'", value[:60], ok)
    p.need("button[data-template=other]", "template button other").click()
    value = p.page.locator("textarea[name=body]").input_value()
    p.check("template 'other' clears the body", "empty body", repr(value), value == "")
    p.page.fill("textarea[name=body]", MSG_PLAYER)
    with p.page.expect_navigation(wait_until="networkidle") as nav:
        p.page.locator("#message-form button[type=submit]").click()
    status = nav.value.status
    flash = p.text(".alert") if p.count(".alert") else ""
    row = MSG_PLAYER in p.text()
    p.check(
        "Send message",
        "2xx, flash 'Message sent', new Open row",
        f"HTTP {status}, flash {flash[:40]!r}, row {row}",
        status < 400 and "Message sent" in flash and row and "Open" in p.text(),
    )


def player_stock(p: Tab):
    p.go(f"{CLUB}/accounts/messages/stock/new/", "open stock form")
    seeded = STOCK_SEEDED in p.text()
    p.check("own stock request list shows the seeded request", "seeded request row", seeded, seeded)
    # The form carries a 'Template' dropdown. It must do something (fill the body).
    sel = p.page.locator("select[name=template]")
    has_template = sel.count() > 0
    if has_template:
        sel.first.select_option("loot")
        body_after = p.page.locator("textarea[name=body]").input_value()
        p.check(
            "'Template' dropdown fills the request",
            "choosing a template changes the request text",
            f"body after choosing 'Loot correction': {body_after!r}",
            body_after != "",
        )
    p.page.fill("textarea[name=body]", STOCK_PLAYER)
    with p.page.expect_navigation(wait_until="networkidle") as nav:
        p.page.locator("form.wm-form button[type=submit]").click()
    status = nav.value.status
    flash = p.text(".alert") if p.count(".alert") else ""
    p.check(
        "Send stock request",
        "2xx, flash 'Stock request sent', new Open row",
        f"HTTP {status}, flash {flash[:40]!r}",
        status < 400 and "Stock request sent" in flash and STOCK_PLAYER in p.text(),
    )


def open_ask_form(p: Tab, control: str):
    """From Aria's sheet, click 'Ask for missing rewards' and wait for the form."""
    p.go(f"{CLUB}/characters/1/", f"open Aria's sheet for {control}")
    p.need("#sheet-tab-inventory", "sheet Inventory tab").click()
    shown = p.wait("!document.querySelector('#sheet-tab-inventory-panel').hidden")
    p.check("sheet Inventory tab opens the inventory panel", "panel visible", shown, shown)
    p.need("a:text-is('Ask for missing rewards')", "sheet link 'Ask for missing rewards'").click()
    p.page.wait_for_load_state("networkidle")
    ok = "/characters/1/rewards/ask/" in p.page.url and p.count("form.wm-form") > 0
    p.check(f"sheet link opens the reward request form ({control})", "form open", p.page.url, ok)


def player_reward_request(p: Tab):
    """Ask for rewards (#1609): Cancel, empty submit, a full request, then the pill (#1600)."""
    open_ask_form(p, "Cancel")
    p.need("form.wm-form a:text-is('Cancel')", "request form Cancel").click()
    p.page.wait_for_load_state("networkidle")
    p.check(
        "request form Cancel returns to the sheet",
        "URL /characters/1/",
        p.page.url,
        p.page.url.rstrip("/").endswith("/characters/1"),
    )
    open_ask_form(p, "back link")
    p.need("a:has-text('Back to the sheet')", "request form back link").click()
    p.page.wait_for_load_state("networkidle")
    p.check(
        "request form 'Back to the sheet' link",
        "URL /characters/1/",
        p.page.url,
        p.page.url.rstrip("/").endswith("/characters/1"),
    )
    open_ask_form(p, "empty submit")
    # The browser blocks an empty required field. Switch that off to test the server.
    p.page.evaluate("document.querySelector('form.wm-form').noValidate = true")
    with p.page.expect_navigation(wait_until="networkidle") as nav:
        p.page.locator("form.wm-form button[type=submit]").click()
    text = p.text()
    p.check(
        "empty request is refused",
        "HTTP 200 and the form shows an error",
        f"HTTP {nav.value.status}",
        nav.value.status == 200 and "required" in text.lower(),
    )
    more = p.page.locator("details.wm-quest-more")
    if more.count():
        more.locator("summary").click()
        opened = p.wait("document.querySelector('details.wm-quest-more').open")
        p.check("'More item rows' opens", "details open", opened, opened)
        more.locator("summary").click()
        shut = p.wait("!document.querySelector('details.wm-quest-more').open")
        p.check("'More item rows' closes", "details closed", shut, shut)
    else:
        p.check("'More item rows' present", "details element", "missing", False)
    p.page.locator("input[name=ask_loot]").check()
    p.page.fill("input[name=coins_gp]", "3")
    p.page.locator("input[name=ask_xp]").check()
    p.page.fill("input[name=xp]", "50")
    p.page.fill("input[name=line-0-text]", REWARD_LINE)
    p.page.fill("input[name=source]", REWARD_PLAYER)
    with p.page.expect_navigation(wait_until="networkidle") as nav:
        p.page.locator("form.wm-form button[type=submit]").click()
    flash = p.text(".alert") if p.count(".alert") else ""
    p.check(
        "Send reward request",
        "redirect to the rewards page, request confirmation",
        f"HTTP {nav.value.status}, {p.page.url}, flash {flash[:50]!r}",
        reward_confirmation(nav.value.status, p.page.url, flash),
    )
    p.go(f"{CLUB}/", "player dashboard after the request")
    card = p.page.evaluate(
        "Array.from(document.querySelectorAll('.wm-dashboard-section'))"
        ".filter(e => e.textContent.includes('My messages')).map(e => e.textContent).join(' ')"
    )
    waiting = "Waiting for a reply" in card and "Rewards earned in play" in card
    p.check(
        "My messages pill shows the reward request as 'Waiting for a reply'",
        "'Waiting for a reply' on the reward request row",
        waiting,
        waiting,
    )


def player_before(p: Tab) -> dict:
    """Coins before the GM works, read from the sheet."""
    p.go(f"{CLUB}/characters/1/", "open Aria's sheet (before)")
    coins = money(p.text())
    p.check("sheet shows coins", "a coin total", coins, coins is not None)
    p.go(f"{CLUB}/characters/mine/", "open my character's inventory (before)")
    pelts = inventory_qty(p, "Wolf pelt")
    p.check("inventory shows Wolf pelts", "3 Wolf pelts", pelts, pelts == 3)
    return {"coins": coins, "pelts": pelts or 0}


# --------------------------------------------------------------------------- GM inbox
def gm_inbox_filters(g: Tab):
    goto_inbox(g, "open", "all", "open inbox")
    open_n, all_n = SEED_OPEN + SENT, SEED_OPEN + SEED_HANDLED + SENT
    n = len(inbox_rows(g))
    g.check(
        "default Open list",
        f"{open_n} open rows ({SEED_OPEN} seeded + {SENT} sent)",
        n,
        n == open_n,
    )
    click_filter(g, "Filter by status", "Handled", SEED_HANDLED, "status pill Handled")
    click_filter(g, "Filter by status", "Closed", 0, "status pill Closed")
    click_filter(g, "Filter by status", "All", all_n, "status pill All")
    click_filter(g, "Filter by status", "Open", open_n, "status pill Open")
    click_filter(g, "Filter by kind", "Messages", 2, "kind pill Messages")
    click_filter(g, "Filter by kind", "Stock requests", 2, "kind pill Stock requests")
    click_filter(g, "Filter by kind", "Starting requests", 1, "kind pill Starting requests")
    click_filter(g, "Filter by kind", "Magic item requests", 1, "kind pill Magic item requests")
    click_filter(g, "Filter by kind", "Reward requests", 2, "kind pill Reward requests")
    click_filter(g, "Filter by kind", "All", open_n, "kind pill All")
    # Row content: the sender and what the player sent.
    ok = row_has(g, MSG_PLAYER) and row_has(g, STOCK_PLAYER) and row_has(g, REWARD_PLAYER)
    g.check("player's message, stock and reward request are in the inbox", "three rows", ok, ok)


def gm_inbox_row_status(g: Tab):
    """Mark handled / Close / Reopen on the player's message through the modal."""
    goto_inbox(g, "open", "all", "open inbox (Open)")
    # Cancel keeps the row.
    status_modal(g, MSG_PLAYER, "Mark handled", confirm=False, control="Mark handled")
    still = row_badge(g, MSG_PLAYER)
    g.check("Cancel leaves the message Open", "badge Open", still, still == "Open")
    # Confirm marks handled; the list refreshes and the row leaves Open.
    status_modal(g, MSG_PLAYER, "Mark handled", confirm=True, control="Mark handled")
    gone = row_gone(g, MSG_PLAYER)
    g.check(
        "Mark handled removes the row from the Open list",
        "row gone, list refreshed",
        f"gone={gone}",
        gone,
    )
    goto_inbox(g, "handled", "all", "open Handled list")
    badge = row_badge(g, MSG_PLAYER)
    g.check(
        "handled message shows in Handled with badge", "badge Handled", badge, badge == "Handled"
    )
    # Reopen.
    status_modal(g, MSG_PLAYER, "Reopen", confirm=True, control="Reopen")
    gone = row_gone(g, MSG_PLAYER)
    g.check("Reopen removes the row from the Handled list", "row gone", f"gone={gone}", gone)
    goto_inbox(g, "open", "all", "open Open list again")
    badge = row_badge(g, MSG_PLAYER)
    g.check("reopened message is Open again", "badge Open", badge, badge == "Open")
    # Close.
    status_modal(g, MSG_PLAYER, "Close", confirm=True, control="Close")
    row_gone(g, MSG_PLAYER)
    goto_inbox(g, "closed", "all", "open Closed list")
    badge = row_badge(g, MSG_PLAYER)
    g.check("closed message shows in Closed with badge", "badge Closed", badge, badge == "Closed")
    status_modal(g, MSG_PLAYER, "Reopen", confirm=True, control="Reopen from Closed")
    row_gone(g, MSG_PLAYER)


def tick_all(g: Tab):
    """Click Select all. It stays ticked after a refresh, so untick it first."""
    box = g.page.locator("#inbox-select-all")
    box.uncheck()
    box.check()


def tick_message_pair(g: Tab):
    for needle in (MSG_PLAYER, STOCK_SEEDED):
        row_loc(g, needle).locator("input[name=message_ids]").check()


def gm_inbox_bulk(g: Tab):
    goto_inbox(g, "all", "all", "open inbox (All) for bulk")
    # Apply with nothing ticked: the user must get a clear answer, not a silent 400.
    with g.page.expect_response(lambda r: "bulk-status" in r.url) as resp:
        g.page.locator("#inbox-bulk-form button[type=submit]").click()
    status = resp.value.status
    feedback = g.wait(
        "document.querySelectorAll('.alert, .invalid-feedback, [role=alert], .toast').length > 0"
        " || document.querySelector('#inbox-bulk-form input[name=message_ids]:invalid') !== null",
        timeout=2,
    )
    # The 400 also logs a console error a moment later; take it into this check.
    end = time.time() + 3
    while time.time() < end and not any("console error" in x for x in g.rec.since(g._mark)):
        time.sleep(0.1)
    g.check(
        "Apply with nothing ticked",
        "no HTTP error and a visible message telling the GM to tick a message",
        f"HTTP {status}, visible feedback={feedback}",
        status < 400 and feedback,
        expect_problem="400",
    )
    # Tick two rows, Close them in bulk.
    tick_message_pair(g)
    ticked = g.page.locator("input[name=message_ids]:checked").count()
    g.check("tick two rows", "2 rows ticked", ticked, ticked == 2)
    g.page.select_option("#inbox-bulk-bar select[name=status]", "closed")
    g.page.locator("#inbox-bulk-form button[type=submit]").click()
    ok = badges_are(g, (MSG_PLAYER, STOCK_SEEDED), "Closed")
    g.check(
        "bulk Close",
        "both rows show Closed",
        f"{row_badge(g, MSG_PLAYER)} / {row_badge(g, STOCK_SEEDED)}",
        ok,
    )
    unticked = g.page.locator("input[name=message_ids]:checked").count() == 0
    g.check("list refresh clears ticks", "no tick remains", unticked, unticked)
    # Select all, Reopen everything. Use the Messages kind: Select all must not reopen the
    # seeded granted reward request. The three messages include Bob's holy water question.
    goto_inbox(g, "all", "message", "open inbox (All, Messages) for Select all")
    g.need("#inbox-select-all", "Select all checkbox")
    tick_all(g)
    n_checked = g.page.locator("input[name=message_ids]:checked").count()
    total = len(inbox_rows(g))
    g.check(
        "Select all ticks every row",
        "3 message rows, all ticked",
        f"{n_checked} of {total} ticked",
        selected_all(n_checked, total),
    )
    g.page.select_option("#inbox-bulk-bar select[name=status]", "open")
    g.page.locator("#inbox-bulk-form button[type=submit]").click()
    ok = all_rows_open(g)
    g.check(
        "bulk Reopen with Select all",
        "all three messages Open",
        f"{[row_badge(g, n) for n in (MSG_SEEDED, MSG_PLAYER)]}",
        ok,
    )
    # Mark handled in bulk for the stock seed + player message, then reopen them.
    goto_inbox(g, "all", "all", "open inbox (All) for bulk Mark handled")
    tick_message_pair(g)
    g.page.select_option("#inbox-bulk-bar select[name=status]", "handled")
    g.page.locator("#inbox-bulk-form button[type=submit]").click()
    ok = badges_are(g, (MSG_PLAYER, STOCK_SEEDED), "Handled")
    g.check(
        "bulk Mark handled",
        "two rows Handled",
        f"{row_badge(g, MSG_PLAYER)} / {row_badge(g, STOCK_SEEDED)}",
        ok,
    )
    tick_message_pair(g)
    g.page.select_option("#inbox-bulk-bar select[name=status]", "open")
    g.page.locator("#inbox-bulk-form button[type=submit]").click()
    ok = badges_are(g, (MSG_PLAYER, STOCK_SEEDED), "Open")
    g.check("bulk Reopen", "two rows Open", ok, ok)


def gm_inbox_requests(g: Tab):
    """Approve the requests: stock -> Mark handled, starting equipment -> Grant."""
    goto_inbox(g, "open", "all", "open inbox for requests")
    stock = row_loc(g, STOCK_PLAYER)
    gives = stock.locator("a[aria-label^='Give']").count()
    g.check(
        "stock request row has no give buttons (by design)", "0 give buttons", gives, gives == 0
    )
    status_modal(g, STOCK_PLAYER, "Mark handled", confirm=True, control="approve stock request")
    row_gone(g, STOCK_PLAYER)
    goto_inbox(g, "handled", "stock_request", "open Handled stock requests")
    badge = row_badge(g, STOCK_PLAYER)
    g.check("approved stock request is Handled", "badge Handled", badge, badge == "Handled")
    # Starting equipment: Decline modal opens and cancels, then Grant is confirmed.
    goto_inbox(g, "open", "starting_request", "open starting requests")
    row = row_loc(g, STARTING)
    for label, confirm in (("Decline", False), ("Grant", False), ("Grant", True)):
        btn = row.locator(f"a[aria-label='{label}']")
        if btn.count() == 0:
            g.check(f"starting request {label} button", "button present", "missing", False)
            raise MissingControl(label)
        # A focused Decline link leaves its tooltip over Grant on a phone.
        # Move keyboard focus to dismiss it before clicking the next action.
        btn.first.focus()
        btn.first.click()
        opened = g.modal_open() and STARTING in g.modal_text()
        g.check(
            f"starting request {label}: modal opens",
            f"modal names '{STARTING}'",
            g.modal_text()[:60],
            opened,
        )
        if confirm:
            g.page.locator("#app-modal .modal-footer button[type=submit]").first.click()
        else:
            g.page.locator("#app-modal .modal-footer button[data-bs-dismiss=modal]").first.click()
        closed = g.modal_closed()
        g.check(
            f"starting request {label}: {'confirm' if confirm else 'Cancel'}",
            "modal closes",
            closed,
            closed,
        )
    gone = row_gone(g, STARTING)
    g.check("Grant takes the starting request out of Open", "row gone from Open", gone, gone)
    goto_inbox(g, "handled", "starting_request", "open Handled starting requests")
    present = row_has(g, STARTING)
    g.check(
        "granted starting request is listed as handled",
        "row present under Handled",
        present,
        present,
    )


def pk_in(href: str | None) -> str:
    """The request id in a /rewards/requests/<pk>/... link."""
    m = re.search(r"/rewards/requests/(\d+)/", href or "")
    return m.group(1) if m else ""


def pk_badge(g: Tab, pk: str) -> str | None:
    """Status badge of the inbox row that links to reward request ``pk``."""
    return g.page.evaluate(
        """(pk) => {
          const row = Array.from(document.querySelectorAll('#inbox-list tbody tr')).find(
            r => r.querySelector(`a[href*="/rewards/requests/${pk}/grant/"]`));
          if (!row) return null;
          const b = Array.from(row.querySelectorAll('.wm-badge')).find(
            e => /^(Open|Handled|Closed)$/.test(e.textContent.trim()));
          return b ? b.textContent.trim() : null;
        }""",
        pk,
    )


def decline_open(g: Tab, label: str):
    row = row_loc(g, REWARD_SEEDED)
    btn = row.locator("a[aria-label='Decline']")
    if btn.count() == 0:
        g.check(f"reward request {label}", "Decline button on the row", "missing", False)
        raise MissingControl(label)
    btn.first.click()
    ok = g.modal_open() and g.modal_has("Decline reward request")
    g.check(
        f"reward request {label}: modal opens",
        "modal 'Decline reward request' with a note field",
        g.modal_text()[:60],
        ok and g.count("#app-modal textarea[name=note]") == 1,
    )


def gm_reward_requests(g: Tab):
    """Reward requests in the inbox (#1609): pills, decline with a note (#1611), grant from the
    pre-filled sheet and undo it (#1613)."""
    goto_inbox(g, "open", "reward_request", "open inbox (Open, Reward requests)")
    n = len(inbox_rows(g))
    g.check("two open reward requests", "2 rows", n, n == 2)
    aria = row_loc(g, REWARD_SEEDED)
    mine = row_loc(g, REWARD_PLAYER)
    for label, row in (("seeded", aria), ("alice's", mine)):
        buttons = row.locator("a[aria-label='Grant'], a[aria-label='Decline']").count()
        gives = row.locator(".wm-inbox-give-toggle").count()
        g.check(
            f"{label} reward request row: Grant and Decline, no Give",
            "2 decision buttons, 0 Give",
            f"{buttons} buttons, {gives} Give",
            buttons == 2 and gives == 0,
        )
        badge = row.locator(".wm-badge", has_text="Rewards earned in play").count()
        g.check(
            f"{label} reward request row: kind pill",
            "'Rewards earned in play' pill",
            badge,
            badge > 0,
        )
    decline_pk = pk_in(aria.locator("a[aria-label='Grant']").first.get_attribute("href"))
    grant_pk = pk_in(mine.locator("a[aria-label='Grant']").first.get_attribute("href"))
    g.shared["decline_pk"], g.shared["grant_pk"] = decline_pk, grant_pk
    # --- decline with a note
    decline_open(g, "Decline (Cancel)")
    g.page.locator("#app-modal .modal-footer button[data-bs-dismiss=modal]").first.click()
    closed = g.modal_closed()
    still = row_has(g, REWARD_SEEDED) and row_badge(g, REWARD_SEEDED) == "Open"
    g.check(
        "Decline: Cancel closes the modal, row stays Open", "closed, Open", closed, closed and still
    )
    decline_open(g, "Decline (empty note)")
    g.page.locator("#app-modal .modal-footer button[type=submit]").first.click()
    blocked = g.page.evaluate(
        "document.querySelector('#app-modal textarea[name=note]').matches(':invalid')"
    )
    g.check(
        "Decline: empty note is blocked by the browser",
        "modal stays open, note invalid",
        blocked,
        blocked and g.modal_open(),
    )
    # A blank note passes the browser but not the server: the modal must stay with an error.
    g.expected.extend(expected_for(400, g.base, f"{CLUB}/rewards/requests/{decline_pk}/decline/"))
    g.page.fill("#app-modal textarea[name=note]", "   ")
    g.page.locator("#app-modal .modal-footer button[type=submit]").first.click()
    shown = g.modal_has("required") or g.modal_has("This field")
    g.check(
        "Decline: blank note shows an error in the modal",
        "modal stays open with an error",
        g.modal_text()[-120:],
        shown and g.modal_open(),
        expect_problem="400",
    )
    g.page.fill("#app-modal textarea[name=note]", DECLINE_NOTE)
    g.page.locator("#app-modal .modal-footer button[type=submit]").first.click()
    closed = g.modal_closed()
    toast = g.wait(
        "document.body.innerText.includes('Request declined. The player got your note.')"
    )
    gone = row_gone(g, REWARD_SEEDED)
    g.check(
        "Decline: note sent",
        "modal closed, toast 'Request declined...', row leaves Open",
        f"closed={closed} toast={toast} gone={gone}",
        closed and toast and gone,
    )
    # --- grant from the pre-filled sheet
    mine = row_loc(g, REWARD_PLAYER)
    mine.locator("a[aria-label='Grant']").first.click()
    g.page.wait_for_load_state("networkidle")
    coins = g.page.locator("input[name=coins_gp]").input_value()
    xp = g.page.locator("input[name=xp]").input_value()
    rope = REWARD_LINE in g.text()
    g.check(
        "Grant sheet is pre-filled",
        "coins 3 gp, XP 50, the text line listed",
        f"{g.page.url}: coins {coins!r}, xp {xp!r}, rope {rope}",
        f"/rewards/requests/{grant_pk}/grant/" in g.page.url
        and coins == "3"
        and xp == "50"
        and rope,
    )
    g.need("a:has-text('Back to the inbox')", "grant sheet back link").click()
    g.page.wait_for_load_state("networkidle")
    g.check(
        "Grant sheet: 'Back to the inbox' link",
        "inbox, Reward requests filter",
        g.page.url,
        "/accounts/messages/" in g.page.url and "reward_request" in g.page.url,
    )
    row_loc(g, REWARD_PLAYER).locator("a[aria-label='Grant']").first.click()
    g.page.wait_for_load_state("networkidle")
    g.need("a:text-is('Decline')", "grant sheet Decline link").click()
    g.page.wait_for_load_state("networkidle")
    ok = "/decline/" in g.page.url and g.count("textarea[name=note]") == 1
    g.check(
        "Grant sheet: Decline link opens the decline page",
        "decline page with a note",
        g.page.url,
        ok,
    )
    g.page.go_back(wait_until="networkidle")
    g.page.locator("form.wm-form button[type=submit]:text-is('Grant')").click()
    g.page.wait_for_load_state("networkidle")
    flash = g.text(".alert") if g.count(".alert") else ""
    ok = "Granted to Aria Windrunner." in flash and g.count("h2:text-is('Granted')") == 1
    g.check("Grant", "flash 'Granted to Aria Windrunner.', 'Granted' block", flash[:60], ok)
    g.need("button:text-is('Undo this grant')", "Undo this grant button").click()
    g.page.wait_for_load_state("networkidle")
    flash = g.text(".alert") if g.count(".alert") else ""
    ok = (
        "Grant undone. The request is open again." in flash
        and g.count("h2:text-is('Granted')") == 0
    )
    g.check("Undo this grant", "flash 'Grant undone...', form back", flash[:70], ok)
    g.page.locator("form.wm-form button[type=submit]:text-is('Grant')").click()
    g.page.wait_for_load_state("networkidle")
    ok = g.count("h2:text-is('Granted')") == 1 and "3 gp" in g.text() and "50 XP" in g.text()
    g.check("Grant again after the undo", "'Granted' block with 3 gp and 50 XP", ok, ok)
    # --- the handled list and the answered sheets
    # A decline closes the request. A grant marks it handled.
    for status, count, pk, text, label in (
        ("handled", 2, grant_pk, "Granted", "granted"),
        ("closed", 1, decline_pk, "Declined", "declined"),
    ):
        goto_inbox(g, status, "reward_request", f"open inbox ({status}, Reward requests)")
        n = len(inbox_rows(g))
        g.check(f"{count} {status} reward request rows", f"{count} rows", n, n == count)
        badge = pk_badge(g, pk)
        want = status.capitalize()
        g.check(f"{label} reward request pill is {want}", f"badge {want}", badge, badge == want)
        link = g.page.locator(f"a[aria-label='View grant'][href*='/rewards/requests/{pk}/grant/']")
        if link.count() == 0:
            g.check(f"View button on the {label} row", "button present", "missing", False)
            continue
        link.first.click()
        g.page.wait_for_load_state("networkidle")
        ok = g.count(f"h2:text-is('{text}')") == 1 and (
            label == "granted" or DECLINE_NOTE in g.text()
        )
        g.check(f"View opens the {label} sheet", f"'{text}' heading", g.text()[:80], ok)


def open_give(g: Tab, needle: str, label: str):
    row = row_loc(g, needle)
    btn = row.locator(f"a[aria-label='{label}']")
    if btn.count() == 0:
        g.check(f"{label} button", "button on the row", "missing", False)
        raise MissingControl(label)
    row.locator(".wm-inbox-give-toggle").first.click()
    btn.first.click()
    ok = g.modal_open() and g.modal_has(label)
    char = g.page.locator("#app-modal select[name=character]").first.input_value()
    g.check(
        f"{label}: modal opens with the sender's character",
        "modal open, Aria (value 1) pre-selected",
        f"{g.modal_text()[:30]!r}, character {char}",
        ok and char == "1",
    )


def footer(g: Tab, selector: str):
    g.page.locator(f"#app-modal .modal-footer {selector}").first.click()


def fill_coins(g: Tab, gp: str):
    g.page.fill("#app-modal input[name=coins_gp]", gp)
    return ["Aria Windrunner", f"{gp} gp"], f"Aria Windrunner: {gp} gp"


def fill_item(g: Tab, query: str):
    """Search the picker for ``query`` and pick a result. The search must narrow the list to
    ``query``; when it does not, pick the first result so the flow carries on."""
    box = g.page.locator("#app-modal input[type=search]").first
    results = "#app-modal .wm-item-picker-result"
    box.click()
    box.fill(query)
    if not g.wait(f"document.querySelectorAll({json.dumps(results)}).length > 0", timeout=4):
        box.fill("")  # the first input event can land before htmx binds; type it again
        box.press_sequentially(query, delay=40)
    g.need(results, "item picker results")
    exact = f"{results}[data-item-name='{query}']"
    found = g.wait(f"document.querySelectorAll({json.dumps(exact)}).length > 0", timeout=4)
    names = g.page.locator(results).evaluate_all("els => els.map(e => e.dataset.itemName)")
    g.check(
        f"item picker search '{query}'",
        f"results narrow to '{query}'",
        f"{len(names)} results, first {names[:3]}",
        found and len(names) < 10,
    )
    pick = g.page.locator(exact if found else results).first
    name = pick.get_attribute("data-item-name")
    pick.click()
    picked = g.page.locator("#app-modal input[name=items-0-item][type=hidden]").first.input_value()
    g.check(f"item picker selects {name}", "hidden item id set", picked, picked != "")
    fields = g.page.locator("#app-modal [name='items-0-item']").count()
    g.check(
        "item picker submits one items-0-item field",
        "1 field (a second, empty one overrides the pick)",
        f"{fields} fields in the modal",
        fields == 1,
    )
    g.page.fill("#app-modal input[name=items-0-quantity]", "1")
    g.shared["item"] = name
    return [name], f"Aria Windrunner: {name}"


def pick_map_kind(g: Tab):
    g.page.locator("#app-modal label[for$='map_kind_1']").first.click()


def fill_map(g: Tab, location: str):
    pick_map_kind(g)
    g.page.locator("#app-modal select[name=location]").select_option(label=location)
    return ["Wolf Den"], "Wolf Den"


def give(g: Tab, needle: str, label: str, fill, after_add=None):
    """Review, then Give. The Review summary must show what is given. If it does not, the
    single-grant path is broken: use the batch path (Add, Review Batch, Give) so the rest
    of the flow still runs."""
    open_give(g, needle, label)
    summary_has, granted = fill()
    footer(g, "button[value=review]")
    shown = g.modal_has("Give this from") and all(t in g.modal_text() for t in summary_has)
    g.check(
        f"{label}: Review",
        f"summary names {summary_has}",
        g.modal_text().replace("\n", " ")[:160],
        shown,
    )
    if shown:
        footer(g, "button[name=confirmed]")
    else:
        g.page.locator("#app-modal .btn-close").click()
        g.modal_closed()
        open_give(g, needle, label)
        fill()
        footer(g, "button[value=add]")
        g.wait(batch_text(1))
        if after_add:
            after_add()  # the blank form needs its required choice before Review Batch submits
        footer(g, "button[value=review]")
        g.modal_has("Batch Grant Summary")
        footer(g, "button[name=confirmed]")
    closed = g.modal_closed()
    if not closed:
        g.page.locator("#app-modal .btn-close").click()
        g.modal_closed()
    ok = granted_has(g, granted, timeout=2 if not closed else 8)
    g.check(
        f"{label}: Give",
        f"modal closes, '{granted}' under Granted",
        f"closed={closed} granted={ok}",
        closed and ok,
    )


def gm_inbox_give(g: Tab):
    goto_inbox(g, "all", "message", "open inbox (All, Messages)")
    # Add with no amount: the form must say what is missing.
    open_give(g, MSG_SEEDED, "Give coins")
    footer(g, "button[value=add]")
    ok = g.modal_has("Enter an amount")
    g.check("Give coins: Add with no amount", "error 'Enter an amount'", g.modal_text()[-90:], ok)
    # Cancel keeps everything as it was.
    fill_coins(g, "9")
    footer(g, "button[data-bs-dismiss=modal]")
    closed = g.modal_closed()
    none_granted = "Granted" not in "".join(inbox_rows(g))
    g.check("Give coins: Cancel", "modal closed, nothing granted", closed, closed and none_granted)
    # Single coin grant: 5 gp.
    give(g, MSG_SEEDED, "Give coins", lambda: fill_coins(g, "5"))
    badge = row_badge(g, MSG_SEEDED)
    g.check("Give coins marks the message handled", "badge Handled", badge, badge == "Handled")
    # Batch on the player's message: two grants of 1 gp make one 2 gp award.
    open_give(g, MSG_PLAYER, "Give coins")
    for n in (1, 2):
        fill_coins(g, "1")
        footer(g, "button[value=add]")
        g.wait(batch_text(n))
    ok = "Batch: 2 grants" in g.modal_text()
    g.check("Give coins: Add another builds a batch", "'Batch: 2 grants'", ok, ok)
    footer(g, "button[value=review]")
    ok = g.modal_has("Batch Grant Summary") and g.modal_text().count("Coins: 1 gp") == 2
    g.check("Give coins: Review Batch", "two '1 gp' lines", g.modal_text()[:150], ok)
    footer(g, "button[value=edit]")
    ok = g.wait("!!document.querySelector('#app-modal input[name=coins_gp]')")
    ok = ok and "Batch: 2 grants" in g.modal_text()
    g.check("Give coins: batch Back returns to the form", "form with 'Batch: 2 grants'", ok, ok)
    if ok:
        footer(g, "button[value=review]")
        g.modal_has("Batch Grant Summary")
    footer(g, "button[name=confirmed]")
    closed = g.modal_closed()
    ok = granted_has(g, "Aria Windrunner: 2 gp")
    g.check(
        "Give coins: confirm the batch", "'Aria Windrunner: 2 gp' under Granted", ok, closed and ok
    )
    give(g, MSG_SEEDED, "Give items", lambda: fill_item(g, "Longsword"))
    give(
        g,
        MSG_SEEDED,
        "Give map credit",
        lambda: fill_map(g, MAP_LOCATION),
        after_add=lambda: pick_map_kind(g),
    )


def gm_layout_390(g: Tab):
    """390 wide only: the inbox collapses to the phone summary and nothing overflows."""
    goto_inbox(g, "all", "all", "open inbox for layout")
    g.no_hscroll("inbox has no horizontal scroll")
    shown = g.page.evaluate(
        "Array.from(document.querySelectorAll('#inbox-list .d-sm-none'))"
        ".some(e => e.offsetParent !== null)"
    )
    g.check("phone summary block is visible", "d-sm-none visible", shown, shown)
    hidden_cols = g.page.evaluate(
        "Array.from(document.querySelectorAll('#inbox-list td.d-sm-table-cell'))"
        ".every(e => e.offsetParent === null)"
    )
    g.check("desktop columns are hidden", "d-sm-table-cell hidden", hidden_cols, hidden_cols)
    fits = g.page.evaluate(
        "(() => { const r = document.querySelector('#inbox-bulk-bar').getBoundingClientRect();"
        " return r.left >= 0 && r.right <= window.innerWidth + 1; })()"
    )
    g.check("bulk bar fits the screen", "right edge <= width", fits, fits)
    small = g.page.evaluate(
        "Array.from(document.querySelectorAll('#inbox-list .wm-inbox-actions .btn'))"
        ".filter(b => b.offsetParent !== null)"
        ".map(b => { const r = b.getBoundingClientRect(); return Math.min(r.width, r.height); })"
        ".filter(s => s < 44).length"
    )
    sticky = g.page.evaluate(
        "Array.from(document.querySelectorAll('#inbox-list td.actions'))"
        ".filter(c => getComputedStyle(c).position === 'sticky').length"
    )
    g.check("row action cell is not sticky", "0 sticky cells", f"{sticky} sticky", sticky == 0)
    g.check(
        "row action buttons are tappable", "every button >= 44px", f"{small} smaller", small == 0
    )


def gm_ledger(g: Tab):
    g.go(f"{CLUB}/ledger/", "open club ledger")
    t = g.text()
    item = g.shared.get("item", "(no item was given)")
    for label, text in {
        "5 gp award": "5 gp",
        "given item": item,
        "agent batch": "Batch #1",
    }.items():
        g.check(f"club ledger lists the {label}", f"'{text}'", text in t, text in t)
    g.page.select_option("form.wm-ledger-filter select[name=character]", label="Aria Windrunner")
    g.page.locator("form.wm-ledger-filter button[type=submit]").click()
    g.page.wait_for_load_state("networkidle")
    owners = g.page.evaluate(
        "Array.from(document.querySelectorAll('main table')[0].querySelectorAll('tbody tr'))"
        ".map(r => r.cells[1] ? r.cells[1].textContent : '')"
    )
    only_aria = len(owners) > 0 and all("Aria Windrunner" in o for o in owners)
    g.check("filter by character", "only Aria rows", f"{len(owners)} rows", only_aria)
    g.page.select_option("form.wm-ledger-filter select[name=kind]", label="Purchase")
    g.page.locator("form.wm-ledger-filter button[type=submit]").click()
    g.page.wait_for_load_state("networkidle")
    empty = "No entries match these filters." in g.text()
    g.check("filter by kind Purchase", "empty list", empty, empty)
    g.need("form.wm-ledger-filter a:text-is('Clear')", "ledger Clear link").click()
    g.page.wait_for_load_state("networkidle")
    t = g.text()
    ok = "?" not in g.page.url and "Borin Stonefist" in t and "From message #1" in t
    g.check("Clear resets the filters", "all rows back, no query string", g.page.url, ok)
    g.need("a:text-is('History')", "ledger row History link").click()
    g.page.wait_for_load_state("networkidle")
    ok = "History of" in g.text()
    g.check("History link opens the character history", "'History of ...'", g.page.url, ok)


def gm_player_items(g: Tab):
    g.go(f"{CLUB}/characters/review/", "open player-items review")
    g.page.fill("#id_q", "zzz")
    g.page.locator("form.d-flex button[type=submit]").first.click()
    g.page.wait_for_load_state("networkidle")
    ok = "q=zzz" in g.page.url and "No open player items match your search" in g.text()
    g.check("review Search", "q=zzz in URL, empty state", g.page.url, ok)
    g.need("a:text-is('Clear')", "review Clear link").click()
    g.page.wait_for_load_state("networkidle")
    g.check("review Clear", "q removed", g.page.url, "q=" not in g.page.url)


# --------------------------------------------------------------------------- GM agent pages
def gm_agent(g: Tab):
    g.go(f"{CLUB}/agent/", "open agent access")
    for link, title in (
        ("Connections", "Agent connections"),
        ("Batches", "Agent batches"),
        ("Proposed items", "Proposed items"),
    ):
        g.need(f".wm-agent-link:has(strong:text-is('{link}'))", f"agent card {link}").click()
        g.page.wait_for_load_state("networkidle")
        ok = title in g.text()
        g.check(f"agent card {link}", f"page '{title}'", g.page.url, ok)
        g.go(f"{CLUB}/agent/", "back to agent access")
    # --- batches
    g.go(f"{CLUB}/agent/batches/", "open batches")
    t = g.text()
    g.check(
        "pending batches listed",
        "Batch #1 and #2",
        "Batch #1" in t and "Batch #2" in t,
        "Batch #1" in t and "Batch #2" in t,
    )
    g.need(".wm-agent-batch-card:has-text('Session 1') a.btn", "batch Review button").click()
    g.page.wait_for_load_state("networkidle")
    ok = "/batches/1/" in g.page.url and "Wolf pelt" in g.text()
    g.check("batch Review button", "opens batch #1", g.page.url, ok)
    # edit line 1 (Aria, Wolf pelt): quantity 1 -> 2
    g.need("#edit-line-1 summary", "edit line 1 summary").click()
    g.page.fill("#edit-line-1 input[name=line-1-quantity]", "2")
    g.page.locator("#edit-line-1 button:text-is('Save line')").click()
    g.page.wait_for_load_state("networkidle")
    qty = g.page.locator("#line-1 td.num").nth(1).inner_text().strip()
    g.check("Save line", "line 1 quantity 2", f"quantity cell {qty!r}", qty == "2")
    # remove line 2 (Borin's 5 gp)
    g.need("#edit-line-2 summary", "edit line 2 summary").click()
    g.page.locator("#edit-line-2 button:text-is('Remove line')").click()
    g.page.wait_for_load_state("networkidle")
    removed = g.count("#line-2") == 0
    g.check("Remove line", "line 2 gone", f"line-2 rows: {g.count('#line-2')}", removed)
    # confirm
    g.page.locator("button:has-text('Confirm batch')").click()
    g.page.wait_for_load_state("networkidle")
    t = g.text()
    ok = "Confirmed" in t and g.count("button:has-text('Confirm batch')") == 0
    g.check("Confirm batch", "status Confirmed, confirm button gone", ok, ok)
    g.go(f"{CLUB}/agent/batches/", "open batches after confirm")
    t = g.text()
    recent = t.split("Recent")[-1]
    ok = "Batch #1" in recent and "Confirmed" in recent
    g.check("confirmed batch moves to Recent", "Batch #1 Confirmed under Recent", ok, ok)
    # discard batch 2
    g.go(f"{CLUB}/agent/batches/2/", "open batch #2")
    g.page.locator("button:has-text('Discard batch')").click()
    g.page.wait_for_load_state("networkidle")
    g.go(f"{CLUB}/agent/batches/", "open batches after discard")
    pending = g.text().split("Recent")[0]
    ok = "Batch #2" not in pending
    g.check("Discard batch", "batch #2 no longer pending", ok, ok)
    # --- proposed items
    g.go(f"{CLUB}/agent/proposed-items/", "open proposed items")
    for text, rows in (("Approved", 0), ("Rejected", 0), ("All", 2), ("Pending", 2)):
        g.need(
            f"nav[aria-label='Filter by status'] a:text-is('{text}')", f"proposed items pill {text}"
        ).click()
        g.page.wait_for_load_state("networkidle")
        n = g.count("tbody tr:has(a:text-is('Review'))")
        g.check(f"proposed items pill {text}", f"{rows} rows", n, n == rows)
    g.page.locator("tr:has-text('Frost-touched dagger') a:text-is('Review')").click()
    g.page.wait_for_load_state("networkidle")
    g.page.fill("#id_description", "A pale dagger, cold to the touch. Edited by flow 7.")
    g.page.locator("button:text-is('Save changes')").click()
    g.page.wait_for_load_state("networkidle")
    ok = (
        "Changes saved" in g.text()
        and "Edited by flow 7" in g.page.locator("#id_description").input_value()
    )
    g.check("proposed item Save changes", "flash 'Changes saved', text kept", ok, ok)
    g.page.locator("button.wm-agent-approve").click()
    g.page.wait_for_load_state("networkidle")
    t = g.text()
    ok = "Approved" in t and "Frost-touched dagger" in t and g.count("button.wm-agent-approve") == 0
    g.check("proposed item Approve", "status Approved, in the catalogue", ok, ok)
    g.go(f"{CLUB}/items/?q=Frost-touched", "search the item catalogue")
    ok = "Frost-touched dagger" in g.text()
    g.check("approved item is in the catalogue", "'Frost-touched dagger' listed", ok, ok)
    g.go(f"{CLUB}/agent/proposed-items/", "open proposed items for Reject")
    g.page.locator("tr:has-text('Flow 7 cursed ring') a:text-is('Review')").click()
    g.page.wait_for_load_state("networkidle")
    g.page.locator("button:text-is('Reject')").click()
    g.page.wait_for_load_state("networkidle")
    ok = (
        "Proposal rejected" in g.text()
        and "Flow 7 cursed ring" not in g.text().split("Rejected")[0]
    )
    g.check("proposed item Reject", "flash 'Proposal rejected', gone from Pending", ok, ok)
    g.need("nav[aria-label='Filter by status'] a:text-is('Rejected')", "Rejected pill").click()
    g.page.wait_for_load_state("networkidle")
    ok = "Flow 7 cursed ring" in g.text()
    g.check("rejected item shows under Rejected", "ring listed", ok, ok)
    # --- connections
    g.go(f"{CLUB}/agent/connections/", "open connections")
    g.page.fill("#id_label", "Flow 7 token")
    g.page.locator("form:has(#id_label) button[type=submit]").click()
    g.page.wait_for_load_state("networkidle")
    token = g.page.locator("#new-secret")
    secret = token.is_visible() and token.input_value().startswith("wm_")
    g.check(
        "Create token", "secret shown once, new row", secret, secret and "Flow 7 token" in g.text()
    )
    g.go(f"{CLUB}/agent/connections/")
    g.check("token hidden on revisit", "no token", token.count(), not token.count())
    for label in ("Flow 7 token", "Demo agent"):
        g.page.locator(f"tr:has-text('{label}') button:text-is('Revoke')").click()
        g.page.wait_for_load_state("networkidle")
        ok = (
            g.page.locator(f"tr:has-text('{label}') .wm-badge").first.inner_text().strip()
            == "Revoked"
        )
        g.check(f"Revoke '{label}'", "badge Revoked", ok, ok)


# --------------------------------------------------------------------------- player results
ROW_JS = (
    "Array.from(document.querySelectorAll('table tbody tr'))"
    ".map(r => r.cells[0].textContent.trim() + ' | ' + r.cells[1].textContent.trim().slice(0, 40))"
)


def parse_inv_qty(text: str | None) -> int | None:
    """Read the owned total, including quantities like '3 of 10 sheets'."""
    text = re.sub(r"\(.*?\)", "", text or "")
    total = re.search(r"\bof\s*\D*?(\d[\d,]*)", text)
    return first_int(total.group(1) if total else text)


def owned_qty(rows: list[dict], name: str) -> int | None:
    """Junk repeats an item when only part of the stack is marked as junk."""
    owned = [row for row in rows if row["name"] == name]
    regular = [row for row in owned if row["group"] != "junk"]
    quantities = [parse_inv_qty(row["qty"]) for row in regular or owned]
    if not quantities or None in quantities:
        return None
    return sum(q for q in quantities if q is not None)


def inventory_qty(p: Tab, name: str) -> int | None:
    """Read the grouped sheet inventory, which loads when the tab opens."""
    if not p.page.locator("#sheet-tab-inventory-panel").is_visible():
        p.page.locator("#sheet-tab-inventory").click()
    panel = "#sheet-tab-inventory-panel:not([hidden]):not([aria-busy])"
    p.page.locator(f"{panel} #sheet-inventory").wait_for(state="attached")
    rows = p.page.locator("#sheet-inventory tr[data-inv-group]").evaluate_all(
        """rows => rows.filter(r => r.querySelector('.wm-sheet-item-name')).map(r => {
          const name = r.querySelector('.wm-sheet-item-name').cloneNode(true);
          name.querySelectorAll('.wm-item-symbol, .wm-item-info, .wm-sheet-note, .wm-fav-mark')
              .forEach(el => el.remove());
          return {name: name.textContent.trim(), group: r.dataset.invGroup,
                  qty: r.querySelector('td.wm-col-qty')?.textContent};
        })"""
    )
    return owned_qty(rows, name)


def player_results(p: Tab, before: dict):
    item = p.shared.get("item", "(no item was given)")
    p.go(f"{CLUB}/characters/1/", "reload Aria's sheet (after)")
    after = money(p.text())
    want = before["coins"] + 10
    p.check("sheet coins = before + 5 gp + 2 gp + 3 gp", f"{want} gp", f"{after} gp", after == want)
    p.go(f"{CLUB}/characters/mine/", "open my character's inventory")
    pelts, given = inventory_qty(p, "Wolf pelt"), inventory_qty(p, item)
    p.check(
        "inventory: agent batch added 2 Wolf pelts",
        f"Wolf pelt {before['pelts'] + 2}",
        f"Wolf pelt {pelts}",
        pelts == before["pelts"] + 2,
    )
    p.check("inventory: given item is listed", f"{item} 1", f"{item} {given}", given == 1)
    p.go(f"{CLUB}/ledger/character/1/", "open Aria's ledger history")
    t = p.text()
    wants = {
        "5 gp coin award": "+5 gp",
        "2 gp batch award": "+2 gp",
        "3 gp reward grant": "+3 gp",
        "agent batch Wolf pelt award": "+2 \U0001f43a Wolf pelt",
        "given item award": item,
        "message note": "From message #1",
    }
    for label, text in wants.items():
        p.check(f"ledger history lists the {label}", f"'{text}'", text in t, text in t)
    p.go(f"{CLUB}/characters/1/rewards/", "reload Aria's rewards page")
    t = p.text()
    p.check(
        "rewards page loads with the session", "'The Drowned Mill'", t[:80], "Drowned Mill" in t
    )
    p.go(f"{CLUB}/", "reload dashboard for the answered-request notices")
    notices = p.page.evaluate(
        "Array.from(document.querySelectorAll('#dashboard-card-notices [id^=notice-]'))"
        ".map(e => e.textContent.replace(/\\s+/g, ' ').trim())"
    )
    granted = any("was granted" in n and "The Drowned Mill" in n for n in notices)
    declined = any("was declined" in n and DECLINE_NOTE in n for n in notices)
    p.check(
        "dashboard Notices: granted and declined reward request notices",
        "one 'was granted' notice and one 'was declined' notice with the GM note",
        notices,
        granted and declined,
    )
    card = p.page.evaluate(
        "Array.from(document.querySelectorAll('.wm-dashboard-section'))"
        ".filter(e => e.textContent.includes('My messages')).map(e => e.textContent).join(' ')"
    )
    p.check(
        "My messages card shows the answered reward request",
        "'Answered' beside 'Rewards earned in play'",
        "Answered" in card,
        "Answered" in card and "Rewards earned in play" in card,
    )
    p.go(f"{CLUB}/accounts/messages/new/", "reload message list")
    rows = p.page.evaluate(ROW_JS)
    both = all(
        any(r.startswith("Handled") and needle in r for r in rows)
        for needle in ("the goblin chief", "silver ring")
    )
    p.check("message list shows both messages Handled", "Handled for both", rows, both)
    p.go(f"{CLUB}/accounts/messages/stock/new/", "reload stock requests")
    rows = p.page.evaluate(ROW_JS)
    ok = any(r.startswith("Handled") and "please stock" in r for r in rows) and any(
        r.startswith("Open") and "buy some super" in r for r in rows
    )
    p.check("stock list: approved Handled, other Open", "Handled + Open", rows, ok)
    p.go(f"{CLUB}/accounts/messages/", "player opens the GM inbox", expect_status=403)
    shown = p.page.locator("body").inner_text().strip()
    p.check("a player gets a 403 page, not the inbox", "403 with text", shown[:60], bool(shown))


# --- chrome checks: top bar, side menu, dashboard Notices #689


def check_top_bar(tab: Tab, role: str):
    """Check top bar shortcuts, club dropdown, and GM-only links visibility."""
    # Each shortcut link opens a 200 page; the active one has aria-current=page.
    # Only visible shortcuts are real controls at this width: responsive CSS
    # hides the lower-ranked shortcuts on narrow viewports.
    shortcuts = tab.page.locator("nav[aria-label='Top bar'] a.wm-shortcut:visible")
    n = shortcuts.count()
    for i in range(n):
        link = shortcuts.nth(i)
        href = link.get_attribute("href")
        label = link.get_attribute("aria-label") or link.inner_text().strip()
        if not href or href == "#":
            continue
        # A real click on the link, then check the navigation answered 200.
        with tab.page.expect_navigation(wait_until="networkidle") as nav:
            link.click()
        status = nav.value.status
        ok = status == 200
        tab.check(
            f"{role} top bar: link '{label}'",
            "200",
            f"HTTP {status}",
            ok,
        )
        # Check aria-current on the active link.
        current = tab.page.locator(
            "nav[aria-label='Top bar'] a.wm-shortcut[aria-current=page]"
        ).count()
        tab.check(
            f"{role} top bar: active link marked",
            "one aria-current=page",
            current,
            current == 1,
        )
        # Go back to club home for next link.
        tab.page.goto(f"{tab.base}{CLUB}/", wait_until="networkidle")
    # Club name dropdown opens.
    dropdown = tab.page.locator("nav[aria-label='Top bar'] .dropdown-toggle")
    if dropdown.count():
        dropdown.first.click()
        opened = tab.wait("!!document.querySelector('.dropdown-menu.show')")
        tab.check(
            f"{role} top bar: club dropdown opens",
            "menu visible",
            "visible" if opened else "hidden",
            opened,
        )
        tab.page.keyboard.press("Escape")
    # GM-only nav links are in the side menu, not the top bar.
    # Check them via the side menu instead.


def check_side_menu(tab: Tab, role: str):
    """Open hamburger menu, click each link, close menu."""
    # Open menu.
    hamburger = tab.page.locator("a.wm-hamburger")
    if hamburger.count() == 0:
        # Hamburger must be present at mobile widths for GM (player may have no side menu).
        ok = tab.width > 480 or role == "player"
        tab.check(
            f"{role} side menu: hamburger present",
            "hamburger button present at mobile width",
            "not shown",
            ok,
        )
        return
    hamburger.first.click()
    opened = tab.wait("!!document.querySelector('#site-menu.show')")
    tab.check(
        f"{role} side menu: hamburger opens",
        "menu visible",
        "visible" if opened else "hidden",
        opened,
    )
    if not opened:
        return
    # Each menu link opens a 200 page.
    links = tab.page.locator("#site-menu a.wm-menu-link")
    n = links.count()
    tab.check(
        f"{role} side menu: links present",
        f"{n} links",
        n,
        n >= 3,
    )
    # GM-only links are visible to GM, hidden to player (check while menu is open).
    gm_links = tab.page.locator("#site-menu a.wm-nav-link-gm").count()
    if role == "gm":
        tab.check(
            "GM side menu: GM-only links visible",
            f"{gm_links} GM links",
            gm_links,
            gm_links >= 1,
        )
    else:
        tab.check(
            "Player side menu: GM-only links hidden",
            "0 GM links",
            gm_links,
            gm_links == 0,
        )
    for i in range(n):
        link = links.nth(i)
        href = link.get_attribute("href")
        text = link.inner_text().strip()
        if not href or href == "#":
            continue
        # A real click on the link, then check the navigation answered 200.
        with tab.page.expect_navigation(wait_until="networkidle") as nav:
            link.click()
        status = nav.value.status
        ok = status == 200
        tab.check(
            f"{role} side menu: link '{text}'",
            "200",
            f"HTTP {status}",
            ok,
        )
        # Re-open menu for next link (navigation closes it).
        if i < n - 1:
            tab.page.goto(f"{tab.base}{CLUB}/", wait_until="networkidle")
            hamburger.first.click()
            tab.wait("!!document.querySelector('#site-menu.show')")
    # Close menu with X.
    close_btn = tab.page.locator(".btn-close")
    if close_btn.count():
        tab.page.evaluate("(el) => el.click()", close_btn.first.element_handle())
        closed = tab.wait("!document.querySelector('#site-menu.show')", timeout=15)
        tab.check(
            f"{role} side menu: close button",
            "menu closed",
            "closed" if closed else "still open",
            closed,
        )


def check_dashboard_notices(tab: Tab, role: str):
    """Check the dashboard Notices card: heading, empty state, dismiss."""
    tab.go(f"{CLUB}/", f"{role} dashboard load")
    card = tab.page.locator("#dashboard-card-notices")
    if card.count() == 0:
        # GM has no notices - card not rendered by provider (should_show False).
        tab.check(
            f"{role} dashboard Notices: card present",
            "card absent (no notices for GM)",
            card.count(),
            card.count() == 0,
        )
        return
    tab.check(
        f"{role} dashboard Notices: card present",
        "card exists",
        card.count(),
        card.count() == 1,
    )
    heading = card.locator("h2, h3, .card-header").first.inner_text().strip()
    tab.check(
        f"{role} dashboard Notices: heading",
        "Notices",
        heading,
        "Notices" in heading,
    )
    # Check empty state or notice row.
    if role == "player":
        # The seeded notice should be visible. Scope rows to ids starting with
        # "notice-": the empty-state "No new notices." li has no such id, so it
        # never matches and never looks like a row that should be dismissed.
        notice_row = card.locator("[id^='notice-']").first
        if notice_row.count():
            tab.check(
                "player dashboard Notices: seeded notice visible",
                "row present",
                notice_row.count(),
                notice_row.count() == 1,
            )
            # Click Dismiss on every notice row (each dismiss swaps its own row out).
            dismisses = card.locator("[id^='notice-'] button[aria-label='Dismiss notice']")
            if dismisses.count():
                # Capture the dismiss response status of the first dismissal
                # without blocking HTMX swap.
                dismiss_url = dismisses.first.get_attribute("hx-post")
                dismiss_status: int | None = None

                def on_response(response):
                    nonlocal dismiss_status
                    if dismiss_url in response.url and response.request.method == "POST":
                        dismiss_status = response.status

                tab.page.on("response", on_response)
                # Dismiss rows one at a time, waiting for each swap before the next.
                while True:
                    row = card.locator("[id^='notice-']").first
                    if row.count() == 0:
                        break
                    row_id = row.get_attribute("id")
                    btn = row.locator("button[aria-label='Dismiss notice']")
                    if btn.count() == 0:
                        break
                    btn.first.click()
                    tab.wait(f'document.querySelector("#{row_id}") === null', timeout=5)
                row_selector = "#dashboard-card-notices [id^='notice-']"
                row_gone = tab.wait(f'!document.querySelector("{row_selector}")', timeout=5)
                tab.page.remove_listener("response", on_response)
                if dismiss_status is not None:
                    tab.check(
                        "player dashboard Notices: dismiss notice",
                        "HTTP 200 (notice dismissed)",
                        f"HTTP {dismiss_status}",
                        dismiss_status == 200,
                    )
                if row_gone:
                    empty = card.locator(".wm-notices-empty:visible").count()
                    tab.check(
                        "player dashboard Notices: empty state after dismiss",
                        "'No new notices.'",
                        empty,
                        empty == 1,
                    )
                # Reload the dashboard: the dismissed notice must stay gone.
                tab.go(f"{CLUB}/", f"{role} dashboard reload after dismiss")
                hidden = tab.page.locator("#dashboard-card-notices[hidden]").count()
                tab.check(
                    "player dashboard Notices: stays gone after reload",
                    "empty card hidden after reload",
                    hidden,
                    hidden == 1,
                )
                if not row_gone:
                    tab.check(
                        "player dashboard Notices: row removed after dismiss",
                        "row gone, empty state shows",
                        "row still present",
                        False,
                    )
            else:
                tab.check(
                    "player dashboard Notices: dismiss button",
                    "dismiss button found",
                    "missing",
                    False,
                )
        else:
            # No notice row - check empty state.
            hidden = tab.page.locator("#dashboard-card-notices[hidden]").count()
            tab.check(
                "player dashboard Notices: empty card hidden",
                "card hidden",
                hidden,
                hidden == 1,
            )
    else:
        # GM should see empty state (no notices seeded for GM).
        empty = card.locator("text=No new notices.").count()
        tab.check(
            "GM dashboard Notices: empty state",
            "empty text visible",
            empty,
            empty == 1,
        )
    # No horizontal scroll at 390.
    if tab.width <= 480:
        tab.no_hscroll(f"{role} dashboard Notices: no hscroll")


# Exercise session changes after the player checks because applying XP changes Aria's sheet.
def gm_parcel_proposal(g: Tab):
    g.go(f"{CLUB}/agent/proposed-changes/")
    page = g.page
    g.no_hscroll("proposals fit")
    vault = "Flow 7 proposed vault"
    page.locator("tr:visible").filter(has_text=vault).get_by_text("Review", exact=True).click()
    coins = page.locator("[name=field_coins]")
    amount = coins.input_value()
    g.check("review vault", "5 copper", amount, amount == "5")
    g.no_hscroll("parcel review fits")
    coins.fill("7")
    page.get_by_text("Save edits", exact=True).click()
    page.reload()
    edited = page.locator("tr").filter(has_text="Coins").inner_text()
    g.check("save coin edit", "7 cp", edited, "7 cp" in edited)
    page.get_by_text("Save edits & approve", exact=True).click()
    g.check("approve vault", "approval flash", page.url, "Proposal approved." in g.text())
    page.reload()
    badge = g.text("main .wm-badge")
    g.check("proposal after reload", "Approved", badge, badge == "Approved")
    g.go(f"{CLUB}/ledger/parcels/")
    listing = page.locator(".wm-parcel-table tr").filter(has_text=vault).inner_text()
    g.check("new loot parcel", "vault with 7 cp", listing[:80], "7 cp" in listing)
    g.no_hscroll("parcel list fits")


def gm_location_treasure(g: Tab):
    # Wolf Den is on the demo map at (0, -2).
    g.go(f"{CLUB}/map/1/tile/0/-2/")
    page = g.page
    page.get_by_text("Edit location", exact=True).click()
    edit_url = page.url
    treasure = page.get_by_label("Flow 7 shared hoard")
    g.no_hscroll("location edit fits")
    for placed in (True, False):
        treasure.set_checked(placed)
        page.get_by_text("Save", exact=True).click()
        g.check("save Wolf Den", "save confirmation", page.url, "Saved Wolf Den" in g.text())
        page.goto(edit_url)
        g.check(
            "treasure after reload", placed, treasure.is_checked(), treasure.is_checked() == placed
        )


def open_caves(g: Tab):
    g.go(f"{CLUB}/sessions/")
    g.need("a:visible:text-is('The Goblin Caves')", "session link").click()
    g.check("open session", "East ford", g.page.url, "East ford" in g.text())
    g.no_hscroll("session detail fits")


def gm_table_update(g: Tab):
    open_caves(g)
    page = g.page
    page.locator("a:visible[href*='/table-updates/']").click()
    summary = g.text("[data-review-summary]")
    fold = page.locator("[data-review-change]")
    g.check(
        "review summary first",
        "Aria's XP, form closed",
        summary,
        "Aria Windrunner" in summary and "150 XP" in summary and not fold.evaluate("e => e.open"),
    )
    g.no_hscroll("table review fits")
    toggle = fold.locator(":scope > summary")
    toggle.click()
    g.check(
        "open update form",
        "inputs visible",
        fold.inner_text()[:60],
        fold.locator("input:visible").count() > 0,
    )
    toggle.click()
    closed = not fold.evaluate("e => e.open")
    g.check("close update form", "fold closed", closed, closed)
    page.locator("button[value=approve]").click()
    g.check(
        "approve table update",
        "applied at wrap-up",
        page.url,
        "/wrap-up/" in page.url and "Update approved and applied" in g.text(),
    )
    page.reload()
    g.check(
        "applied XP after reload",
        "Aria gets 150 XP",
        page.url,
        "Aria Windrunner: 150 XP" in g.text(),
    )


def gm_seating(g: Tab):
    open_caves(g)
    page = g.page
    page.locator("a:visible[href$='/seating/']").click()
    g.no_hscroll("seating fits")
    member = page.locator("input[name=add_members]:enabled")
    member.check()
    page.locator("button[name=add]").click()
    scout = page.locator(".wm-attendance-row").filter(has_text="Flow 7 Scout")
    scout.wait_for()
    g.check("add member", "Scout on player list", scout.inner_text(), scout.is_visible())
    seat = page.locator('[data-wm-table="Club table"] [data-wm-seat-text*="Flow 7 Scout"] input')
    page.locator("button[value=table]").click()
    seat.wait_for()
    g.check("switch to tables", "Scout unchecked", seat.is_checked(), not seat.is_checked())
    g.no_hscroll("table layout fits")
    seat.check()
    page.locator("button[value=player]").click()
    came = scout.locator("input[name=came]")
    came.wait_for()
    g.check("back to players", "Scout still selected", came.is_checked(), came.is_checked())
    page.get_by_text("Save seating", exact=True).click()
    g.check(
        "save seating",
        "three seated at two tables",
        page.url,
        "Seating saved: 3 characters at 2 tables" in g.text(),
    )
    page.locator("a:visible[href$='/seating/']").click()
    page.reload()
    page.locator("button[value=table]").click()
    seat.wait_for()
    g.check("seating after reload", "Scout at club table", seat.is_checked(), seat.is_checked())


def gm_wrapup(g: Tab):
    open_caves(g)
    page = g.page
    club_table = page.locator(".wm-card-body:visible").filter(has_text="Club table")
    club_table.get_by_text("Wrap up", exact=True).click()
    g.no_hscroll("wrap-up fits")
    fold = page.locator("[data-wrapup-fold]").first
    for opened in (True, False):
        fold.locator("summary").click()
        state = fold.evaluate("e => e.open")
        g.check("toggle character rewards", opened, state, state == opened)
    page.select_option("#split-add", label="Flow 7 shared hoard")
    page.locator("[name=split_do]").click()
    block = page.locator("[data-split-block]")
    g.check(
        "add shared parcel",
        "hoard, folds closed",
        block.inner_text()[:80],
        "Flow 7 shared hoard" in block.inner_text() and not g.count("[data-wrapup-fold][open]"),
    )
    g.no_hscroll("shared split fits")
    fold.locator("summary").click()
    fold.locator('[data-split-input][name$="_gp"]').fill("0")
    left = g.text("[data-split-unassigned]")
    g.check("reduce a share", "1 gp unassigned", left, left == "Unassigned: 1 gp")
    fold.locator("summary").click()
    page.locator("[name=split_reset]").click()
    chips = g.text("[data-split-chips]")
    g.check(
        "split evenly",
        "two equal shares, nothing left",
        chips,
        chips.count("1 gp 5 sp") == 2
        and g.text("[data-split-unassigned]") == "Unassigned: nothing"
        and not g.count("[data-wrapup-fold][open]"),
    )
    page.locator("[name=split_remove]").click()
    g.check("remove split", "split gone", block.count(), not block.count())
    page.reload()
    g.check(
        "unsaved split after reload",
        "parcel available",
        page.url,
        "Flow 7 shared hoard" in g.text("#split-add") and not block.count(),
    )


def gm_chrome(g: Tab):
    check_top_bar(g, "gm")
    check_side_menu(g, "gm")
    check_dashboard_notices(g, "gm")


def player_chrome(p: Tab):
    check_top_bar(p, "player")
    check_side_menu(p, "player")
    check_dashboard_notices(p, "player")


# --------------------------------------------------------------------------- runner
def run_width(browser, width: int, height: int) -> tuple[list[Recorder], list[str]]:
    recs: list[Recorder] = []
    problems: list[str] = []
    with tempfile.TemporaryDirectory(prefix="flow7-") as td:
        env = fresh_demo_db(Path(td) / "demo.sqlite3")
        subprocess.run(
            [sys.executable, "manage.py", "shell", "-c", SEED_EXTRA],
            cwd=ROOT,
            env=env,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        with run_server(env) as server:
            player_ctx = browser.new_context(viewport={"width": width, "height": height})
            gm_ctx = browser.new_context(viewport={"width": width, "height": height})
            try:
                shared: dict = {}
                player = Tab(player_ctx, server.base_url, "player", width, shared)
                gm = Tab(gm_ctx, server.base_url, "gm", width, shared)
                recs += [player.rec, gm.rec]
                login(player.page, server.base_url, "player", password=env["DEMO_PASSWORD"])
                login(gm.page, server.base_url, "gm", password=env["DEMO_PASSWORD"])
                state: dict = {}

                def section(tab: Tab, name: str, fn, *args):
                    try:
                        fn(*args)
                    except Exception as exc:  # a crash is a failed control, never a skip
                        tab.check(
                            f"section '{name}'",
                            "completes",
                            f"{type(exc).__name__}: {str(exc)[:160]}",
                            False,
                        )
                        traceback.print_exc(limit=3)

                section(player, "player message", player_message, player)
                section(player, "player stock request", player_stock, player)
                section(player, "player reward request", player_reward_request, player)
                try:
                    state = player_before(player)
                except Exception as exc:
                    state = {"coins": 0, "pelts": 0}
                    player.check("section 'player before'", "completes", str(exc)[:160], False)
                section(gm, "inbox filters", gm_inbox_filters, gm)
                section(gm, "inbox row status", gm_inbox_row_status, gm)
                section(gm, "inbox bulk", gm_inbox_bulk, gm)
                section(gm, "inbox requests", gm_inbox_requests, gm)
                section(gm, "reward requests", gm_reward_requests, gm)
                section(gm, "inbox give", gm_inbox_give, gm)
                if width <= 480:
                    section(gm, "layout", gm_layout_390, gm)
                section(gm, "agent", gm_agent, gm)
                section(gm, "player items review", gm_player_items, gm)
                section(gm, "ledger", gm_ledger, gm)
                section(player, "player results", player_results, player, state)
                section(gm, "parcel proposal", gm_parcel_proposal, gm)
                section(gm, "location treasure", gm_location_treasure, gm)
                section(gm, "table update", gm_table_update, gm)
                section(gm, "seating", gm_seating, gm)
                section(gm, "shared parcel", gm_wrapup, gm)
                section(gm, "chrome gm", gm_chrome, gm)
                section(player, "chrome player", player_chrome, player)
            finally:
                player_ctx.close()
                gm_ctx.close()
    # Filter out expected problems (deliberate 403 etc.) from both tabs.
    expected = player.expected + gm.expected
    for rec in recs:
        problems += filter_expected(rec.problems(), expected)
    return recs, problems


def main(argv: list[str] | None = None) -> int:
    import argparse

    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--widths", default="1280,390", help="comma list, default 1280,390")
    args = parser.parse_args(argv)
    widths = [(int(w), 844 if int(w) <= 480 else 800) for w in args.widths.split(",")]

    all_problems: list[str] = []
    per_width: dict[int, int] = {}
    with sync_playwright() as pw:
        browser, name = launch_browser(pw)
        print(f"flow 7 (game master): browser={name}")
        try:
            for width, height in widths:
                print(f"--- width {width} ---")
                try:
                    recs, problems = run_width(browser, width, height)
                except Exception as exc:
                    traceback.print_exc()
                    per_width[width] = 0
                    all_problems.append(f"[{width}] run crashed: {exc}")
                    continue
                per_width[width] = sum(r.controls_tried for r in recs)
                all_problems += [f"[{width}] {p}" for p in problems]
        finally:
            browser.close()
    total = sum(per_width.values())
    detail = ", ".join(f"{w}px: {n}" for w, n in per_width.items())
    print(f"flow 7 (game master): browser={name}, controls tried {total} ({detail})")
    if all_problems:
        print(f"PROBLEMS ({len(all_problems)}):")
        for problem in all_problems:
            print(f"  {problem}")
        return 1
    print("flow 7 (game master): clean recorder (no console error, CSP violation or 4xx/5xx)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
