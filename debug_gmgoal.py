"""Debug GM goal create flow."""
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
    with tempfile.TemporaryDirectory(prefix="debug-gmgoal-") as td:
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

                lib.login(page, base, "gm")
                page.goto(f"{base}/c/demo/goals/new/", wait_until="networkidle")
                print("on new goal page:", page.evaluate("location.pathname"))
                page.locator('input[name="name"]').fill("GM Flow Check Goal")
                page.locator('input[name="coins_needed_gp"]').fill("5")
                print("name:", page.locator('input[name="name"]').input_value())
                print("gp:", page.locator('input[name="coins_needed_gp"]').input_value())
                save = page.get_by_role("button", name="Save")
                print("save count:", save.count())
                with page.expect_navigation(wait_until="networkidle"):
                    save.click()
                print("after save path:", page.evaluate("location.pathname"))
                print("title:", page.locator("h1").first.inner_text().strip() if page.locator("h1").count() else "no h1")
                print("body text:", page.locator("body").inner_text()[:500])
                row = page.locator("a.wm-goal-row-name").filter(has_text="GM Flow Check Goal")
                print("goal row count:", row.count())
                # show errors
                print("errors:", page.locator(".wm-field-error, .wm-alert--danger").inner_text()[:300] if page.locator(".wm-field-error, .wm-alert--danger").count() else "none")
                ctx.close()
                browser.close()
    print("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
