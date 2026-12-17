"""Retake the three home page screenshots from a fresh seeded demo server.

Usage:
    DJANGO_SECURE_SSL_REDIRECT=0 uv run python scripts/landing_screenshots.py \
        [--out static/img/landing] [--timeout 300]

The tool builds a fresh SQLite database in a temp directory, runs `seed_demo`,
starts the dev server, signs in as the demo player and takes a 1280x800 viewport
shot of Town, the quest board and a character sheet. It re-encodes each shot as WebP
in the browser canvas and exits 1 if a file is 200 KB or more.

Browser setup (no root): see the wiki page `testing/browser-checks-without-root`.
If /opt/playwright-browsers is missing, set PLAYWRIGHT_BROWSERS_PATH=/opt/pw.
"""

from __future__ import annotations

import argparse
import base64
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# (file name, url name, attributes of the demo objects for the URL arguments)
SHOTS = (
    ("town.webp", "shops:index", ()),
    ("quest-board.webp", "quests:index", ()),
    ("character-sheet.webp", "characters:detail", ("aria.pk",)),
)
WIDTH, HEIGHT = 1280, 800
MAX_BYTES = 200_000
QUALITIES = (0.8, 0.7, 0.6, 0.5)

_TO_WEBP = """async ([b64, quality]) => {
  const img = new Image();
  img.src = 'data:image/png;base64,' + b64;
  await img.decode();
  const canvas = document.createElement('canvas');
  canvas.width = img.width;
  canvas.height = img.height;
  canvas.getContext('2d').drawImage(img, 0, 0);
  return canvas.toDataURL('image/webp', quality).split(',')[1];
}"""


def _encode(page, png: bytes) -> bytes:
    """Re-encode a PNG as WebP, lowering quality until it fits under MAX_BYTES."""
    b64 = base64.b64encode(png).decode()
    data = b""
    for quality in QUALITIES:
        data = base64.b64decode(page.evaluate(_TO_WEBP, [b64, quality]))
        if len(data) < MAX_BYTES:
            break
    return data


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=ROOT / "static" / "img" / "landing")
    ap.add_argument("--timeout", type=int, default=300, help="Overall timeout in seconds")
    args = ap.parse_args()

    sys.path.insert(0, str(ROOT))
    if not Path("/opt/playwright-browsers").exists() and Path("/opt/pw").exists():
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/opt/pw")
    from scripts.browser_env import check_browser, use_shared_browser

    use_shared_browser()
    from scripts.screenshots import _free_port, _stop, _wait_for, parse_demo_password

    start = time.time()

    def check_time() -> None:
        if time.time() - start > args.timeout:
            raise RuntimeError(f"Overall timeout of {args.timeout}s exceeded")

    args.out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="landing-db-"))
    env = {
        **os.environ,
        "DATABASE_PATH": str(tmp / "db.sqlite3"),
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "DJANGO_DEBUG": "1",
        "DJANGO_SECURE_SSL_REDIRECT": "0",
    }
    os.environ.update(env)
    server = None
    log_file = None
    failed = 0
    written = 0
    try:
        password = ""
        for cmd in ("migrate", "seed_demo"):
            check_time()
            result = subprocess.run(
                [sys.executable, "manage.py", cmd],
                cwd=ROOT,
                env=env,
                check=True,
                capture_output=True,
                text=True,
                timeout=args.timeout,
            )
            if cmd == "seed_demo":
                password = parse_demo_password(result.stdout)
        import django

        django.setup()
        from scripts.screenshot_pages import ROLES, _c, demo_objects

        demo = demo_objects()
        urls = {name: _c(view, *attrs)(demo) for name, view, attrs in SHOTS}

        port = _free_port()
        base = f"http://127.0.0.1:{port}"
        server_log = tmp / "server.log"
        log_file = open(server_log, "wb")  # noqa: SIM115
        server = subprocess.Popen(
            [sys.executable, "manage.py", "runserver", "--noreload", f"127.0.0.1:{port}"],
            cwd=ROOT,
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
        _wait_for(f"{base}/accounts/login/", server, timeout=30, log=server_log)

        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            check_browser(pw)
            browser = pw.chromium.launch()
            ctx = browser.new_context(
                viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1
            )
            login = ctx.new_page()
            login.goto(f"{base}/accounts/login/", wait_until="networkidle", timeout=10000)
            login.fill("input[name=username]", ROLES["alice"])
            login.fill("input[name=password]", password)
            login.locator("form button[type=submit], form input[type=submit]").first.click()
            login.wait_for_load_state("networkidle")
            login.close()
            for name, _view, _attrs in SHOTS:
                check_time()
                page = ctx.new_page()
                try:
                    resp = page.goto(base + urls[name], wait_until="networkidle", timeout=10000)
                    if resp is None or resp.status != 200:
                        print(f"FAIL {name} {resp.status if resp else 'none'}")
                        failed += 1
                        continue
                    data = _encode(page, page.screenshot())
                    if len(data) >= MAX_BYTES:
                        print(f"FAIL {name} {len(data)} bytes, limit {MAX_BYTES}")
                        failed += 1
                        continue
                    (args.out / name).write_bytes(data)
                    written += 1
                    print(f"{name}: {len(data)} bytes")
                except Exception as exc:
                    print(f"FAIL {name} {type(exc).__name__}: {exc}")
                    failed += 1
                finally:
                    page.close()
            browser.close()
    finally:
        if server is not None:
            _stop(server)
        if log_file is not None:
            log_file.close()
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"Done: {written} images, {failed} failed. Output: {args.out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
