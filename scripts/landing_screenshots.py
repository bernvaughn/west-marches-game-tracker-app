"""Retake the three images on the home page (Town, quest board, character sheet).

Usage:
    DJANGO_SECURE_SSL_REDIRECT=0 uv run python scripts/landing_screenshots.py \
        [--out static/img/landing] [--timeout 300]

The tool builds a fresh SQLite database in a temp directory, runs `seed_demo`, starts
the dev server, signs in as the demo player and saves a 1280x800 WebP and a 390x640
(scale 2) phone WebP of each page.
It exits 1 if a page fails or an image stays at 200 KB or more.

Browser setup (no root): see the wiki page `testing/browser-checks-without-root`.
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

# (file name, URL name, attributes of the demo objects used as URL arguments)
SHOTS = (
    ("town.webp", "shops:index", ()),
    ("quest-board.webp", "quests:index", ()),
    ("character-sheet.webp", "characters:detail", ("aria.pk",)),
)
WIDTH, HEIGHT = 1280, 800
PHONE_WIDTH, PHONE_HEIGHT, PHONE_SCALE = 390, 640, 2
MAX_BYTES = 200_000
QUALITIES = (0.8, 0.7, 0.6, 0.5)

ENCODE_JS = """async ([b64, q]) => {
  const img = new Image();
  img.src = 'data:image/png;base64,' + b64;
  await img.decode();
  const canvas = document.createElement('canvas');
  canvas.width = img.naturalWidth;
  canvas.height = img.naturalHeight;
  canvas.getContext('2d').drawImage(img, 0, 0);
  return canvas.toDataURL('image/webp', q).split(',')[1];
}"""


def phone_name(name: str) -> str:
    return name.removesuffix(".webp") + "-phone.webp"


def encode_webp(page, png: bytes) -> bytes:
    """Re-encode a PNG as WebP in the browser. Lower the quality until it is small enough."""
    b64 = base64.b64encode(png).decode()
    data = b""
    for quality in QUALITIES:
        data = base64.b64decode(page.evaluate(ENCODE_JS, [b64, quality]))
        if len(data) < MAX_BYTES:
            break
    return data


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=ROOT / "static" / "img" / "landing")
    ap.add_argument("--timeout", type=int, default=300, help="Overall timeout in seconds")
    args = ap.parse_args()

    sys.path.insert(0, str(ROOT))
    from scripts.browser_env import check_browser, use_shared_browser
    from scripts.screenshot_pages import ROLES, _c, demo_objects, extra_fixtures
    from scripts.screenshots import _free_port, _stop, _wait_for, parse_demo_password

    use_shared_browser()
    args.out.mkdir(parents=True, exist_ok=True)
    start = time.time()

    def check_time():
        if time.time() - start > args.timeout:
            raise RuntimeError(f"Overall timeout of {args.timeout}s exceeded")

    tmp = Path(tempfile.mkdtemp(prefix="landing-db-"))
    env = {
        **os.environ,
        "DATABASE_PATH": str(tmp / "db.sqlite3"),
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "DJANGO_DEBUG": "1",
        "DJANGO_SECURE_SSL_REDIRECT": "0",
    }
    os.environ.update(env)
    server = log_file = None
    failed = 0
    written = []
    try:
        password = None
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
        extra_fixtures(password)
        demo = demo_objects()
        urls = [(name, _c(url_name, *attrs)(demo)) for name, url_name, attrs in SHOTS]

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
            page = ctx.new_page()
            page.goto(f"{base}/accounts/login/", wait_until="networkidle", timeout=10000)
            page.fill("input[name=username]", ROLES["alice"])
            page.fill("input[name=password]", password)
            page.locator("form button[type=submit], form input[type=submit]").first.click()
            page.wait_for_load_state("networkidle")
            phone_ctx = browser.new_context(
                viewport={"width": PHONE_WIDTH, "height": PHONE_HEIGHT},
                device_scale_factor=PHONE_SCALE,
                storage_state=ctx.storage_state(),
            )

            def shoot(shot_page, name, path):
                nonlocal failed
                check_time()
                resp = shot_page.goto(base + path, wait_until="networkidle", timeout=10000)
                if resp is None or resp.status != 200:
                    print(f"FAIL {name} {resp.status if resp else 'none'}")
                    failed += 1
                    return
                data = encode_webp(shot_page, shot_page.screenshot())
                size = len(data)
                if size >= MAX_BYTES:
                    print(f"FAIL {name} is {size} bytes, limit {MAX_BYTES}")
                    failed += 1
                    return
                (args.out / name).write_bytes(data)
                written.append(name)
                print(f"{name}: {size} bytes")

            phone_page = phone_ctx.new_page()
            for name, path in urls:
                shoot(page, name, path)
                shoot(phone_page, phone_name(name), path)
            browser.close()
    finally:
        if server is not None:
            _stop(server)
        if log_file is not None:
            log_file.close()
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"Done: {len(written)} images, {failed} failed. Output: {args.out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
