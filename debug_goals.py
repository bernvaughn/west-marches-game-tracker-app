"""Debug the goals player give + GM goal create flows."""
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


def main() -> int:
    problems = []
    with tempfile.TemporaryDirectory(prefix="debug-goals-") as td:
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
                page.goto(f"{base}/c/demo/goals/", wait_until="networkidle")
                # find flow check goal link
                glink = page.locator("a.wm-goal-row-name").filter(has_text="Flow check goal").first
                print("goal link count:", glink.count())
                glink.click()
                page.wait_for_load_state("networkidle")
                print("on goal page:", page.evaluate("location.pathname"))
                form = page.locator(".goal-give-form")
                print("form count:", form.count())
                if form.count():
                    for name in ["coins_pp", "coins_gp", "coins_sp", "coins_cp", "item_8"]:
                        loc = form.locator(f'input[name="{name}"]')
                        print(f"  {name}: count={loc.count()} value={loc.input_value() if loc.count() else 'n/a'}")
                    form.locator('input[name="coins_cp"]').first.fill("50")
                    form.locator('input[name^="item_"]').first.fill("1")
                    print("after fill coins_cp:", form.locator('input[name="coins_cp"]').first.input_value())
                    print("after fill item:", form.locator('input[name^="item_"]').first.input_value())
                    with page.expect_navigation(wait_until="networkidle"):
                        form.locator("button.btn-primary:has-text('Give to this goal')").first.click()
                    print("after give path:", page.evaluate("location.pathname"))
                    print("page text sample:", page.locator(".goal-give-form").inner_text()[:200] if form.count() else "no form")
                ctx.close()
                browser.close()
    print("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
