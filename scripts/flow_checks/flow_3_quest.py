"""Flow 3: quest flow check.

As a player (alice): open the quest list, open a quest, turn it in, then reload
and check the reward in coins, items and the quest achievement. Do the GM
half (quests, rumours, goals) as the GM.

Runs at 1280 and 390 wide. Each width gets its own fresh seeded demo database
and server, because a turn-in changes state. Firefox is used if it launches,
else Chromium; the browser name is printed.

Every control is used with a real click and logged through ``Recorder.check``
with the visible result and the HTTP status read from the response. Rewards are
checked against a baseline read from the character sheet before the turn-in:

* Pelts for the Tanner: 3 Wolf pelts are handed in, +1000 cp and 1 Healing
  potion are paid.
* Maps for the Cartographer: 10 Parchment are handed in (25 -> 15), +500 cp.
* Torches for the Watch: 4 Torches are handed in, +300 cp.

The dashboard to-do row "Turn in 1 quest" opens the turn-in modal only while
exactly one quest is ready. So the seed holds Maps (it needs 30 sheets) and
Torches (it needs 40 torches) back. Right after the modal turn-in,
``RELEASE_EXTRAS`` sets Maps back to 10 sheets and Torches back to 4 torches.
Then two quests are ready, so
"Turn in all" can be clicked for real instead of merely observed.

Coins are stored in copper (1 gp = 100 cp); the board and the sheet show
1000 cp as "10 gp".

Run: ``python scripts/flow_checks/flow_3_quest.py`` (exit 0 clean, 1 on problems).
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402

import scripts.flow_check_lib as lib  # noqa: E402
from scripts.flow_check_lib import (  # noqa: E402
    first_int,
    parse_coins,
    short_units,
    wait_until,
)

FLOW = "flow_3_quest"
BOARD_PATH = "/c/demo/quests/"
SHEET_PATH_RE = re.compile(r"/c/demo/characters/\d+/$")
SHOP_PATH_RE = re.compile(r"/c/demo/shops/")
RUMOURS_PATH = "/c/demo/sessions/rumours/"
GOALS_PATH = "/c/demo/goals/"
GOAL_PATH_RE = re.compile(r"/c/demo/goals/\d+/$")

PELTS = "Pelts for the Tanner"
MAPS = "Maps for the Cartographer"
PACK = "Pack for the Quartermaster"
TORCHES = "Torches for the Watch"
OLD = "Old Notice"
RUMOUR_TEXT = "Flow check rumour: fresh maps wanted by the cartographer."
GOAL_NAME = "Flow check goal"

TORCH_QTY = 4

# Quest requirement quantities seeded by SEED_EXTRAS (mirrors the SQL it runs).
NEED_PELTS = 3
NEED_MAPS = 10
MAPS_HELD = 30
NEED_TORCHES = 4
TORCHES_HELD = 40
NEED_PACK = 99

# Extra rows added to the fresh demo database so every board control exists:
# a pack-paying quest no one can complete (the "Preview contents" toggle and a
# not-ready notice), an ended quest (the "Taken down" toggle, alongside the one
# seed_demo seeds), Maps and Torches requirements raised (so both are held back
# until RELEASE_EXTRAS), a rumour linked to the Maps quest, and an open club goal with a coin and a
# parchment need. None of this touches Aria's starting coins.
SEED_EXTRAS = """
from datetime import timedelta
from django.utils import timezone
from accounts.models import Club, User
from player_characters.models import Character
from items.models import Item
from ledger.services import Line, record
from play_sessions.models import Rumour
from quests.models import Quest, QuestRequirement, QuestReward
from goals.models import ClubGoal, GoalItemNeed

club = Club.objects.get(slug="demo")
gm = User.objects.get(email="gm@example.com")
aria = Character.objects.get(club=club, name="Aria Windrunner")
today = timezone.localdate()
pelt = Item.objects.get(club=club, name="Wolf pelt")

pack = Quest.objects.create(
    club=club,
    name="Pack for the Quartermaster",
    description="The quartermaster pays in packs.",
    start_date=today - timedelta(days=1),
)
QuestRequirement.objects.create(quest=pack, item=pelt, quantity=99)
pack_item = (
    Item.objects.filter(club=club, is_container=True, slots__isnull=False)
    .distinct()
    .order_by("name")
    .first()
)
QuestReward.objects.create(quest=pack, item=pack_item, quantity=1, coins=0)

old = Quest.objects.create(
    club=club,
    name="Old Notice",
    description="This notice is past its end date.",
    start_date=today - timedelta(days=30),
    end_date=today - timedelta(days=1),
)
QuestReward.objects.create(quest=old, item=None, coins=100, quantity=0)

maps = Quest.objects.get(club=club, name="Maps for the Cartographer")
QuestRequirement.objects.filter(quest=maps).update(quantity=30)
QuestRequirement.objects.filter(quest__club=club, quest__name="Torches for the Watch").update(
    quantity=40
)
Rumour.objects.create(
    club=club, text="Flow check rumour: fresh maps wanted by the cartographer.",
    quest=maps, created_by=gm,
)

parchment = Item.objects.get(club=club, name="Parchment")
goal = ClubGoal.objects.create(
    club=club,
    name="Flow check goal",
    description="Flow check goal.",
    coins_needed=100,
)
GoalItemNeed.objects.create(goal=goal, item=parchment, quantity=2)
print(pack_item.name, old.name, goal.name)
"""

# Run after the Pelts turn-in: Maps needs 10 sheets and Torches 4 torches again,
# so Maps and Torches are both ready (Aria has 25 sheets and 5 torches).
RELEASE_EXTRAS = """
from accounts.models import Club
from quests.models import QuestRequirement

club = Club.objects.get(slug="demo")
QuestRequirement.objects.filter(
    quest__club=club, quest__name="Maps for the Cartographer"
).update(quantity=10)
QuestRequirement.objects.filter(
    quest__club=club, quest__name="Torches for the Watch"
).update(quantity=4)
"""

SHEET_JS = """() => {
  const rows = [...document.querySelectorAll('tr[data-inv-group]')]
    .filter(tr => tr.querySelector('.wm-sheet-item-name'))
    .map(tr => {
      const name = tr.querySelector('.wm-sheet-item-name').cloneNode(true);
      name.querySelectorAll('.wm-item-symbol, .wm-item-info, .wm-sheet-note, .wm-fav-mark')
        .forEach(e => e.remove());
      const qty = tr.querySelector('td.wm-col-qty');
      return {name: name.textContent.trim(), qty: qty ? qty.textContent.trim() : null,
              group: tr.dataset.invGroup};
    });
  const coins = [...document.querySelectorAll('.wm-sheet-coins-total .coin')]
    .map(e => e.textContent.trim());
  return {rows, coins};
}"""


def parse_inv_qty(text: str | None) -> int | None:
    """Owned count from a Qty cell: "5 sheets", "×2 (1 available)", "3 of 10 sheets" -> 10."""
    text = re.sub(r"\(.*?\)", "", text or "")
    of = re.search(r"\bof\s*\D*?(\d[\d,]*)", text)
    return first_int(of.group(1)) if of else first_int(text)


def coin_texts_equal(a: str | None, b: str | None) -> bool:
    """True if two coin texts (for example "5 gp" and "500 cp") denote the same copper total."""
    if a is None or b is None:
        return a is None and b is None
    return parse_coins([a]) == parse_coins([b])


def notice_have_text(shown: int, need: int, have: int, unit_name: str, short: bool) -> str:
    """The text the board renders for one progress row (mirrors _notice.html)."""
    parts = [f"{shown} of {need}"]
    if unit_name:
        parts[0] += f" {unit_name}" if need == 1 else f" {unit_name}s"
    if have > need:
        parts.append(f"(you have {have})")
    if not short:
        parts.append("Enough")
    return " ".join(parts)


def fanfare_title(quest_names: list[str]) -> str:
    """The fanfare heading for a single or a multi-quest celebration."""
    if len(quest_names) == 1:
        return f"Quest complete: {quest_names[0]}"
    return f"{len(quest_names)} quests complete"


class Walker:
    """One browser context at one width, logging every control through a Recorder."""

    def __init__(self, browser, base_url: str, width: int, height: int) -> None:
        self.base_url = base_url
        self.width = width
        self.ctx = browser.new_context(viewport={"width": width, "height": height})
        self.page = self.ctx.new_page()
        self.page.set_default_timeout(8000)
        self.rec = lib.Recorder()
        self.rec.attach(self.page)
        # Highest quantity seen per item on any sheet read: proves a row that is
        # absent later was present before.
        self.seen_max: dict[str, int] = {}
        # Environment of the demo server's database; set by run_width.
        self.env: dict[str, str] = {}

    # -- logging ---------------------------------------------------------

    def ck(self, control: str, expected, actual, ok) -> bool:
        self.rec.check(FLOW, self.page.url, f"{control} @{self.width}", expected, actual, bool(ok))
        return bool(ok)

    def section(self, name: str, fn) -> None:
        """Run one section. A crash is recorded as a failed check, not hidden."""
        try:
            fn()
        except Exception as exc:
            self.ck(f"section {name}", "completes", f"{type(exc).__name__}: {exc}"[:300], False)

    # -- navigation ------------------------------------------------------

    def goto(self, path: str, control: str) -> bool:
        resp = self.page.goto(f"{self.base_url}{path}", wait_until="networkidle")
        status = resp.status if resp else None
        return self.ck(control, "2xx/3xx", status, status is not None and 200 <= status < 400)

    def click_nav(self, locator, control: str, expect_path=None) -> bool:
        """Click a link or submit that navigates. Check status and (optionally) the path."""
        with self.page.expect_navigation(wait_until="networkidle") as info:
            locator.click()
        resp = info.value
        status = resp.status if resp else None
        path = self.page.evaluate("location.pathname")
        ok = status is not None and 200 <= status < 400
        if expect_path is not None:
            ok = ok and (
                bool(expect_path.search(path))
                if hasattr(expect_path, "search")
                else path == expect_path
            )
        return self.ck(
            control,
            f"2xx/3xx at {getattr(expect_path, 'pattern', expect_path)}",
            f"{status} {path}",
            ok,
        )

    def menu_open(self) -> bool:
        return bool(self.page.locator("#site-menu.show").count())

    def open_menu(self, control: str) -> bool:
        self.page.locator("a.wm-hamburger").click()
        shown = wait_until(lambda: self.page.locator("#site-menu.show").is_visible())
        return self.ck(control, "side menu visible", "visible" if shown else "hidden", shown)

    def close_menu(self, control: str) -> bool:
        self.page.locator("#site-menu .btn-close").click()
        gone = wait_until(lambda: self.page.locator("#site-menu.show").count() == 0)
        return self.ck(control, "side menu closed", "closed" if gone else "still open", gone)

    def nav_to(self, label: str, expect_path, menu_label: str | None = None) -> bool:
        """Go to a top-level page with the header shortcut, else through the side menu."""
        link = self.page.locator(f'.wm-shortcuts a.wm-shortcut[aria-label="{label}"]')
        if link.count() and link.first.is_visible():
            return self.click_nav(link.first, f'header nav link "{label}"', expect_path)
        menu_label = menu_label or label
        self.open_menu(f'hamburger opens menu for "{menu_label}"')
        return self.click_nav(
            self.page.locator(f'#site-menu a:text-is("{menu_label}")').first,
            f'side menu link "{menu_label}"',
            expect_path,
        )

    # -- reading ---------------------------------------------------------

    def open_overview_tab(self) -> None:
        """Show the first sheet tab. A reload on ?tab=inventory leaves it as an unloaded panel."""
        page = self.page
        if page.locator(".wm-sheet-coins-total .coin").count() == 0:
            first = page.locator("[data-wm-tabs] [role=tab]").first
            if first.count():
                first.click()
                wait_until(lambda: page.locator(".wm-sheet-coins-total .coin").count() > 0, 10)

    def open_inventory_tab(self) -> bool:
        """Show the sheet Inventory tab (its rows load on demand) and wait for its rows."""
        page = self.page
        panel = page.locator("#sheet-tab-inventory-panel")
        if panel.count() == 0 or panel.first.is_hidden():
            tab = page.locator("#sheet-tab-inventory")
            if tab.count() == 0:
                return False
            tab.first.click()
        return wait_until(
            lambda: (
                page.locator("#sheet-tab-inventory-panel:not([hidden]):not([aria-busy])").count()
                > 0
                and page.locator("#sheet-inventory").count() > 0
            ),
            10,
        )

    def read_sheet(self) -> dict:
        page = self.page
        self.open_overview_tab()
        self.open_inventory_tab()
        data = page.evaluate(SHEET_JS)
        items: dict[str, int | None] = {}
        for row in data["rows"]:
            qty = parse_inv_qty(row["qty"])
            name = row["name"]
            if row["group"] == "junk" and name in items:
                continue  # a junk row repeats an item already counted in its own group
            if name in items and items[name] is not None and qty is not None:
                items[name] += qty
            else:
                items[name] = qty
        for name, qty in items.items():
            if qty is not None:
                self.seen_max[name] = max(self.seen_max.get(name, 0), qty)
        return {"cp": parse_coins(data["coins"]), "coins_text": data["coins"], "items": items}

    def notice(self, title: str):
        return self.page.locator("article.wm-notice").filter(
            has=self.page.get_by_role("link", name=title, exact=True)
        )

    def toast_text(self) -> str:
        found = wait_until(lambda: self.page.locator(".wm-toast .wm-toast-message").count() > 0, 8)
        if not found:
            return ""
        return self.page.locator(".wm-toast .wm-toast-message").first.inner_text().strip()

    def achievement_count(self, title: str) -> int:
        self.page.locator("#sheet-tab-journal").click()
        journal = self.page.locator("#sheet-tab-journal-panel")
        journal.get_by_role("heading", name="Achievements", exact=True).wait_for()
        # The next unearned achievement also appears in the ledger.
        earned = journal.locator(".wm-sheet-ledger li").filter(
            has_not=self.page.get_by_text("Next", exact=True)
        )
        return earned.get_by_text(title, exact=True).count()


# ---------------------------------------------------------------------------
# sections
# ---------------------------------------------------------------------------


def check_sheet_baseline(w: Walker) -> dict:
    ok = w.nav_to("Character", SHEET_PATH_RE, "My character")
    sheet = w.read_sheet()
    items = sheet["items"]
    w.ck(
        "baseline: Aria's coins, pelts, potions, parchment, torches read from the sheet",
        "coins>0, Wolf pelt=3, Healing potion=2, Parchment=25, torches=5",
        f"{sheet['coins_text']} pelts={items.get('Wolf pelt')} "
        f"potions={items.get('Healing potion')} parchment={items.get('Parchment')} "
        f"torches={items.get('Torch')}",
        ok
        and sheet["cp"] is not None
        and items.get("Wolf pelt") == 3
        and items.get("Healing potion") == 2
        and items.get("Parchment") == 25
        and items.get("Torch") == 5,
    )
    count = w.achievement_count("First quest")
    w.ck(
        "baseline: no quest achievement yet",
        "'First quest' absent",
        f"count={count}",
        count == 0,
    )
    return sheet


def check_board(w: Walker) -> dict:
    """Use every control on the quest list. Returns the reward coin text shown for Pelts."""
    page = w.page
    w.nav_to("Quests", BOARD_PATH)
    page.get_by_role("heading", name="Quests", exact=True).first.wait_for()
    w.ck(
        "board heading",
        "Quests",
        page.locator("h1").first.inner_text().strip(),
        "Quests" in page.locator("h1").first.inner_text(),
    )

    # "Back to Town" header link: leaves for the town street, then come back.
    back = page.locator("a.wm-back-link").filter(has_text="Back to Town").first
    w.ck("'Back to Town' header link present", "1", back.count(), back.count() == 1)
    if back.count():
        w.click_nav(back, "'Back to Town' header link", SHOP_PATH_RE)
        w.goto(BOARD_PATH, "return to quest board")

    pelts, maps, pack = w.notice(PELTS), w.notice(MAPS), w.notice(PACK)
    progress = {
        PELTS: {
            "bar": ("3", "3"),
            "ready": True,
            "have": 3,
            "need": 3,
            "unit": "",
        },
        MAPS: {
            "bar": ("25", "30"),
            "ready": False,
            "have": 25,
            "need": 30,
            "unit": "sheet",
        },
        PACK: {
            "bar": ("3", "99"),
            "ready": False,
            "have": 3,
            "need": 99,
            "unit": "",
        },
    }
    for title, notice in ((PELTS, pelts), (MAPS, maps), (PACK, pack)):
        info = progress[title]
        have = " ".join(notice.locator(".wm-notice-have").first.text_content().split())
        bar = notice.locator("progress.wm-notice-bar").first
        got_bar = (bar.get_attribute("value"), bar.get_attribute("max"))
        shown = min(info["have"], info["need"])
        short = info["have"] < info["need"]
        expected_text = notice_have_text(shown, info["need"], info["have"], info["unit"], short)
        stamps = notice.locator(".wm-stamp--ready").count()
        button = notice.locator(".wm-notice-turnin button")
        w.ck(
            f"progress bar: {title}",
            f"{expected_text}, value/max {info['bar']}",
            f"{have}, bar {got_bar}",
            have == expected_text and got_bar == info["bar"],
        )
        w.ck(
            f"'Ready to turn in' stamp: {title}",
            "present" if info["ready"] else "absent",
            stamps,
            (stamps == 1) == info["ready"],
        )
        w.ck(
            f"turn-in button: {title}",
            f"present, enabled={info['ready']}",
            f"count={button.count()} enabled={button.is_enabled() if button.count() else None}",
            button.count() == (1 if info["ready"] else 0)
            and (not info["ready"] or button.is_enabled()),
        )

    reward_coin = short_units(pelts.locator("dd .coin").first.inner_text()).strip()
    reward_dd = pelts.locator("dl dd").first.inner_text()
    w.ck(
        f"reward text: {PELTS}",
        "1000 cp shown as coins plus Healing potion",
        f"{reward_dd!r} ({parse_coins([reward_coin])} cp)",
        parse_coins([reward_coin]) == 1000 and "Healing potion" in reward_dd,
    )
    maps_coin = short_units(maps.locator("dd .coin").first.inner_text()).strip()
    w.ck(
        f"reward text: {MAPS}",
        "500 cp",
        f"{maps_coin} ({parse_coins([maps_coin])} cp)",
        parse_coins([maps_coin]) == 500,
    )
    torch_coin = pack.locator("dd .coin").first
    w.ck(
        f"reward text: {PACK}",
        "no coins",
        torch_coin.count(),
        torch_coin.count() == 0,
    )

    # "Taken down" <details>: seed_demo ends "Rats in the Cellar" and SEED_EXTRAS
    # ends "Old Notice", so the group holds two or more notices.
    taken = page.locator("details.wm-taken-down")
    summary = taken.locator("> summary")
    w.ck(
        "'Taken down' present with the ended notices",
        "1 group, 2 or more notices",
        f"{taken.count()} group(s)",
        taken.count() == 1,
    )
    if taken.count():
        summary_text = summary.inner_text().strip()
        w.ck(
            "'Taken down' summary counts the ended notices",
            "Taken down (2 or more)",
            summary_text,
            summary_text.startswith("Taken down (") and summary_text.endswith(")"),
        )
        w.ck(
            "'Taken down' starts closed",
            "closed",
            taken.evaluate("el => el.open"),
            not taken.evaluate("el => el.open"),
        )
        summary.click()
        opened = wait_until(lambda: taken.evaluate("el => el.open"))
        shown = page.locator("details.wm-taken-down article.wm-notice")
        old_shows = shown.filter(has_text=OLD).count()
        ended_text = " ".join(shown.all_inner_texts())
        w.ck(
            "'Taken down' click opens",
            "open, shows Old Notice + Ended label",
            f"open={bool(opened)} notices={shown.count()}",
            opened and shown.count() >= 2 and old_shows >= 1 and "Ended" in ended_text,
        )
        summary.click()
        closed = wait_until(lambda: not taken.evaluate("el => el.open"))
        w.ck("'Taken down' click closes", "closed", "closed" if closed else "open", closed)

    # "Preview contents" <details> on the container reward.
    preview = pack.locator("details.wm-loot-stock-preview")
    psummary = preview.locator("> summary")
    w.ck(
        "'Preview contents' present on the pack reward", "1", preview.count(), preview.count() == 1
    )
    if preview.count():
        psummary.click()
        opened = wait_until(lambda: preview.evaluate("el => el.open"))
        rows_visible = preview.locator(".wm-loot-row, li, tr").first
        text = preview.inner_text().replace("\n", " ")[:80]
        w.ck(
            "'Preview contents' click opens",
            "open and rows visible",
            f"open={bool(opened)} {text!r}",
            opened and rows_visible.is_visible() and len(text) > len("Preview contents"),
        )
        psummary.click()
        closed = wait_until(lambda: not preview.evaluate("el => el.open"))
        w.ck("'Preview contents' click closes", "closed", "closed" if closed else "open", closed)

    # Quest title links: open each live quest, use "Back to Town", come back.
    for title in (MAPS, PACK):
        w.click_nav(
            w.notice(title).get_by_role("link", name=title, exact=True),
            f"title link: {title}",
            re.compile(r"/c/demo/quests/\d+/$"),
        )
        h1 = page.locator("h1").first.inner_text().strip()
        w.ck(f"detail heading: {title}", title, h1, h1 == title)
        if title == MAPS:
            counts = page.locator("#turn-in tbody tr").first.locator("td.num").all_inner_texts()
            expected = ["30 sheets", "25 sheets"]
            w.ck("Maps turn-in card needs and holdings", expected, counts, counts == expected)
        w.click_nav(
            page.locator("a.wm-back-link").filter(has_text="Back to Town").first,
            f"'Back to Town' from {title}",
            SHOP_PATH_RE,
        )
        w.goto(BOARD_PATH, "return to quest board")
        w.ck(
            f"board after back: {title}",
            "board heading",
            page.locator("h1").first.inner_text().strip(),
            page.locator("h1").first.inner_text().strip() == "Quests",
        )

    # "Turn in all ready quests (N)": only while two or more are ready. Only Pelts is.
    turn_in_all = page.locator(".wm-board-turnin-all button")
    w.ck(
        "'Turn in all ready quests' button absent while only Pelts is ready",
        "absent",
        turn_in_all.count(),
        turn_in_all.count() == 0,
    )
    return {PELTS: reward_coin, MAPS: maps_coin}


def check_pack_detail(w: Walker) -> None:
    """The quest Aria cannot do: pack detail shows a disabled button with a reason."""
    page = w.page
    w.click_nav(
        w.notice(PACK).get_by_role("link", name=PACK, exact=True),
        f"title link: {PACK}",
        re.compile(r"/c/demo/quests/\d+/$"),
    )
    button = page.locator("#turn-in form button[type=submit]")
    reason = (
        page.locator("#turn-in-reason").inner_text().strip()
        if page.locator("#turn-in-reason").count()
        else ""
    )
    w.ck(
        f"turn-in blocked with reason: {PACK}",
        "disabled + 'Missing 96 × Wolf pelt.'",
        f"disabled={button.is_disabled()} {reason!r}",
        button.is_disabled() and reason == "Missing 96 × Wolf pelt.",
    )
    rows = page.locator("#turn-in .wm-reward-list")
    w.ck(
        f"reward preview on detail: {PACK}",
        "reward rows visible",
        rows.inner_text().replace("\n", " ")[:80],
        rows.is_visible() and len(rows.inner_text()) > 10,
    )
    w.click_nav(
        page.locator("a.wm-back-link").filter(has_text="Back to Town").first,
        f"'Back to Town' from {PACK}",
        SHOP_PATH_RE,
    )
    w.goto(BOARD_PATH, "return to quest board")


def check_pelts_detail(w: Walker) -> None:
    """Detail page before the turn-in: back link, table, rewards, info popup, button."""
    page = w.page
    w.click_nav(
        w.notice(PELTS).get_by_role("link", name=PELTS, exact=True),
        f"title link: {PELTS}",
        re.compile(r"/c/demo/quests/\d+/$"),
    )
    detail_path = page.evaluate("location.pathname")
    h1 = page.locator("h1").first.inner_text().strip()
    w.ck("detail heading", PELTS, h1, h1 == PELTS)
    w.click_nav(
        page.locator("a.wm-back-link").filter(has_text="Back to Town").first,
        "'Back to Town' link",
        SHOP_PATH_RE,
    )
    w.goto(detail_path, f"return to detail: {PELTS}")

    row = page.locator("#turn-in tbody tr").first
    cells = [c.inner_text().strip() for c in row.locator("td").all()]
    w.ck(
        "requirements table row",
        "Wolf pelt | 3 | 3 | OK",
        " | ".join(cells),
        len(cells) == 4
        and cells[0].endswith("Wolf pelt")
        and cells[1:3] == ["3", "3"]
        and cells[3] == "OK",
    )
    rewards = short_units(page.locator("#turn-in .wm-reward-list").inner_text()).replace("\n", " ")
    w.ck(
        "rewards list",
        "10 gp and 1 x Healing potion",
        rewards,
        "10 gp" in rewards and "Healing potion" in rewards,
    )

    # Item info link: a real click opens the app modal, Close dismisses it.
    page.locator("#turn-in a.wm-item-info").first.click()
    opened = wait_until(
        lambda: (
            page.locator("#app-modal.show").count() == 1
            and "Wolf pelt" in page.locator("#app-modal .modal-content").inner_text()
        )
    )
    w.ck(
        "item info link opens modal",
        "modal shows Wolf pelt",
        page.locator("#app-modal .modal-content").inner_text()[:40].replace("\n", " | "),
        opened,
    )
    page.locator("#app-modal .modal-content [data-bs-dismiss=modal]").last.click()
    closed = wait_until(lambda: page.locator("#app-modal.show").count() == 0)
    w.ck("item info modal Close button", "modal closed", "closed" if closed else "open", closed)

    button = page.locator("#turn-in form button[type=submit]")
    w.ck(
        "turn-in button state (Aria)",
        "enabled 'Turn in as Aria Windrunner'",
        f"enabled={button.is_enabled()} {button.inner_text().strip()!r}",
        button.is_enabled() and button.inner_text().strip() == "Turn in as Aria Windrunner",
    )


def switch_character(w: Walker, name: str) -> bool:
    page = w.page
    toggle = page.locator(".character-selector .dropdown-toggle")
    toggle.click()
    menu = page.locator(".character-selector .dropdown-menu")
    shown = wait_until(lambda: menu.is_visible())
    w.ck(
        f"character selector opens (to pick {name})",
        "menu visible with 2 characters",
        f"visible={bool(shown)} items={menu.locator('a[data-character-pk]').count()}",
        shown and menu.locator("a[data-character-pk]").count() == 2,
    )
    option = menu.locator("a[data-character-pk]").filter(has_text=name)
    option.hover()
    tip = wait_until(
        lambda: (
            page.locator(".tooltip.show .tooltip-inner").count()
            and "Loading" not in page.locator(".tooltip.show .tooltip-inner").first.inner_text()
        )
    )
    w.ck(
        f"character preview tooltip on {name}",
        "tooltip with details",
        page.locator(".tooltip.show .tooltip-inner").first.inner_text().replace("\n", " | ")[:70]
        if page.locator(".tooltip.show .tooltip-inner").count()
        else "none",
        tip,
    )
    return w.click_nav(option, f"character switch to {name}", page.evaluate("location.pathname"))


def check_wren(w: Walker) -> None:
    """Switch to Wren on the Pelts detail page: blocked with a reason; board shows no stamp.

    Wren has not claimed starting items, so the card shows a note, a "Claim your starting
    items" link and no turn-in button. Always switches back to Aria in a ``finally``.
    """
    page = w.page
    try:
        switch_character(w, "Wren")
        name = page.locator("#turn-in .wm-quest-turnin-name").inner_text().strip()
        button = page.locator("#turn-in form button[type=submit]")
        note = page.locator("#turn-in .wm-sheet-note").first
        note_text = note.inner_text().strip() if note.count() else ""
        blocked = button.count() == 0 or button.is_disabled()
        w.ck(
            "turn-in blocked for Wren",
            "Wren Thistledown, no enabled button, a note explaining why",
            f"{name!r} blocked={blocked} note={note_text!r}",
            name.startswith("Wren") and blocked and bool(note_text),
        )
        claim = page.locator("#turn-in a").filter(has_text="Claim your starting items")
        if claim.count():
            w.ck("claim starting items link", "1", claim.count(), claim.count() == 1)
        w.click_nav(
            page.locator("a.wm-back-link").filter(has_text="Back to Town").first,
            "'Back to Town' as Wren",
            SHOP_PATH_RE,
        )
        w.goto(BOARD_PATH, "quest board as Wren")
        stamps = w.notice(PELTS).locator(".wm-stamp--ready").count()
        have = w.notice(PELTS).locator(".wm-notice-have").first.inner_text().strip()
        w.ck(
            "board as Wren",
            "no stamp, 0 of 3",
            f"stamps={stamps} {have}",
            stamps == 0 and have == "0 of 3",
        )
    finally:
        switch_character(w, "Aria")
        w.goto(BOARD_PATH, "return to quest board as Aria")
        stamps = w.notice(PELTS).locator(".wm-stamp--ready").count()
        have = w.notice(PELTS).locator(".wm-notice-have").first.inner_text().strip()
        w.ck(
            "board as Aria again",
            "ready stamp, 3 of 3",
            f"stamps={stamps} {have}",
            stamps == 1 and have.startswith("3 of 3"),
        )


def check_header_controls(w: Walker) -> None:
    """Hamburger open and close, on a quest page."""
    page = w.page
    w.open_menu("hamburger (open)")
    links = page.locator("#site-menu a").all_inner_texts()
    w.ck(
        "side menu lists Quests and My character",
        "both links",
        [t.strip() for t in links if t.strip() in ("Quests", "My character")],
        any(t.strip() == "Quests" for t in links)
        and any(t.strip() == "My character" for t in links),
    )
    w.close_menu("side menu close button")


def check_celebration(
    w: Walker, title: str, quest_names: list[str], rows: list[str], *, sound_on: bool
) -> None:
    """Check the fanfare panel: heading, reveal rows, Replay, sound toggle."""
    page = w.page
    fan = page.locator("[data-fanfare]")
    w.ck(
        f"celebration shown: {title}",
        f"'{fanfare_title(quest_names)}'",
        fan.inner_text().replace("\n", " ")[:80] if fan.count() else "missing",
        fan.count() == 1 and fanfare_title(quest_names) in fan.inner_text(),
    )
    if not fan.count():
        return
    items = page.locator("[data-fanfare] .wm-reward-card")

    def rows_visible() -> bool:
        return items.count() > 0 and all(i.is_visible() for i in items.all())

    def row_labels() -> list[str]:
        names = page.locator("[data-fanfare] .wm-reward-card__name").all_inner_texts()
        coins = page.locator("[data-fanfare] [data-wm-coins-text]").all_inner_texts()
        return [n.strip() for n in names] + [c.strip().lstrip("+") for c in coins]

    revealed = wait_until(rows_visible, 10)
    w.ck(
        f"celebration reveals the reward rows: {title}",
        "reward rows visible within 10s",
        "visible" if revealed else "hidden (animation never settles)",
        revealed,
    )
    labels = row_labels()
    w.ck(f"celebration reward text: {title}", rows, labels, labels == rows)

    page.locator("[data-wm-fanfare-replay]").click()
    again = wait_until(rows_visible, 10)
    w.ck(
        "celebration Replay button",
        "reward rows visible again",
        "visible" if again else "hidden (animation never settles)",
        again,
    )

    sound = page.locator("[data-wm-fanfare-sound]")
    # Leave sound on for the next celebration, across the board reload.
    initial, toggled, preference = ("true", "false", "off") if sound_on else ("false", "true", "on")
    before = sound.get_attribute("aria-checked")
    sound.click()
    after = sound.get_attribute("aria-checked")
    stored = page.evaluate("localStorage.getItem('rewardSound')")
    w.ck(
        f"celebration sound toggle: {title}",
        f"{initial} -> {toggled} (stored {preference})",
        f"{before} -> {after} (stored {stored})",
        (before, after, stored) == (initial, toggled, preference),
    )


def release_held_quests(w: Walker) -> None:
    """Make Maps and Torches ready: Maps needs 10 sheets and Torches 4 torches again."""
    subprocess.run(
        [sys.executable, "manage.py", "shell", "-c", RELEASE_EXTRAS],
        cwd=ROOT,
        env=w.env,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    w.ck("held quests released", "Maps needs 10 sheets, Torches needs 4", "done", True)


def check_dashboard_modal(w: Walker, pelts_reward: str) -> int:
    """Open the quest turn-in modal from the dashboard to-do row "Turn in 1 quest".

    Tests every close path (Escape, header X, Cancel, backdrop), checks the
    modal shows the reward rows and a coin amount equal to the board amount,
    then turns in through the modal (single-quest celebration). Returns the
    copper gained for the sheet check that follows.
    """
    page = w.page
    gained = parse_coins([pelts_reward]) or 0
    mark = w.rec.mark()

    w.goto("/c/demo/", "club home")
    card = page.locator("#dashboard-card-ready")
    row = card.locator('a:has-text("Turn in 1 quest")')
    w.ck("dashboard 'Turn in 1 quest' row present", "1", row.count(), row.count() == 1)
    row_text = row.first.inner_text() if row.count() else ""
    w.ck(f"to-do row shows {PELTS}", PELTS, row_text, PELTS in row_text)
    href = (row.first.get_attribute("href") if row.count() else "") or ""
    hx_get = (row.first.get_attribute("hx-get") if row.count() else "") or ""
    quest_match = re.search(r"/c/demo/quests/(\d+)/$", href)
    w.ck("to-do row links to the quest page", "/c/demo/quests/<id>/", href, quest_match)
    w.ck(
        "to-do row opens the turn-in modal",
        "hx-get ends with quest_turnin/<id>/",
        hx_get,
        bool(quest_match) and hx_get.endswith(f"quest_turnin/{quest_match.group(1)}/"),
    )

    def open_modal() -> None:
        # Centre the row first: at phone width the fixed bottom bar can cover it.
        row.first.evaluate("el => el.scrollIntoView({block: 'center'})")
        page.wait_for_timeout(600)  # the page scrolls smoothly
        row.first.click(force=True)
        wait_until(lambda: page.locator("#app-modal.show").count() == 1)
        wait_until(
            lambda: page.locator("#app-modal .modal-content .modal-title").count() > 0,
            10,
        )

    def modal_closed() -> bool:
        return page.locator("#app-modal.show").count() == 0

    def closed_and_unlocked() -> bool:
        return modal_closed() and not body_scroll_locked(page)

    # Close paths: Escape, header X, Cancel, backdrop. Re-open after each.
    open_modal()
    page.keyboard.press("Escape")
    closed = wait_until(closed_and_unlocked, 10)
    w.ck(
        "modal closes with Escape",
        "closed, no scroll lock",
        "closed" if closed else "still open or locked",
        closed,
    )

    open_modal()
    page.locator("#app-modal .btn-close").first.click()
    closed = wait_until(closed_and_unlocked, 10)
    w.ck(
        "modal closes with header X",
        "closed, no scroll lock",
        "closed" if closed else "still open or locked",
        closed,
    )

    open_modal()
    page.locator("#app-modal button:has-text('Cancel')").first.click()
    closed = wait_until(closed_and_unlocked, 10)
    w.ck(
        "modal closes with Cancel",
        "closed, no scroll lock",
        "closed" if closed else "still open or locked",
        closed,
    )

    if w.width >= 576:
        open_modal()
        page.wait_for_timeout(350)
        size = page.evaluate("() => ({ w: window.innerWidth, h: window.innerHeight })")
        page.mouse.click(size["w"] * 0.08, size["h"] * 0.5)
        closed = wait_until(closed_and_unlocked, 10)
        w.ck(
            "modal closes on backdrop click",
            "closed",
            "closed" if closed else "still open or locked",
            closed,
        )
    else:
        w.ck(
            "modal closes on backdrop click",
            "skipped (fullscreen modal at this width)",
            "skipped",
            True,
        )

    # Leave the modal open for the content checks.
    open_modal()
    content = page.locator("#app-modal .modal-content")
    title = content.locator(".modal-title").first.inner_text().strip()
    w.ck(
        "modal title",
        f"Turn in: {PELTS}",
        title,
        title == f"Turn in: {PELTS}",
    )
    table = content.locator("table.wm-data-table")
    w.ck(
        "modal requirement table",
        "visible with Needed / Has / OK",
        table.is_visible(),
        table.is_visible(),
    )
    rewards = content.locator(".wm-reward-list")
    reward_text = short_units(rewards.inner_text()).replace("\n", " ").strip()
    w.ck(
        "modal reward rows",
        f"{pelts_reward} reward row",
        reward_text,
        pelts_reward in reward_text,
    )
    modal_coin = short_units(content.locator(".wm-reward-item .coin").first.inner_text()).strip()
    w.ck(
        "modal coin amount equals board amount",
        pelts_reward,
        modal_coin,
        coin_texts_equal(modal_coin, pelts_reward),
    )
    turnin_button = content.locator("button.btn-primary[type=submit]").first
    w.ck(
        "modal turn-in button",
        "enabled 'Turn in as Aria Windrunner'",
        f"enabled={turnin_button.is_enabled()} {turnin_button.inner_text().strip()!r}",
        turnin_button.is_enabled() and "Turn in as Aria Windrunner" in turnin_button.inner_text(),
    )

    # Turn in through the modal: POST to quests:turn_in, 204, redirect to board.
    quest_path = page.locator("#app-modal .modal-content form").first.get_attribute("action")
    w.ck(
        f"modal turn-in form action: {PELTS}",
        "quests:turn_in URL",
        quest_path,
        quest_path is not None and quest_path.endswith("/turn-in/"),
    )
    with page.expect_response(
        lambda r: r.request.method == "POST" and r.url.endswith(quest_path)
    ) as info:
        turnin_button.click()
    status = info.value.status
    w.ck(f"modal turn-in POST: {PELTS}", "2xx/3xx", status, 200 <= status < 400)
    landed = wait_until(lambda: page.evaluate("location.pathname") == BOARD_PATH, 15)
    page.wait_for_load_state("networkidle")
    w.ck(
        f"modal turn-in redirects to the board: {PELTS}",
        BOARD_PATH,
        page.evaluate("location.pathname"),
        landed,
    )
    expected_toast = (
        f"✦ Aria Windrunner completed {PELTS}! Reward: {pelts_reward}, 1 Healing potion"
    )
    toast = w.toast_text()
    w.ck(f"modal turn-in toast: {PELTS}", expected_toast, toast, toast == expected_toast)
    # Single-quest celebration on the board.
    check_celebration(w, PELTS, [PELTS], ["Healing potion", pelts_reward], sound_on=False)

    # Details: the quest page the row links to (a click on the row opens the modal).
    if quest_match:
        w.goto(href, "quest page from the to-do row")
        h1 = page.locator("h1").first.inner_text().strip()
        w.ck("to-do row 'Details' page heading", PELTS, h1, h1 == PELTS)

    # Release Maps and Torches, then the to-do row covers both and opens no modal.
    release_held_quests(w)
    w.goto("/c/demo/", "club home")
    page.wait_for_load_state("networkidle")
    row = page.locator('#dashboard-card-ready a:has-text("Turn in 2 quests")')
    w.ck("dashboard row reads 'Turn in 2 quests'", "1", row.count(), row.count() == 1)
    if row.count():
        href2 = row.first.get_attribute("href")
        w.ck("two-quest row links to the board", BOARD_PATH, href2, href2 == BOARD_PATH)
        w.ck(
            "two-quest row has no modal",
            "no hx-get",
            row.first.get_attribute("hx-get"),
            row.first.get_attribute("hx-get") is None,
        )
    # Back on the quest board for the follow-up sections.
    w.goto("/c/demo/quests/", "quest board")

    new_problems = w.rec.since(mark)
    w.ck(
        "modal section clean",
        "no console or http errors",
        "; ".join(new_problems) if new_problems else "none",
        not new_problems,
    )
    return gained


def check_board_after_pelts(w: Walker) -> None:
    pelts = w.notice(PELTS)
    have = pelts.locator(".wm-notice-have").first.inner_text().strip()
    bar = pelts.locator("progress.wm-notice-bar").first
    stamp = pelts.locator(".wm-stamp--ready").count()
    w.ck(
        "board after turn-in: Pelts",
        "0 of 3, bar 0/3, no stamp",
        f"{have}, bar {bar.get_attribute('value')}/{bar.get_attribute('max')}, stamps={stamp}",
        have == "0 of 3" and bar.get_attribute("value") == "0" and stamp == 0,
    )
    maps_have = " ".join(w.notice(MAPS).locator(".wm-notice-have").first.text_content().split())
    expected = notice_have_text(10, 10, 25, "sheet", short=False)
    w.ck("Maps progress after release", expected, maps_have, maps_have == expected)
    maps_stamp = w.notice(MAPS).locator(".wm-stamp--ready").count()
    w.ck("board after turn-in: Maps still ready", "ready stamp", maps_stamp, maps_stamp == 1)
    torch_stamp = w.notice(TORCHES).locator(".wm-stamp--ready").count()
    w.ck("board after turn-in: Torches still ready", "ready stamp", torch_stamp, torch_stamp == 1)


def check_pelts_detail_after(w: Walker) -> None:
    page = w.page
    w.click_nav(
        w.notice(PELTS).get_by_role("link", name=PELTS, exact=True),
        f"title link after turn-in: {PELTS}",
        re.compile(r"/c/demo/quests/\d+/$"),
    )
    row = page.locator("#turn-in tbody tr").first
    cells = [c.inner_text().strip().replace("\n", " ") for c in row.locator("td").all()]
    button = page.locator("#turn-in form button[type=submit]")
    reason = (
        page.locator("#turn-in-reason").inner_text().strip()
        if page.locator("#turn-in-reason").count()
        else ""
    )
    missing_class = "wm-quest-turnin-missing" in (row.get_attribute("class") or "")
    w.ck(
        "detail after turn-in: row says Wolf pelt missing",
        "Wolf pelt | 3 | 0 | Missing 3",
        " | ".join(cells),
        len(cells) == 4
        and cells[0].endswith("Wolf pelt")
        and cells[1:3] == ["3", "0"]
        and cells[3].startswith("Missing")
        and missing_class,
    )
    w.ck(
        "detail after turn-in: button disabled with reason",
        "disabled, 'Missing 3 × Wolf pelt.'",
        f"disabled={button.is_disabled()} {reason!r}",
        button.is_disabled() and reason == "Missing 3 × Wolf pelt.",
    )
    w.click_nav(
        page.locator("a.wm-back-link").filter(has_text="Back to Town").first,
        "'Back to Town' after turn-in",
        SHOP_PATH_RE,
    )
    w.goto(BOARD_PATH, "return to quest board")


def check_reload_and_sheet(
    w: Walker,
    before: dict,
    gained_cp: int,
    deltas: dict[str, tuple[int, str]],
    *,
    expected_sound: str,
) -> dict:
    """Reload the board (celebration gone), then read the sheet and compare with the baseline.

    ``deltas`` maps item name -> (expected_qty, why). An item row is allowed to be
    absent only when the expected quantity is 0 and the baseline had it.
    """
    page = w.page
    resp = page.reload(wait_until="networkidle")
    status = resp.status if resp else None
    w.ck("board reload", "2xx/3xx", status, status is not None and 200 <= status < 400)
    stored = page.evaluate("localStorage.getItem('rewardSound')")
    w.ck("sound after reload", expected_sound, stored, stored == expected_sound)
    fanfares = page.locator("[data-fanfare]").count()
    toasts = page.locator(".wm-toast").count()
    w.ck(
        "celebration gone after reload",
        "no fanfare, no toast",
        f"fanfare={fanfares} toast={toasts}",
        fanfares == 0 and toasts == 0,
    )

    ok_nav = w.nav_to("Character", SHEET_PATH_RE, "My character")
    after = w.read_sheet()
    exp_cp = before["cp"] + gained_cp
    w.ck(
        "coins after reload",
        f"{before['cp']} + {gained_cp} = {exp_cp} cp",
        f"{after['cp']} cp ({after['coins_text']})",
        ok_nav and after["cp"] == exp_cp,
    )
    count = w.achievement_count("First quest")
    w.ck(
        "achievement after first turn-in: 'First quest' once",
        "1",
        count,
        count == 1,
    )
    for name, (expected, _why) in deltas.items():
        got = after["items"].get(name)
        was = before["items"].get(name)
        if got is None and expected == 0 and w.seen_max.get(name, 0) > 0:
            w.ck(
                f"inventory after reload: {name}",
                f"0 (earlier sheet showed {w.seen_max[name]})",
                "row gone (0)",
                True,
            )
        else:
            w.ck(f"inventory after reload: {name}", f"{expected} (was {was})", got, got == expected)
    return after


def check_turn_in_all(w: Walker) -> int:
    """Click 'Turn in all ready quests' and check the multi-quest celebration.

    Returns the copper gained for the sheet check that follows.
    """
    page = w.page
    gained = parse_coins(["5 gp", "3 gp"]) or 800
    mark = w.rec.mark()

    button = page.locator(".wm-board-turnin-all button").first
    w.ck(
        "'Turn in all ready quests' clickable",
        "button shows 2 ready",
        button.inner_text().strip() if button.count() else "missing",
        button.count() == 1 and "Turn in all ready quests (2)" in button.inner_text(),
    )
    if not button.count() or "Turn in all ready quests (2)" not in button.inner_text():
        return 0
    # The board submits through HTMX and refreshes its contents in place.
    action = page.locator(".wm-board-turnin-all").evaluate("form => form.action")
    with page.expect_response(lambda r: r.request.method == "POST" and r.url == action) as info:
        button.click()
    status = info.value.status
    page.locator("[data-fanfare]").wait_for()
    path = page.evaluate("location.pathname")
    w.ck(
        "'Turn in all' POST updates the board",
        "2xx on the quest board",
        f"{status} {path}",
        200 <= status < 300 and path == BOARD_PATH,
    )
    expected_toast = "✦ Aria Windrunner turned in 2 quests."
    toast = w.toast_text()
    w.ck(
        "'Turn in all' toast",
        expected_toast,
        toast,
        expected_toast in toast,
    )
    check_celebration(w, "turn in all", [MAPS, TORCHES], ["8 gp"], sound_on=True)
    new_problems = w.rec.since(mark)
    w.ck(
        "turn in all section clean",
        "no console or http errors",
        "; ".join(new_problems) if new_problems else "none",
        not new_problems,
    )
    return gained


def check_achievement_notice(w: Walker) -> None:
    """The dashboard notices card shows the 'First quest' award, if it is new."""
    page = w.page
    w.goto("/c/demo/", "club home")
    page.wait_for_load_state("networkidle")
    notices = page.locator("#dashboard-card-notices")
    w.ck("dashboard notices card present", "1", notices.count(), notices.count() == 1)
    if notices.count():
        text = notices.inner_text().replace("\n", " ")
        w.ck(
            "dashboard notice: 'First quest' award",
            "Aria Windrunner earned an achievement: First quest.",
            text,
            "First quest" in text,
        )
    w.goto(BOARD_PATH, "return to quest board")


def check_rumour_board(w: Walker) -> None:
    """Player half of the rumour board: chase a rumour, open and close interest."""
    page = w.page
    w.goto(RUMOURS_PATH, "rumour board")
    page.get_by_role("heading", name="Rumor board", exact=True).first.wait_for()
    w.ck(
        "rumour board heading",
        "Rumor board",
        page.locator("h1").first.inner_text().strip(),
        "Rumor board" in page.locator("h1").first.inner_text(),
    )
    row = page.locator(".list-group-item").filter(has_text=RUMOUR_TEXT).first
    w.ck(
        "seeded rumour shows on the board",
        "1",
        row.count(),
        row.count() == 1,
    )
    if not row.count():
        return
    w.ck(
        "rumour links the Maps quest",
        "quest link present",
        row.locator("a[href*='/quests/']").count(),
        row.locator("a[href*='/quests/']").count() == 1,
    )

    # "I want to go there": toggle on, persists after reload.
    interest = row.locator("form button")
    w.ck(
        "interest button: 'I want to go there'",
        "aria-pressed=false",
        interest.get_attribute("aria-pressed"),
        interest.get_attribute("aria-pressed") == "false",
    )
    interest.click()
    pressed = wait_until(lambda: row.locator("form button").get_attribute("aria-pressed") == "true")
    label = row.locator("form button").inner_text().strip()
    w.ck(
        "interest button toggled on",
        "'You want to go there – undo', aria-pressed=true",
        f"{label!r} pressed={interest.get_attribute('aria-pressed')}",
        pressed and label == "You want to go there – undo",
    )
    resp = page.reload(wait_until="networkidle")
    status = resp.status if resp else None
    row = page.locator(".list-group-item").filter(has_text=RUMOUR_TEXT).first
    w.ck(
        "rumour board reload",
        "2xx/3xx",
        status,
        status is not None and 200 <= status < 400,
    )
    pressed = row.locator("form button").get_attribute("aria-pressed")
    label = row.locator("form button").inner_text().strip()
    w.ck(
        "interest persists after reload",
        "still 'You want to go there – undo', aria-pressed=true",
        f"{label!r} pressed={pressed}",
        pressed == "true" and label == "You want to go there – undo",
    )

    # Undo the interest; check it stays off after reload.
    row.locator("form button").click()
    pressed = wait_until(
        lambda: row.locator("form button").get_attribute("aria-pressed") == "false"
    )
    label = row.locator("form button").inner_text().strip()
    w.ck(
        "interest button toggled off",
        "'I want to go there', aria-pressed=false",
        f"{label!r} pressed={pressed}",
        pressed and label == "I want to go there",
    )
    page.reload(wait_until="networkidle")
    row = page.locator(".list-group-item").filter(has_text=RUMOUR_TEXT).first
    pressed = row.locator("form button").get_attribute("aria-pressed")
    label = row.locator("form button").inner_text().strip()
    w.ck(
        "interest stays off after reload",
        "'I want to go there', aria-pressed=false",
        f"{label!r} pressed={pressed}",
        pressed == "false" and label == "I want to go there",
    )

    # Click the quest link: lands on the Maps quest page.
    w.click_nav(
        row.locator("a[href*='/quests/']").first,
        "rumour quest link",
        re.compile(r"/c/demo/quests/\d+/$"),
    )
    w.ck(
        "rumour quest link lands on the quest page",
        MAPS,
        page.locator("h1").first.inner_text().strip(),
        page.locator("h1").first.inner_text().strip() == MAPS,
    )
    w.goto(BOARD_PATH, "return to quest board")


def check_goals_player(w: Walker, before: dict) -> dict:
    """Player half of club goals: list, page, give, reload, sheet."""
    page = w.page
    w.goto(GOALS_PATH, "club goals list")
    w.ck(
        "club goals heading",
        "Club goals",
        page.locator("h1").first.inner_text().strip(),
        page.locator("h1").first.inner_text().strip() == "Club goals",
    )
    goal_link = page.locator("a.wm-goal-row-name").filter(has_text=GOAL_NAME).first
    w.ck(f"goal link: {GOAL_NAME}", "1", goal_link.count(), goal_link.count() == 1)
    if not goal_link.count():
        return before
    w.click_nav(goal_link, f"goal name link: {GOAL_NAME}", GOAL_PATH_RE)
    w.ck(
        "goal page heading",
        GOAL_NAME,
        page.locator("h1").first.inner_text().strip(),
        page.locator("h1").first.inner_text().strip() == GOAL_NAME,
    )
    # Back link "Back to club goals".
    crumb = page.locator(".wm-back-link").filter(has_text="Back to club goals").first
    w.ck("back link: Back to club goals", "1", crumb.count(), crumb.count() == 1)
    if crumb.count():
        w.click_nav(crumb, "back link 'Back to club goals'", GOALS_PATH)
        w.click_nav(
            page.locator("a.wm-goal-row-name").filter(has_text=GOAL_NAME).first,
            f"goal name link again: {GOAL_NAME}",
            GOAL_PATH_RE,
        )

    page_path = page.evaluate("location.pathname")
    give = page.locator(".goal-give-form")
    w.ck("give form present", "1", give.count(), give.count() == 1)
    if not give.count():
        return before
    # Own baseline: the quests above changed the sheet since the caller read it.
    w.nav_to("Character", SHEET_PATH_RE, "My character")
    before = w.read_sheet()
    w.goto(page_path, "back to goal page")
    give = page.locator(".goal-give-form")
    # Give a small amount of coins and one parchment.
    coins_cp = give.locator('input[name="coins_cp"]').first  # cp subfield of the CoinsField
    parchment_qty = give.locator('input[name^="item_"]').first
    coins_cp.fill("50")
    parchment_qty.fill("1")
    action = give.evaluate("form => form.action")
    with page.expect_response(lambda r: r.request.method == "POST" and r.url == action) as info:
        give.locator("button.btn-primary:has-text('Give to this goal')").first.click()
    status = info.value.status
    path = page.evaluate("location.pathname")
    w.ck(
        f"give to goal: {GOAL_NAME}",
        "2xx on the goal page",
        f"{status} {path}",
        200 <= status < 300 and path == page_path,
    )
    # HTMX replaces the progress card. Check the new count before and after reload.
    need_row = page.locator(".wm-goal-need").filter(has_text="Parchment").first
    given = need_row.locator(".wm-goal-need-count")
    updated = wait_until(lambda: "1 of 2" in given.inner_text())
    w.ck("goal progress after gift", "1 of 2 parchment", given.inner_text(), updated)
    page.reload(wait_until="networkidle")
    saved = given.inner_text().strip()
    w.ck("goal progress after reload", "1 of 2 parchment", saved, "1 of 2" in saved)
    # Sheet: coins and parchment went down by the amount given.
    w.nav_to("Character", SHEET_PATH_RE, "My character")
    after_sheet = w.read_sheet()
    w.ck(
        "sheet coins after goal gift",
        f"{before['cp']} - 50 = {before['cp'] - 50} cp",
        f"{after_sheet['cp']} cp ({after_sheet['coins_text']})",
        after_sheet["cp"] == before["cp"] - 50,
    )
    w.ck(
        "sheet parchment after goal gift",
        f"{before['items'].get('Parchment', 0) - 1} (was {before['items'].get('Parchment')})",
        after_sheet["items"].get("Parchment"),
        after_sheet["items"].get("Parchment") == before["items"].get("Parchment", 0) - 1,
    )
    return after_sheet


def check_gm_quests(w: Walker, maps_reward: str = "5 gp") -> None:
    """Check the game master quest manage pages: list, new, edit, delete, coin field.

    Creates a quest with a 5 gp coin reward, verifies the coin amount round-trips
    to the player board as alice, then deletes the never-completed quest.
    Ends logged in as the GM.
    """
    page = w.page
    lib.login(w.page, w.base_url, "gm")
    w.goto("/c/demo/quests/manage/", "GM quest list")
    w.ck(
        "GM quest list heading",
        "Manage quests",
        page.locator("h1").first.inner_text().strip(),
        page.locator("h1").first.inner_text().strip() == "Manage quests",
    )
    new_button = page.get_by_role("link", name="New quest")
    w.ck("GM 'New quest' button present", "1", new_button.count(), new_button.count() == 1)
    if not new_button.count():
        return
    w.click_nav(new_button, "'New quest' link", re.compile(r"/c/demo/quests/manage/new/$"))

    w.ck(
        "on GM create page",
        "/c/demo/quests/manage/new/",
        page.evaluate("location.pathname"),
        page.evaluate("location.pathname") == "/c/demo/quests/manage/new/",
    )
    page.locator('input[name="name"]').fill("GM Flow Check Quest")
    page.locator('textarea[name="description"]').fill("Flow check quest")
    pick_gm_item(w, "Wolf pelt")
    page.locator('input[name="req-0-quantity"]').fill("1")
    page.locator('input[name="rew-0-coins_gp"]').fill("5")
    save_button = page.locator(
        'form.wm-form:has(input[name="name"]) button.btn-primary[type=submit]:has-text("Save")'
    ).first
    w.ck("GM create form Save button present", "1", save_button.count(), save_button.count() == 1)
    if not save_button.count():
        return
    with page.expect_navigation(wait_until="networkidle") as info:
        save_button.click(force=True)
    resp = info.value
    status = resp.status if resp else None
    w.ck(
        "GM create form Save",
        "2xx/3xx",
        status,
        status is not None and 200 <= status < 400,
    )
    w.ck(
        "back on GM quest list",
        "/c/demo/quests/manage/",
        page.evaluate("location.pathname"),
        "/c/demo/quests/manage/" in page.evaluate("location.pathname"),
    )

    row = page.locator("tr").filter(has_text="GM Flow Check Quest").first
    w.ck("GM quest appears in the list", "1", row.count(), row.count() == 1)
    if not row.count():
        return

    w.click_nav(
        row.locator("a[aria-label='Edit quest']").first,
        "GM edit pencil for GM Flow Check Quest",
        re.compile(r"/c/demo/quests/manage/\d+/edit/$"),
    )
    gp_input = page.locator('input[name="rew-0-coins_gp"]').first
    w.ck(
        "GM edit coin field kept",
        "5",
        gp_input.input_value(),
        gp_input.input_value() == "5",
    )
    w.click_nav(
        page.get_by_role("link", name="Cancel").first,
        "GM edit Cancel",
        re.compile(r"/c/demo/quests/manage/$"),
    )

    # Player board: alice sees the same coin amount.
    lib.login(w.page, w.base_url, "player")
    w.goto("/c/demo/quests/", "player quest board")
    gm_notice = page.locator("article.wm-notice").filter(
        has=page.get_by_role("link", name="GM Flow Check Quest", exact=True)
    )
    w.ck(
        "GM quest on player board",
        "1",
        gm_notice.count(),
        gm_notice.count() == 1,
    )
    if gm_notice.count():
        board_coin = short_units(gm_notice.locator("dd .coin").first.inner_text()).strip()
        w.ck(
            "GM quest coin amount on player board",
            maps_reward,
            board_coin,
            coin_texts_equal(board_coin, maps_reward),
        )

    lib.login(w.page, w.base_url, "gm")
    w.goto("/c/demo/quests/manage/", "GM quest list")
    row = page.locator("tr").filter(has_text="GM Flow Check Quest").first
    if row.count():
        with page.expect_navigation(wait_until="networkidle") as info:
            row.locator("button[aria-label='Delete quest']").first.click(force=True)
        resp = info.value
        status = resp.status if resp else None
        path = page.evaluate("location.pathname")
        ok = status is not None and 200 <= status < 400 and path == "/c/demo/quests/manage/"
        w.ck(
            "GM delete trash for GM Flow Check Quest",
            "2xx/3xx at /c/demo/quests/manage/",
            f"{status} {path}",
            ok,
        )
        remaining = page.locator("tr").filter(has_text="GM Flow Check Quest").count()
        w.ck(
            "GM quest deleted",
            "gone from the list",
            remaining,
            remaining == 0,
        )


def check_gm_rumours(w: Walker) -> None:
    """GM half of the rumour board: post, edit, close, reopen."""
    page = w.page
    w.goto(RUMOURS_PATH, "GM rumour board")
    w.ck(
        "GM rumour board heading",
        "Rumor board",
        page.locator("h1").first.inner_text().strip(),
        "Rumor board" in page.locator("h1").first.inner_text(),
    )
    new_button = page.get_by_role("link", name="Post a rumor")
    w.ck("GM 'Post a rumor' button present", "1", new_button.count(), new_button.count() == 1)
    if not new_button.count():
        return
    w.click_nav(new_button, "'Post a rumor' link", re.compile(r"/c/demo/sessions/rumours/new/$"))
    page.locator('textarea[name="text"]').fill("GM Flow Check Rumour")
    page.locator('select[name="quest"]').select_option(MAPS)
    save_button = page.get_by_role("button", name="Save").first
    w.ck("GM rumour Save button present", "1", save_button.count(), save_button.count() == 1)
    if not save_button.count():
        return
    with page.expect_navigation(wait_until="networkidle") as info:
        save_button.click()
    resp = info.value
    status = resp.status if resp else None
    w.ck(
        "GM rumour Save",
        "2xx/3xx",
        status,
        status is not None and 200 <= status < 400,
    )
    page.wait_for_load_state("networkidle")
    row = page.locator(".list-group-item").filter(has_text="GM Flow Check Rumour").first
    w.ck(
        "GM rumour shows on the board",
        "1",
        row.count(),
        row.count() == 1,
    )
    if not row.count():
        return
    w.click_nav(
        row.locator("a:has-text('Edit')").first,
        "GM rumour Edit",
        re.compile(r"/c/demo/sessions/rumours/\d+/edit/$"),
    )
    page.locator('textarea[name="text"]').fill("GM Flow Check Rumour (edited)")
    page.get_by_role("button", name="Save").first.click()
    page.wait_for_load_state("networkidle")
    row = page.locator(".list-group-item").filter(has_text="GM Flow Check Rumour (edited)").first
    w.ck(
        "GM rumour edited",
        "updated text shows",
        row.count(),
        row.count() == 1,
    )
    if not row.count():
        return
    row.locator("form button:has-text('Close')").first.click()
    page.wait_for_load_state("networkidle")
    closed_section = page.locator("h2:has-text('Closed rumors')").count()
    row = page.locator(".list-group-item").filter(has_text="GM Flow Check Rumour (edited)").first
    w.ck(
        "GM rumour closed",
        "moved to closed rumours",
        f"closed section={closed_section > 0} row={row.count()}",
        closed_section > 0 and row.count() == 1,
    )
    row.locator("form button:has-text('Reopen')").first.click()
    page.wait_for_load_state("networkidle")
    open_row = (
        page.locator(".list-group-item").filter(has_text="GM Flow Check Rumour (edited)").first
    )
    w.ck(
        "GM rumour reopened",
        "back on the open board",
        open_row.count(),
        open_row.count() == 1,
    )


def check_gm_goals(w: Walker) -> None:
    """GM half of club goals: create (Cancel, then Save), edit, close."""
    page = w.page
    w.goto(GOALS_PATH, "GM goals list")
    w.ck(
        "GM goals list heading",
        "Club goals",
        page.locator("h1").first.inner_text().strip(),
        "Club goals" in page.locator("h1").first.inner_text(),
    )
    new_button = page.get_by_role("link", name="New goal")
    w.ck("GM 'New goal' button present", "1", new_button.count(), new_button.count() == 1)
    if not new_button.count():
        return

    # Cancel path: nothing is created.
    w.click_nav(new_button, "'New goal' link", re.compile(r"/c/demo/goals/new/$"))
    page.locator('input[name="name"]').fill("GM Flow Check Goal")
    page.locator('input[name="coins_needed_gp"]').fill("5")
    page.get_by_role("link", name="Cancel").first.click()
    page.wait_for_load_state("networkidle")
    w.ck(
        "GM goal Cancel",
        "back on the goals list, no new goal",
        page.evaluate("location.pathname"),
        page.evaluate("location.pathname") == GOALS_PATH,
    )

    # Save path.
    w.click_nav(new_button, "'New goal' link again", re.compile(r"/c/demo/goals/new/$"))
    page.locator('input[name="name"]').fill("GM Flow Check Goal")
    page.locator('input[name="coins_needed_gp"]').fill("5")
    save_button = page.get_by_role("button", name="Save").first
    w.ck("GM goal Save button present", "1", save_button.count(), save_button.count() == 1)
    if not save_button.count():
        return
    with page.expect_navigation(wait_until="networkidle") as info:
        save_button.click()
    resp = info.value
    status = resp.status if resp else None
    w.ck(
        "GM goal Save",
        "2xx/3xx",
        status,
        status is not None and 200 <= status < 400,
    )
    page.wait_for_load_state("networkidle")
    w.goto(GOALS_PATH, "GM goals list after save")
    goal_row = page.locator("a.wm-goal-row-name").filter(has_text="GM Flow Check Goal").first
    w.ck(
        "GM goal created",
        "goal on the list",
        goal_row.count(),
        goal_row.count() == 1,
    )
    if not goal_row.count():
        return
    w.click_nav(goal_row, "GM goal name link", GOAL_PATH_RE)
    w.click_nav(
        page.get_by_role("link", name="Edit").first,
        "GM goal Edit",
        re.compile(r"/c/demo/goals/\d+/edit/$"),
    )
    page.locator('input[name="name"]').fill("GM Flow Check Goal (edited)")
    page.get_by_role("button", name="Save").first.click()
    page.wait_for_load_state("networkidle")
    w.ck(
        "GM goal edited",
        "updated name shows",
        page.locator("h1").first.inner_text().strip(),
        page.locator("h1").first.inner_text().strip() == "GM Flow Check Goal (edited)",
    )
    # Close: confirm page, then "Close goal".
    w.click_nav(
        page.get_by_role("link", name="Close").first,
        "GM goal Close",
        re.compile(r"/c/demo/goals/\d+/close/$"),
    )
    w.ck(
        "GM goal close page",
        "/c/demo/goals/.../close/",
        page.evaluate("location.pathname"),
        "/close/" in page.evaluate("location.pathname"),
    )
    page.get_by_role("button", name="Close goal").first.click()
    page.wait_for_load_state("networkidle")
    w.ck(
        "GM goal closed",
        "back on the goal page, marked closed",
        page.evaluate("location.pathname"),
        bool(GOAL_PATH_RE.search(page.evaluate("location.pathname")))
        and "closed" in page.locator("main").inner_text().lower(),
    )


def run_flow(w: Walker) -> None:
    lib.login(w.page, w.base_url, "player")
    w.goto("/c/demo/", "club home")
    w.ck(
        "login as alice",
        "left /accounts/login/",
        w.page.evaluate("location.pathname"),
        "/accounts/login/" not in w.page.evaluate("location.pathname"),
    )

    state: dict = {}
    w.section("baseline sheet", lambda: state.setdefault("base", check_sheet_baseline(w)))
    base = state.get("base")
    if base is None or base["cp"] is None:
        return
    w.section("board", lambda: state.setdefault("board_rewards", check_board(w)))
    board_rewards = state.get("board_rewards") or {}
    pelts_reward = board_rewards.get(PELTS) or "10 gp"

    w.section("pack detail", lambda: check_pack_detail(w))
    w.section("pelts detail", lambda: check_pelts_detail(w))
    w.section("character switch", lambda: check_wren(w))
    w.section("header controls", lambda: check_header_controls(w))

    w.section(
        "dashboard modal turn-in (Pelts)",
        lambda: state.setdefault(
            "modal_gained",
            check_dashboard_modal(w, pelts_reward),
        ),
    )
    modal_gained = state.get("modal_gained") or parse_coins([pelts_reward]) or 1000

    w.section("board after Pelts", lambda: check_board_after_pelts(w))
    w.section("pelts detail after turn-in", lambda: check_pelts_detail_after(w))
    w.section(
        "pelts reload and sheet",
        lambda: state.setdefault(
            "after_pelts",
            check_reload_and_sheet(
                w,
                base,
                modal_gained,
                {
                    "Wolf pelt": (0, "handed in"),
                    "Healing potion": (3, "reward"),
                    "Torch": (5, "untouched"),
                },
                expected_sound="on",
            ),
        ),
    )

    after_pelts = state.get("after_pelts")
    if after_pelts is None:
        return
    w.section("achievement notice on dashboard", lambda: check_achievement_notice(w))

    w.section("back to board", lambda: w.nav_to("Quests", BOARD_PATH))
    w.section(
        "turn in all ready quests (Maps + Torches)",
        lambda: state.setdefault("turnin_all_gained", check_turn_in_all(w)),
    )
    turnin_all_gained = state.get("turnin_all_gained") or 800
    w.section(
        "turn in all reload and sheet",
        lambda: check_reload_and_sheet(
            w,
            after_pelts,
            turnin_all_gained,
            {
                "Parchment": (15, "10 handed in"),
                "Torch": (1, "handed in 4"),
                "Wolf pelt": (0, "untouched"),
                "Healing potion": (3, "untouched"),
            },
            expected_sound="off",
        ),
    )

    w.section("rumour board", lambda: check_rumour_board(w))
    w.section(
        "goals player", lambda: state.setdefault("goals_sheet", check_goals_player(w, after_pelts))
    )

    w.section("game master quests", lambda: check_gm_quests(w))
    w.section("game master rumours", lambda: check_gm_rumours(w))
    w.section("game master goals", lambda: check_gm_goals(w))


# -- helpers used by the GM quest section ---------------------------------


def wait_for_modal_open(page, timeout: float = 10.0) -> bool:
    return bool(wait_until(lambda: page.locator("#app-modal.show").count() == 1, timeout))


def wait_for_modal_closed(page, timeout: float = 10.0) -> bool:
    return bool(wait_until(lambda: page.locator("#app-modal.show").count() == 0, timeout))


def body_scroll_locked(page) -> bool:
    return bool(page.evaluate("document.body.classList.contains('modal-open')"))


def pick_gm_item(w: Walker, label_text: str) -> None:
    """Pick an item in the first item picker on the page (the requirement row)."""
    page = w.page
    search = page.locator(".wm-item-picker").first.locator("input[type=search]")
    search.click()
    search.fill(label_text.split()[0].lower())
    result = page.locator(".wm-item-picker-result").filter(has_text=label_text).first
    wait_until(lambda: result.count() > 0, 10)
    result.click()


def run_width(browser, width: int, height: int) -> tuple[int, list[str]]:
    """Fresh DB and server for one width. Returns (controls tried, problems)."""
    with tempfile.TemporaryDirectory(prefix=f"flow3-{width}-") as td:
        env = lib.fresh_demo_db(Path(td) / "demo.sqlite3")
        subprocess.run(
            [sys.executable, "manage.py", "shell", "-c", SEED_EXTRAS],
            cwd=ROOT,
            env=env,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        with lib.run_server(env) as server:
            w = Walker(browser, server.base_url, width, height)
            w.env = env
            try:
                run_flow(w)
            except Exception as exc:
                w.ck("flow", "completes", f"{type(exc).__name__}: {exc}"[:300], False)
            finally:
                w.ctx.close()
            return w.rec.controls_tried, [f"@{width}: {p}" for p in w.rec.problems()]


def main() -> int:
    problems: list[str] = []
    per_width: dict[int, int] = {}
    browser_name = "unknown"
    with sync_playwright() as pw:
        browser, browser_name = lib.launch_browser(pw)
        print(f"Flow 3 quest check: browser={browser_name}")
        try:
            for width, height in ((1280, 800), (390, 844)):
                print(f"--- width {width} ---")
                tried, found = run_width(browser, width, height)
                per_width[width] = tried
                problems.extend(found)
        finally:
            browser.close()

    total = sum(per_width.values())
    counts = ", ".join(f"{w}px={n}" for w, n in per_width.items())
    if problems:
        print(
            f"Flow 3 quest check: PROBLEMS ({len(problems)}), browser={browser_name}, "
            f"controls tried={total} ({counts})"
        )
        for p in problems:
            print(f"  {p}")
        return 1
    print(f"Flow 3 quest check: clean, browser={browser_name}, controls tried={total} ({counts})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
