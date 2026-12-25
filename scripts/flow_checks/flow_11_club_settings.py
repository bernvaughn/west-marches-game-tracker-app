"""Flow check 11: club admin settings and email.

As the club admin, open Club settings (/c/demo/accounts/settings/) and use
every control: save the time zone, save the weight settings, save/invalid/clear
the contact email, and send a test email. The page is run in three mail
configurations:

  A. RESEND_API_KEY unset, DEBUG=1        -> email on, but a test email cannot be sent
                                             (notice shown, Send disabled)
  B. dummy RESEND_API_KEY + closed proxy  -> email on, send cannot reach Resend
  C. no key, DEBUG=0                      -> email off

At each width (1280 and 390) every button, link, select and form on the page
is used, and each control is checked for a visible change, a 2xx/3xx server
answer and a clean console (no CSP violation). Results are checked, not just
that something happened: flash messages, input values kept after reload, the
disabled state of the recipient select and Send button, and the Recent test
emails table all have to match the configured mail state.

The email preferences page (/c/demo/mail/preferences/) is also checked as a
player: each toggle flips and survives a reload, at both widths.

No real mail is ever sent: run B routes Resend traffic to a closed proxy and
keeps at most one send per server, well under the 5-per-hour-per-club limit.

The script exits 1 on any problem. Bugs are filed separately as children of
epic 01a298e7-1e6b-79eb-9065-86c89930e14d (at most two).
"""

from __future__ import annotations

import argparse
import secrets
import sqlite3
import sys
import tempfile
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402

from scripts.flow_check_lib import (  # noqa: E402
    Recorder,
    fresh_demo_db,
    launch_browser,
    login,
    pass_two_factor_setup,
    poll,
    run_server,
)

FLOW = "11"
EPIC = "01a298e7-1e6b-79eb-9065-86c89930e14d"

BASE = "/c/demo"
SETTINGS_PATH = BASE + "/accounts/settings/"
CLUB_HOME_PATH = BASE + "/"
PREFERENCES_PATH = BASE + "/mail/preferences/"
CONTACT_PATH = BASE + "/mail/contact-email/"
TEST_PATH = BASE + "/mail/test-email/"

DUMMY_KEY = "re_dummy_flow_check_11"
CLOSED_PROXY = "http://127.0.0.1:9"

NEW_TIMEZONE = "America/New_York"
VALID_EMAIL = "guild-contact@example.com"
INVALID_EMAIL = "not-an-email-address"

WIDTHS = (1280, 390)
HEIGHTS = {1280: 800, 390: 844}

# Strings that must never leak into visible text (they are template/view
# internals, not user-facing copy).
HIDDEN_INTERNALS = ("RESEND_API_KEY", "ClubMailSettings", "contact_email")


@dataclass
class RunSpec:
    letter: str
    name: str
    env: dict[str, str]
    email_on: bool
    ignore_static_404: bool
    can_send: bool = True  # False: email on (DEBUG) but no RESEND_API_KEY


RUNS: tuple[RunSpec, ...] = (
    RunSpec(
        "a",
        "A: RESEND_API_KEY unset, DEBUG=1 (email on, no key)",
        {},
        True,
        False,
        can_send=False,
    ),
    RunSpec(
        "b",
        "B: dummy key + closed proxy (email on, send fails)",
        {
            "RESEND_API_KEY": DUMMY_KEY,
            "HTTPS_PROXY": CLOSED_PROXY,
            "ALL_PROXY": CLOSED_PROXY,
            "NO_PROXY": "127.0.0.1,localhost",
        },
        True,
        False,
    ),
    RunSpec(
        "c",
        "C: no key, DEBUG=0 (email off)",
        {
            "DJANGO_DEBUG": "0",
            "DJANGO_SECRET_KEY": secrets.token_urlsafe(24),
            "DJANGO_ALLOWED_HOSTS": "127.0.0.1",
        },
        False,
        True,
    ),
)


def card_with(page, contains_selector: str):
    """Return the .wm-card containing an element matching ``contains_selector``."""
    return page.locator(f".wm-card:has({contains_selector})").first


def post_status(page, path: str, locator, timeout: int = 5000) -> int:
    """Click ``locator`` and return the status of the POST response to ``path``."""
    with page.expect_response(
        lambda r: r.request.method == "POST" and r.url.endswith(path), timeout=timeout
    ) as info:
        locator.click()
    return info.value.status


def filter_problems(problems: list, ignore_static_404: bool) -> list:
    """Drop expected 400/403 responses (and static 404s in run C) from problems."""
    out = []
    for p in problems:
        low = p.lower()
        if low.startswith("http 400 ") and (CONTACT_PATH in low or TEST_PATH in low):
            continue
        if low.startswith("http 403 ") and SETTINGS_PATH in low:
            continue
        if ignore_static_404 and "/static/" in low:
            continue
        # Browser/htmx console noise from the two expected 400 form submissions.
        if ("status of 400" in low or "response status error code 400" in low) and (
            CONTACT_PATH in low or TEST_PATH in low or "failed to load resource" in low
        ):
            continue
        # Static 404 console noise in run C (no URL in the message).
        if ignore_static_404 and "status of 404" in low:
            continue
        # MIME-type refusals are the browser's reaction to those static 404s
        # (run C serves no static files); drop them together with the 404s.
        if ignore_static_404 and ("mime type" in low):
            continue
        out.append(p)
    return out


def check_width(server, width, spec, browser, password: str | None = None):
    """Run every control once at ``width``. Return controls and problems."""
    base_url = server.base_url
    settings = base_url + SETTINGS_PATH
    club_home = base_url + CLUB_HOME_PATH
    preferences = base_url + PREFERENCES_PATH
    ignore_static = spec.ignore_static_404

    ctx = browser.new_context(viewport={"width": width, "height": HEIGHTS[width]})
    if width < 576:
        # Below 576px each settings card starts closed; open them all on load.
        ctx.add_init_script(
            "window.addEventListener('load', () => document.querySelectorAll("
            "'[data-wm-phone-fold-toggle][aria-expanded=\"false\"]')"
            ".forEach((b) => b.click()));"
        )
    page = ctx.new_page()
    rec = Recorder()
    rec.attach(page)
    login(page, base_url, "admin", password)
    page.set_default_timeout(10_000)
    if "/two-factor/setup/" in page.url:
        pass_two_factor_setup(page)
        page.get_by_role("link", name="Continue", exact=True).click()
        poll(page, "!window.location.pathname.includes('/two-factor/')")

    save = page.locator("#club-settings-form .wm-save-bar button.btn-primary")

    def ctrl(control, expected, actual, ok=True, url=settings):
        rec.check(FLOW, url, control, expected, actual=actual, ok=ok)

    def section(name, fn):
        """Run one control group; a raised error becomes one failed control."""
        try:
            fn()
        except Exception as exc:  # report any section failure instead of aborting
            rec.check(
                FLOW,
                settings,
                f"section: {name}",
                "section completes without error",
                f"raised {type(exc).__name__}: {exc}",
                ok=False,
            )

    def save_settings(label, button=save, *, feature_message=""):
        status = post_status(page, SETTINGS_PATH, button)
        page.wait_for_load_state("networkidle")
        ctrl(f"{label} save", "302", status, ok=status == 302)
        flash = page.locator(".alert-success").filter(has_text="Club settings saved.")
        ctrl(
            f"{label} saved flash",
            "Club settings saved.",
            flash.all_text_contents(),
            ok=flash.first.is_visible(),
        )
        if feature_message:
            ctrl(
                f"{label} feature flash",
                feature_message,
                flash.all_text_contents(),
                ok=flash.filter(has_text=feature_message).first.is_visible(),
            )
        page.reload(wait_until="networkidle")

    def check_value(field, expected):
        value = field.input_value()
        ctrl(field.get_attribute("name"), expected, value, ok=value == expected)

    def check_switch(field, expected):
        value = field.is_checked()
        ctrl(field.get_attribute("name"), expected, value, ok=value == expected)

    def follow(link, label, expected_url=None):
        href = link.get_attribute("href")
        with page.expect_response(
            lambda response: (
                response.request.method == "GET" and response.request.is_navigation_request()
            ),
        ) as info:
            link.click()
        page.wait_for_load_state("networkidle")
        status = info.value.status
        ctrl(
            label,
            expected_url or f"GET {href} 2xx",
            f"{page.url}: HTTP {status}",
            ok=200 <= status < 300 and (expected_url is None or page.url == expected_url),
        )
        page.goto(settings, wait_until="networkidle")

    def assert_no_internals_visible():
        """Template/view internals must never reach rendered text."""
        visible = page.evaluate("document.body.innerText")
        leaked = [name for name in HIDDEN_INTERNALS if name in visible]
        ctrl(
            "no template internals in visible text",
            "none of " + ", ".join(HIDDEN_INTERNALS),
            "none" if not leaked else ", ".join(leaked),
            ok=not leaked,
        )

    # ---- 1. open the page ----
    def _open():
        resp = page.goto(settings, wait_until="networkidle")
        ok = resp is not None and resp.status < 400
        actual = f"HTTP {resp.status}" if resp is not None else "no response"
        ctrl("settings page loads", "2xx/3xx", actual, ok=ok)
        primary = page.locator("#club-settings-form button.btn-primary")
        if primary.count():
            primary_text = primary.first.inner_text().strip()
        else:
            primary_text = ""
        ctrl(
            "one primary button ('Save')",
            "1 button, text 'Save'",
            f"count={primary.count()} text={primary_text!r}",
            ok=primary.count() == 1 and primary_text == "Save",
        )
        assert_no_internals_visible()

    # ---- 2. initial state, computed from the run configuration ----
    def _initial_state():
        banner = page.locator('.wm-alert:has-text("Email is disabled")')
        banner_count = banner.count()
        expected_banners = 2 if not spec.email_on else 0  # one per mail card
        ctrl(
            "Email disabled banner",
            f"{expected_banners} banner(s) iff email is off",
            f"{banner_count} banner(s)",
            ok=banner_count == expected_banners,
        )

        blocked = not spec.email_on or not spec.can_send
        recipient_card = card_with(page, "#id_recipient")
        recipient = recipient_card.locator("#id_recipient")
        send_btn = recipient_card.locator("button[type=submit]")
        ctrl(
            "recipient select disabled state",
            "disabled iff email is off or cannot be sent",
            f"disabled={recipient.is_disabled()}",
            ok=recipient.is_disabled() == blocked,
        )
        ctrl(
            "Send button disabled state",
            "disabled iff email is off or cannot be sent",
            f"disabled={send_btn.is_disabled()}",
            ok=send_btn.is_disabled() == blocked,
        )
        notice = page.locator('.wm-alert:has-text("Test email unavailable")')
        expect_notice = spec.email_on and not spec.can_send
        ctrl(
            "Test email unavailable notice",
            "shown iff email is on but cannot be sent",
            f"{notice.count()} notice(s)",
            ok=(notice.count() == 1) == expect_notice,
        )
        unavailable_text = recipient_card.locator(
            ".text-danger:has-text('Test email is not available on this site.')"
        )
        ctrl(
            "no red repeat of the unavailable notice",
            "0 occurrences (the alert covers it)",
            f"{unavailable_text.count()} occurrence(s)",
            ok=unavailable_text.count() == 0,
        )

        options = recipient.locator("option")
        joined = " | ".join(options.all_text_contents()) if options.count() else ""
        ctrl(
            "recipient options are club admins",
            "gm@example.com listed, no players",
            joined,
            ok="gm@example.com" in joined and "alice@example.com" not in joined,
        )
        placeholder = "-- Select an admin --" in joined
        ctrl(
            "recipient placeholder option",
            "'-- Select an admin --'",
            "present" if placeholder else "missing",
            ok=placeholder,
        )
        selected = recipient.locator("option:checked")
        sel_text = selected.first.text_content() if selected.count() else ""
        ctrl(
            "recipient preselected",
            "placeholder or a club admin",
            sel_text,
            ok=sel_text == "-- Select an admin --" or "gm@example.com" in sel_text,
        )

    def _time_zone():
        field = page.locator("select[name=timezone]")
        field.select_option(NEW_TIMEZONE)
        save_settings("time zone")
        check_value(field, NEW_TIMEZONE)

    def _weight():
        field = page.locator("input[name=count_coin_weight]")
        checked = not field.is_checked()
        field.set_checked(checked)
        save_settings("weight")
        check_switch(field, checked)

    def _ability_scores():
        methods = [
            page.locator(f"#id_{name}_on") for name in ("roll", "array", "point_buy", "free")
        ]
        roll, array, *_ = methods
        array.check()
        roll.uncheck()
        budget = page.locator("#id_point_buy_budget")
        formula = page.locator("#id_roll_formula")
        budget.fill("30")
        formula.fill("3d6")
        save_settings("ability scores")
        check_switch(roll, False)
        check_value(budget, "30")
        check_value(formula, "3d6")
        saved_formula = page.get_by_text("Saved formula: 3d6.", exact=True)
        ctrl(
            "saved roll formula",
            "Saved formula: 3d6.",
            saved_formula.all_text_contents(),
            ok=saved_formula.is_visible(),
        )

        original = [field.is_checked() for field in methods]
        for field in methods:
            field.uncheck()
        zone = page.locator("select[name=timezone]")
        zone.select_option("UTC")
        status = post_status(page, SETTINGS_PATH, save)
        page.wait_for_load_state("networkidle")
        ctrl("all methods off", "200", status, ok=status == 200)
        for text in ("Nothing was saved", "Turn on at least one method."):
            visible = page.get_by_text(text, exact=True).first.is_visible()
            ctrl(text, "visible", visible, ok=visible)
        page.goto(settings, wait_until="networkidle")
        check_value(zone, NEW_TIMEZONE)
        for field, checked in zip(methods, original, strict=True):
            check_switch(field, checked)

    def _hit_points():
        radio = page.locator("input[name=hit_point_method]:not(:checked)").first
        value = radio.get_attribute("value")
        radio.check()
        save_settings("hit points")
        check_value(page.locator("input[name=hit_point_method]:checked"), value)

    def _rules_and_starting_level():
        edition = page.locator("#id_rules_edition")
        value = "2014" if edition.input_value() == "2024" else "2024"
        edition.select_option(value)
        level = page.locator("#id_starting_level")
        new_level = "2" if level.input_value() == "1" else "1"
        level.fill(new_level)
        required = page.locator("#id_require_starting_level")
        checked = not required.is_checked()
        required.set_checked(checked)
        save_settings("rules edition and starting level")
        check_value(edition, value)
        check_value(level, new_level)
        check_switch(required, checked)

    def _features():
        pets = page.locator("#id_feature_pets")
        use_pets = not pets.is_disabled()
        feature = pets if use_pets else page.locator("#id_feature_graveyard")
        label = "Pets" if use_pets else "The Fallen"
        for switch in page.locator("#features input[type=checkbox]").all():
            if switch.get_attribute("id") != feature.get_attribute("id"):
                disabled = switch.is_disabled()
                ctrl(
                    switch.get_attribute("name"),
                    "switch shown",
                    "disabled" if disabled else "enabled",
                    ok=switch.is_visible(),
                )

        if not feature.is_checked():
            feature.check()
            save_settings(f"enable {label}", feature_message=f"{label} on")
        check_switch(feature, True)

        if use_pets:
            percent = page.locator("#pets input[name=pet_sale_percent]")
            value = "50" if percent.input_value() != "50" else "60"
            percent.fill(value)
            save_settings("pet sale percent")
            check_value(percent, value)

        confirm = page.locator("#features-confirm")
        for cancel in (True, False):
            feature.uncheck()
            status = post_status(page, SETTINGS_PATH, save)
            page.wait_for_load_state("networkidle")
            ctrl(
                f"confirm turning off {label}",
                "200 and confirmation card",
                status,
                ok=status == 200 and confirm.is_visible(),
            )
            if cancel:
                confirm.get_by_role("link", name="Cancel").click()
                page.wait_for_load_state("networkidle")
                hidden = not confirm.is_visible()
                ctrl(
                    f"Cancel hides the confirm card for {label} (bug 01a299e6-02e2)",
                    "confirm card hidden",
                    "hidden" if hidden else "still visible",
                    ok=hidden,
                )
                # A reload here would re-POST the answer page, so use a fresh GET.
                page.goto(base_url + SETTINGS_PATH, wait_until="networkidle")
                check_switch(feature, True)
            else:
                save_settings(
                    f"disable {label}",
                    confirm.get_by_role("button", name="Turn off and save"),
                    feature_message=f"{label} off",
                )
                check_switch(feature, False)
        if use_pets:
            visible = page.locator("#pets").is_visible()
            ctrl("Pets card after turning off", "hidden", visible, ok=not visible)

    def _contact():
        contact = card_with(page, "#id_contact_email")
        field = contact.locator("#id_contact_email")
        button = contact.get_by_role("button", name="Save contact email")
        for value, status, text in (
            (VALID_EMAIL, 200, "Contact email saved."),
            (INVALID_EMAIL, 400, "Enter a valid email address."),
            ("", 400, "Enter an email, or use Remove."),
        ):
            if status == 400:
                # Reach server validation past the browser's email validation.
                field.evaluate("el => el.type = 'text'")
            field.fill(value)
            actual = post_status(page, CONTACT_PATH, button)
            result = contact.get_by_text(text, exact=True).first
            result.wait_for()
            ctrl(
                f"contact email {value or 'blank'}",
                f"HTTP {status} and {text}",
                actual,
                ok=actual == status and result.is_visible(),
            )
            page.goto(settings, wait_until="networkidle")
            check_value(field, VALID_EMAIL)
        page.once("dialog", lambda dialog: dialog.accept())
        remove = contact.get_by_role("button", name="Remove contact email")
        actual = post_status(page, CONTACT_PATH, remove)
        result = contact.get_by_text("Contact email removed.", exact=True).first
        result.wait_for()
        ctrl(
            "contact email remove",
            "HTTP 200 and Contact email removed.",
            actual,
            ok=actual == 200 and result.is_visible(),
        )
        page.goto(settings, wait_until="networkidle")
        check_value(field, "")

    def _send():
        card = card_with(page, "#id_recipient")
        recipient = card.locator("#id_recipient")
        button = card.get_by_role("button", name="Send test email")
        gm_value = recipient.locator('option:has-text("gm@example.com")').first.get_attribute(
            "value"
        )
        rows = card.locator("tbody tr")
        before = rows.count()
        if not spec.email_on or not spec.can_send:
            response = page.request.post(
                base_url + TEST_PATH,
                form={"recipient": gm_value if spec.email_on else ""},
                headers={
                    "X-CSRFToken": card.locator("input[name=csrfmiddlewaretoken]").input_value(),
                    "Referer": settings,
                },
            )
            page.reload(wait_until="networkidle")
            ctrl(
                "disabled test email POST",
                "refused and no new row",
                f"HTTP {response.status}, rows={rows.count()}",
                ok=response.status == 400 and rows.count() == before,
            )
            return

        recipient.select_option("")
        status = post_status(page, TEST_PATH, button)
        error = card.get_by_text("Select a recipient.", exact=True)
        error.wait_for()
        ctrl(
            "send with no recipient",
            "400 and visible error",
            status,
            ok=status == 400 and error.is_visible(),
        )

        recipient.select_option(gm_value)
        with page.expect_response(
            lambda response: response.request.method == "POST" and response.url.endswith(TEST_PATH)
        ) as info:
            button.click()
        response = info.value
        page.wait_for_load_state("networkidle")
        rows.first.wait_for()
        failed = card.locator(".alert-danger").filter(has_text="Failed")
        failed_text = failed.first.inner_text() if failed.count() else ""
        sent = card.locator(".alert-success").filter(has_text="Sent").count()
        busy = not failed_text and rows.count() == before + 1

        deadline = monotonic() + 5
        while rows.first.locator("td").nth(2).inner_text().strip() == "Sending":
            if monotonic() >= deadline:
                break
            page.reload(wait_until="domcontentloaded")
            page.wait_for_timeout(200)

        _, address, state, reason = [
            text.strip() for text in rows.first.locator("td").all_text_contents()
        ]
        ctrl(
            "recent tests row matches the send result",
            "one new Queued/Failed row for gm@example.com with the same network error",
            f"HTTP {response.status}, rows={rows.count()}, {address}, {state}, {reason}",
            ok=response.status == 200
            and rows.count() == before + 1
            and address == "gm@example.com"
            and state in {"Queued", "Failed"}
            and reason.startswith("network:")
            and (busy or reason in failed_text)
            and not sent,
        )
        if busy:
            # The HTMX response is only the card. A message queued for the
            # next full-page GET does not give feedback to the original click.
            ctrl(
                "busy send result",
                "visible 'already being sent' result",
                "no card result",
                ok="already being sent" in response.text(),
            )
        else:
            ctrl(
                "send result",
                "Failed with a network error",
                failed_text,
                ok="network:" in failed_text and not sent,
            )

    def _links():
        follow(page.locator("a.wm-back-link").first, "back link", club_home)
        follow(
            page.locator(".wm-save-bar").get_by_role("link", name="Cancel"),
            "save bar Cancel",
            club_home,
        )
        follow(
            page.locator("main").get_by_role("link", name="Starting equipment templates"),
            "starting equipment templates",
        )
        for link in page.locator("#other-settings a").all():
            follow(link, link.inner_text())
        for label in ("Transfer this club", "Export this club", "Archive this club"):
            link = page.get_by_role("link", name=label, exact=True)
            if link.count():
                follow(link, label)
        plans = page.locator("#features a").filter(has_text="See the plans")
        for link in plans.all():
            follow(link, "See the plans")
        assert_no_internals_visible()

    # ---- 8. email preferences as a player ----
    def _preferences():
        # Log the player in on a fresh context/page within this section.
        player_ctx = browser.new_context(viewport={"width": width, "height": HEIGHTS[width]})
        player_page = player_ctx.new_page()
        player_rec = Recorder()
        player_rec.attach(player_page)
        player_page.set_default_timeout(10_000)
        login(player_page, base_url, "player", password)

        def pctrl(control, expected, actual, ok=True, url=preferences):
            player_rec.check(FLOW, url, control, expected, actual=actual, ok=ok)

        resp = player_page.goto(preferences, wait_until="networkidle")
        pctrl(
            "preferences page loads as player",
            "2xx/3xx",
            f"HTTP {resp.status}" if resp is not None else "no response",
            ok=resp is not None and resp.status < 400,
        )

        def kind_card(label):
            return player_page.locator(f".wm-card:has(h2.wm-card-title:has-text('{label}'))").first

        for label in ("Session reminders", "Session notices (canceled/changed)", "Newsletter"):
            card = kind_card(label)
            if label == "Newsletter" and not card.count():
                continue
            for button_text, state, action in (
                ("Turn off", "Off", "disabled"),
                ("Turn on", "On", "enabled"),
            ):
                status = post_status(
                    player_page, PREFERENCES_PATH, card.get_by_role("button", name=button_text)
                )
                player_page.wait_for_load_state("networkidle")
                flash = player_page.get_by_text(f"{label} {action}.", exact=True)
                pctrl(
                    f"{label} {button_text}",
                    "302 and success flash",
                    status,
                    ok=status == 302 and flash.first.is_visible(),
                )
                player_page.reload(wait_until="networkidle")
                badge = card.locator(".wm-badge").inner_text().strip()
                pctrl(f"{label} after reload", state, badge, ok=badge == state)

        # Always-on kinds have no toggle button.
        for kind_label in ("Welcome email", "Password reset email"):
            card = kind_card(kind_label)
            pctrl(
                f"{kind_label} has no toggle button",
                "0 buttons",
                f"{card.locator('form button').count()} button(s)",
                ok=card.locator("form button").count() == 0,
            )

        # Back link returns to the club home. club_home itself redirects a
        # player who is neither GM nor club admin to the player dashboard,
        # which is by design.
        back_href = player_page.locator("a.wm-back-link").first.get_attribute("href")
        pctrl(
            "preferences back link points at club home",
            CLUB_HOME_PATH,
            back_href,
            ok=back_href == CLUB_HOME_PATH,
        )
        player_page.locator("a.wm-back-link").first.click()
        player_page.wait_for_load_state("networkidle")
        dashboard = base_url + "/c/demo/accounts/dashboard/"
        pctrl(
            "preferences back link lands at club home or player dashboard",
            "club home (players are redirected to the dashboard)",
            player_page.url,
            ok=player_page.url in (club_home, dashboard),
        )

        unfiltered = filter_problems(player_rec.problems(), ignore_static)
        problems_total = len(unfiltered)
        controls_total = player_rec.controls_tried
        print(
            f"preferences @{width}: {controls_total} control(s) tried, {problems_total} problem(s)"
        )
        for p in unfiltered:
            print(f"  - {p}")
        player_ctx.close()
        return controls_total, unfiltered

    # ---- 9. 390-wide layout: no sideways scroll, buttons reachable ----
    def _layout():
        overflow = page.evaluate(
            "document.documentElement.scrollWidth > document.documentElement.clientWidth"
        )
        ctrl(
            "no horizontal scroll @390",
            "scrollWidth <= clientWidth",
            str(overflow),
            ok=not overflow,
        )
        for contains, label in (
            (".wm-save-bar", "Save (club settings)"),
            ("#id_contact_email", "Save contact email"),
            ("#id_recipient", "Send test email"),
        ):
            if contains == ".wm-save-bar":
                btn = page.locator(".wm-save-bar button.btn-primary").first
            else:
                btn = card_with(page, contains).locator("button[type=submit]").first
            ctrl(
                f"{label} button reachable @390",
                "button present and visible",
                f"count={btn.count()} visible={btn.is_visible()}",
                ok=btn.count() >= 1 and btn.is_visible(),
            )

    section("page open", _open)
    section("initial state", _initial_state)
    section("time zone", _time_zone)
    section("weight", _weight)
    section("contact email", _contact)
    section("send test email", _send)
    section("ability scores", _ability_scores)
    section("hit points", _hit_points)
    section("rules and starting level", _rules_and_starting_level)
    section("features", _features)
    section("links", _links)
    if width == 390:
        section("layout @390", _layout)

    # Preferences are checked once per run, at the current width.
    ctx.close()
    p_controls, p_problems = _preferences()

    unfiltered = filter_problems(rec.problems(), ignore_static)
    return {
        "controls": rec.controls_tried + p_controls,
        "problems": unfiltered + [f"[preferences @{width}] {p}" for p in p_problems],
    }


def check_player_403(server, browser, width, password: str | None = None):
    """One extra check: a non-admin player gets 403 on the settings page."""
    base_url = server.base_url
    settings = base_url + SETTINGS_PATH
    ctx = browser.new_context(viewport={"width": width, "height": HEIGHTS[width]})
    page = ctx.new_page()
    rec = Recorder()
    rec.attach(page)
    login(page, base_url, "player", password)
    resp = page.goto(settings, wait_until="networkidle")
    ok = resp is not None and resp.status == 403
    rec.check(
        FLOW,
        settings,
        "player (non-admin) gets 403",
        "403",
        actual=(f"HTTP {resp.status}" if resp is not None else "no response"),
        ok=ok,
    )
    ctx.close()
    unfiltered = [
        p
        for p in rec.problems()
        if not (p.startswith("http 403 ") and SETTINGS_PATH in p) and "status of 403" not in p
    ]
    return rec.controls_tried, unfiltered


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Flow check 11: club admin settings and email.")
    parser.add_argument(
        "--runs",
        default="a,b,c",
        help="comma-separated run letters to run (default: all)",
    )
    args = parser.parse_args(argv)
    wanted = {run.strip().lower() for run in args.runs.split(",") if run.strip()}
    specs = [r for r in RUNS if r.letter in wanted]
    if not specs:
        print("flow check 11: no runs selected")
        return 2

    # This sandbox's greenlet/Playwright combination drops exception
    # tracebacks across greenlet switches (a bare
    # "TypeError: 'str' object is not callable" from browser launch). A
    # no-op trace callback yields often enough to keep the driver pipeline
    # flowing; it is inert in environments where sync Playwright works.
    import greenlet

    greenlet.settrace(lambda *args: None)

    problems_total = 0
    controls_total = 0

    print(f"flow check {FLOW}: club admin settings and email ({SETTINGS_PATH})")
    print(f"runs: {', '.join(s.name for s in specs)}")

    with tempfile.TemporaryDirectory(prefix="flow11-") as work_dir, sync_playwright() as pw:
        browser, browser_name = launch_browser(pw)
        browser_label = f"{browser_name} {browser.version}"
        print(f"browser: {browser_label}")
        try:
            seed = Path(work_dir) / "seed.sqlite3"
            seed_env = fresh_demo_db(seed)
            for spec in specs:
                for width in WIDTHS:
                    db_path = Path(work_dir) / f"{spec.letter}-{width}.sqlite3"
                    # Include committed changes still in SQLite's WAL after seeding.
                    with (
                        closing(sqlite3.connect(seed)) as source,
                        closing(sqlite3.connect(db_path)) as target,
                    ):
                        source.backup(target)
                    env = {
                        **seed_env,
                        **spec.env,
                        "DATABASE_PATH": str(db_path),
                        "DJANGO_CACHE_LOCATION": str(
                            Path(work_dir) / f"cache-{spec.letter}-{width}"
                        ),
                    }
                    password = env.get("DEMO_PASSWORD")
                    label = f"{spec.letter.upper()}: {spec.name} @{width}"
                    try:
                        with run_server(env) as server:
                            res = check_width(server, width, spec, browser, password=password)
                            problems_total += len(res["problems"])
                            controls_total += res["controls"]
                            print(
                                f"{label}: {res['controls']} control(s) tried, "
                                f"{len(res['problems'])} problem(s)"
                            )
                            for p in res["problems"]:
                                print(f"  - {p}")
                            if spec.letter == "a" and width == 1280:
                                n_c, probs_c = check_player_403(
                                    server, browser, width, password=password
                                )
                                problems_total += len(probs_c)
                                controls_total += n_c
                                print(
                                    f"player 403 check: {n_c} control(s), {len(probs_c)} problem(s)"
                                )
                                for p in probs_c:
                                    print(f"  - {p}")
                    except RuntimeError as exc:
                        problems_total += 1
                        print(f"{label}: SERVER DID NOT BOOT: {exc}")
                        if spec.letter == "c":
                            print("run C is best effort; continuing with the other runs")
        finally:
            browser.close()

    print()
    print(f"browser: {browser_label}")
    print(f"total: {controls_total} control(s) tried, {problems_total} problem(s)")
    if not problems_total:
        print("no suspects confirmed; every control behaved as expected")

    return 1 if problems_total > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
