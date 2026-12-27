import pytest
from django.urls import reverse
from playwright.sync_api import sync_playwright

from tests.browser import new_page, session_cookie

SWITCH = "[data-wm-fanfare-sound]"
STUB_VIBRATE = (
    "window.__vib = []; navigator.vibrate = function (p) { window.__vib.push(p); return true; };"
)


def _open(pw, live_server, session, init=None, reduced=False):
    browser, page = new_page(pw, live_server, session)
    if init:
        page.add_init_script(init)
    if reduced:
        page.emulate_media(reduced_motion="reduce")
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(live_server.url + reverse("site_design"))
    page.wait_for_load_state("networkidle")
    page.wait_for_function("window.wmRewardFeedback")
    return browser, page, errors


@pytest.fixture
def admin(django_user_model):
    user = django_user_model.objects.create_superuser(email="feedback@example.com")
    return session_cookie(user)


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U977")
def test_sound_is_off_by_default(admin, live_server):
    with sync_playwright() as pw:
        browser, page, _ = _open(pw, live_server, admin)
        assert page.evaluate("wmRewardFeedback.soundOn()") is False
        switch = page.locator(SWITCH).first
        assert switch.text_content().strip() == "Sound: off"
        assert switch.get_attribute("aria-checked") == "false"
        assert switch.get_attribute("role") == "switch"
        browser.close()


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U977")
@pytest.mark.parametrize("old_key", ["downtimeSound", "containerFanfareSound"])
def test_old_sound_choice_carries_over(admin, live_server, old_key):
    init = f"localStorage.setItem('{old_key}', 'on');"
    with sync_playwright() as pw:
        browser, page, _ = _open(pw, live_server, admin, init=init)
        assert page.evaluate("wmRewardFeedback.soundOn()") is True
        assert page.evaluate("localStorage.getItem('rewardSound')") == "on"
        assert page.evaluate(f"localStorage.getItem('{old_key}')") == "on"
        browser.close()


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U977")
def test_set_sound_updates_every_switch(admin, live_server):
    with sync_playwright() as pw:
        browser, page, _ = _open(pw, live_server, admin)
        page.evaluate(
            """() => {
                const b = document.createElement('button');
                b.setAttribute('data-wm-fanfare-sound', '');
                document.body.append(b);
                wmRewardFeedback.setSound(true);
            }"""
        )
        switches = page.locator(SWITCH)
        for i in range(switches.count()):
            assert switches.nth(i).get_attribute("aria-checked") == "true"
            assert switches.nth(i).text_content().strip() == "Sound: on"
        browser.close()


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U977")
def test_vibrate_once_and_not_with_reduced_motion(admin, live_server):
    with sync_playwright() as pw:
        browser, page, _ = _open(pw, live_server, admin, init=STUB_VIBRATE)
        page.mouse.click(50, 50)
        page.evaluate("wmRewardFeedback.vibrate()")
        assert page.evaluate("window.__vib") == [30]
        browser.close()
        browser, page, _ = _open(pw, live_server, admin, init=STUB_VIBRATE, reduced=True)
        page.mouse.click(50, 50)
        page.evaluate("wmRewardFeedback.vibrate()")
        assert page.evaluate("window.__vib") == []
        browser.close()


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U977")
def test_no_vibrate_or_audio_support_raises_no_error(admin, live_server):
    init = (
        "delete Navigator.prototype.vibrate; delete navigator.vibrate;"
        "window.AudioContext = undefined; window.webkitAudioContext = undefined;"
    )
    with sync_playwright() as pw:
        browser, page, errors = _open(pw, live_server, admin, init=init)
        page.evaluate(
            "() => { wmRewardFeedback.vibrate(); wmRewardFeedback.setSound(true);"
            " wmRewardFeedback.play('pop'); }"
        )
        assert errors == []
        browser.close()
