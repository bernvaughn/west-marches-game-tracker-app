"""The screenshot script must time out instead of hanging on a dead server."""

import subprocess
import sys
import time

import pytest

from scripts.screenshots import _wait_for


@pytest.mark.story("U84")
def test_wait_for_raises_within_timeout_and_stops_server(tmp_path):
    log = tmp_path / "server.log"
    with open(log, "wb") as fh:
        proc = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(600)"],
            stdout=fh,
            stderr=subprocess.STDOUT,
        )
        try:
            start = time.time()
            with pytest.raises(RuntimeError):
                _wait_for("http://127.0.0.1:1/", proc, timeout=1, log=log)
            assert time.time() - start < 15
            assert proc.poll() is not None
        finally:
            if proc.poll() is None:
                proc.kill()


@pytest.mark.browser
@pytest.mark.story("U503")
def test_clipped_check_skips_closed_details():
    from playwright.sync_api import sync_playwright

    from scripts.screenshots import CLIPPED_JS

    field = (
        '<input class="form-control" value="A very long value that does not fit" '
        'style="width:40px; overflow:hidden">'
    )
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(f"<details>{field}</details>")
        closed = page.evaluate(CLIPPED_JS)
        page.set_content(field)
        shown = page.evaluate(CLIPPED_JS)
        browser.close()
    assert closed == ""
    assert shown == "input.form-control"


class _FakePage:
    def __init__(self, landing):
        self.landing = landing
        self.url = "http://x/accounts/login/"

    def goto(self, *args, **kwargs):
        pass

    def fill(self, *args, **kwargs):
        pass

    def wait_for_load_state(self, *args, **kwargs):
        pass

    def locator(self, *args, **kwargs):
        page = self

        class _Loc:
            @property
            def first(self):
                return self

            def click(self):
                page.url = f"http://x{page.landing}"

        return _Loc()


@pytest.mark.story("U664")
def test_two_factor_detour_flags_gate_pages():
    from scripts.screenshots import two_factor_detour

    target = "http://x/accounts/design/"
    assert two_factor_detour("http://x/accounts/two-factor/setup/?next=/accounts/design/", target)
    assert two_factor_detour("http://x/accounts/two-factor/verify/", target)
    gate = "http://x/accounts/two-factor/setup/"
    assert not two_factor_detour(gate, gate)
    assert not two_factor_detour(target, target)


@pytest.mark.story("U664")
def test_two_factor_paths_match_urls():
    from django.urls import reverse

    from scripts.screenshots import TWO_FACTOR_PATHS

    assert TWO_FACTOR_PATHS == (reverse("two_factor_setup"), reverse("two_factor_verify"))


@pytest.mark.story("U664")
def test_sign_in_passes_setup_for_site_admin(monkeypatch):
    from scripts import flow_check_lib
    from scripts.screenshot_pages import ROLES
    from scripts.screenshots import sign_in

    calls = []
    monkeypatch.setattr(
        flow_check_lib, "pass_two_factor_setup", lambda page: calls.append(page) or "SECRET"
    )
    email = ROLES["site_admin"]
    secrets = {}
    page = _FakePage("/accounts/two-factor/setup/")
    sign_in(page, "http://x", email, "pw", secrets)
    assert calls == [page]
    assert secrets == {email: "SECRET"}


@pytest.mark.story("U664")
def test_sign_in_passes_verify_with_kept_secret(monkeypatch):
    from scripts import flow_check_lib
    from scripts.screenshots import sign_in

    calls = []
    monkeypatch.setattr(
        flow_check_lib, "pass_two_factor_verify", lambda page, secret: calls.append(secret)
    )
    sign_in(_FakePage("/accounts/two-factor/verify/"), "http://x", "a@b.c", "pw", {"a@b.c": "S"})
    assert calls == ["S"]
    with pytest.raises(RuntimeError):
        sign_in(_FakePage("/accounts/two-factor/verify/"), "http://x", "a@b.c", "pw", {})


@pytest.mark.story("U664")
def test_sign_in_skips_two_factor_for_other_roles(monkeypatch):
    from scripts import flow_check_lib
    from scripts.screenshots import sign_in

    def boom(*args):
        raise AssertionError("two-factor helper must not run")

    monkeypatch.setattr(flow_check_lib, "pass_two_factor_setup", boom)
    monkeypatch.setattr(flow_check_lib, "pass_two_factor_verify", boom)
    sign_in(_FakePage("/"), "http://x", "p@b.c", "pw", {})
