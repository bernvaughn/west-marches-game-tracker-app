"""Debug character switch to Wren on the quest board."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402

import scripts.flow_check_lib as lib  # noqa: E402

with open("scripts/flow_checks/flow_3_quest.py") as f:
    src = f.read()
start = src.index('SEED_EXTRAS = """') + len('SEED_EXTRAS = """')
end = src.index('"""', start)
SEED_EXTRAS = src[start:end]

PELTS = "Pelts for the Tanner"
BOARD_PATH = "/c/demo/quests/"


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="debug-wren-") as td:
        env = lib.fresh_demo_db(Path(td) / "demo.sqlite3")
        import subprocess
        subprocess.run(
            [sys.executable, "manage.py", "shell", "-c", SEED_EXTRAS],
            cwd=ROOT, env=env, check=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        with lib.run_server(env) as server:
            base = server.base_url
            with sync_playwright() as pw:
                browser, _ = lib.launch_browser(pw)
                ctx = browser.new_context(viewport={"width": 1280, "height": 800})
                page = ctx.new_page()
                page.set_default_timeout(8000)

                lib.login(page, base, "player")
                page.goto(f"{base}{BOARD_PATH}", wait_until="networkidle")
                notice = page.locator("article.wm-notice").filter(
                    has=page.get_by_role("link", name=PELTS, exact=True)
                )
                print("alice board pelts notice count:", notice.count())
                notice.get_by_role("link", name=PELTS, exact=True).click()
                page.wait_for_load_state("networkidle")
                print("on pelts detail:", page.evaluate("location.pathname"))

                # switch to Wren
                page.locator(".character-selector .dropdown-toggle").click()
                menu = page.locator(".character-selector .dropdown-menu")
                import time
                end = time.time() + 10
                shown = False
                while time.time() < end:
                    if menu.is_visible():
                        shown = True
                        break
                    time.sleep(0.05)
                print("menu visible:", shown)
                option = menu.locator("a[data-character-pk]").filter(has_text="Wren")
                print("wren option count:", option.count())
                option.click()
                page.wait_for_load_state("networkidle")
                print("after switch path:", page.evaluate("location.pathname"))
                print("turnin name:", page.locator("#turn-in .wm-quest-turnin-name").inner_text().strip() if page.locator("#turn-in .wm-quest-turnin-name").count() else "none")

                # back to town then board as Wren
                page.locator("a.wm-back-link").filter(has_text="Back to Town").first.click()
                page.wait_for_load_state("networkidle")
                print("town path:", page.evaluate("location.pathname"))
                page.goto(f"{base}{BOARD_PATH}", wait_until="networkidle")
                notice2 = page.locator("article.wm-notice").filter(
                    has=page.get_by_role("link", name=PELTS, exact=True)
                )
                print("wren board pelts notice count:", notice2.count())
                if notice2.count():
                    print("wren notice have:", notice2.locator(".wm-notice-have").first.inner_text().strip())
                    print("wren stamps:", notice2.locator(".wm-stamp--ready").count())
                    print("wren notice inner:", notice2.inner_text()[:300].replace("\n", " | "))
                else:
                    print("wren board all notices:", page.locator("article.wm-notice").count())
                    print("wren board links:", [a.inner_text().strip() for a in page.locator("article.wm-notice a").all_inner_texts()])
                ctx.close()
                browser.close()
    print("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
