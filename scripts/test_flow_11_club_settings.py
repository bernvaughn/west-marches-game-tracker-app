"""Browser-free tests for flow check 11 (club admin settings and email).

Helper tests exercise ``filter_problems`` from the flow script. The
Django-level tests drive the real views with the test client: the three mail
modes for the club settings page, contact-email save/invalid/clear, a test
send with no key (400, no mail row), the player 403 on settings, and the
email preferences page. No browser is started and no mail is sent.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing

import httpx
import pytest
from bs4 import BeautifulSoup
from django.test import override_settings
from django.urls import reverse

from accounts.models import Membership
from mail.models import EmailMessage
from scripts.flow_checks.flow_11_club_settings import filter_problems

pytestmark = pytest.mark.django_db

CONTACT_PATH_NAME = "mail:contact_email"
TEST_PATH_NAME = "mail:test_email"
SETTINGS_PATH_NAME = "accounts:club_settings"
PREFERENCES_PATH_NAME = "mail:preferences"
CLUB_HOME_NAME = "club_home"

VALID_EMAIL = "guild-contact@example.com"
INVALID_EMAIL = "not-an-email-address"
DUMMY_KEY = "re_dummy_flow_check_11"


def _club_admin_client(club, club_admin, login):
    return login(club_admin)


def _parse(content: bytes) -> BeautifulSoup:
    return BeautifulSoup(content, "html.parser")


def _recipient_select(soup: BeautifulSoup):
    return soup.find("select", id="id_recipient")


def _send_button(soup: BeautifulSoup):
    card = soup.find(id="id_recipient").find_parent(class_="wm-card")
    return card.find("button", type="submit")


# ---------------------------------------------------------------------------
# Pure helper tests (browser-free)
# ---------------------------------------------------------------------------


def test_filter_problems_drops_expected_400_and_403():
    settings = "/c/demo/accounts/settings/"
    contact = "/c/demo/mail/contact-email/"
    test = "/c/demo/mail/test-email/"
    problems = [
        f"http 400 127.0.0.1:8000{contact}",
        f"http 400 127.0.0.1:8000{test}",
        f"http 403 127.0.0.1:8000{settings}",
        "http 404 127.0.0.1:8000/static/css/app.css",
        "http 500 127.0.0.1:8000/broken",
        "console error: TypeError: undefined",
    ]
    kept = filter_problems(problems, ignore_static_404=True)
    assert kept == [
        "http 500 127.0.0.1:8000/broken",
        "console error: TypeError: undefined",
    ]


def test_filter_problems_keeps_static_404_outside_run_c():
    problems = ["http 404 127.0.0.1:8000/static/css/app.css"]
    assert filter_problems(problems, ignore_static_404=False) == problems
    assert filter_problems(problems, ignore_static_404=True) == []


# ---------------------------------------------------------------------------
# Django-client tests of the three mail modes (no browser)
# ---------------------------------------------------------------------------


@override_settings(MAIL_ENABLED=True, RESEND_API_KEY="")
def test_settings_mode_a_email_on_no_key(club, club_admin, login):
    """Email on but unusable: no banner, unavailable notice, Send disabled."""
    client = _club_admin_client(club, club_admin, login)
    url = reverse(SETTINGS_PATH_NAME, args=[club.slug])
    r = client.get(url)
    assert r.status_code == 200
    soup = _parse(r.content)
    text = soup.get_text()
    assert "Email is disabled" not in text
    # One message: the unavailable alert appears exactly once.
    assert text.count("Test email unavailable") == 1
    assert _recipient_select(soup).has_attr("disabled")
    assert _send_button(soup).has_attr("disabled")


@override_settings(MAIL_ENABLED=True, RESEND_API_KEY=DUMMY_KEY)
def test_settings_mode_b_email_on_can_send(club, club_admin, login):
    """Email on and usable: no banner, no notice, Send enabled."""
    client = _club_admin_client(club, club_admin, login)
    url = reverse(SETTINGS_PATH_NAME, args=[club.slug])
    r = client.get(url)
    assert r.status_code == 200
    soup = _parse(r.content)
    assert "Email is disabled" not in soup.get_text()
    assert "Test email unavailable" not in soup.get_text()
    assert not _recipient_select(soup).has_attr("disabled")
    assert not _send_button(soup).has_attr("disabled")


@override_settings(MAIL_ENABLED=False, RESEND_API_KEY="")
def test_settings_mode_c_email_off(club, club_admin, login):
    """Email off: disabled banner on both mail cards, Send disabled."""
    client = _club_admin_client(club, club_admin, login)
    url = reverse(SETTINGS_PATH_NAME, args=[club.slug])
    r = client.get(url)
    assert r.status_code == 200
    soup = _parse(r.content)
    text = soup.get_text()
    assert text.count("Email is disabled") == 2
    assert "Test email unavailable" not in text
    assert _recipient_select(soup).has_attr("disabled")
    assert _send_button(soup).has_attr("disabled")


def test_player_gets_403_on_settings(club, player, login):
    client = login(player)
    url = reverse(SETTINGS_PATH_NAME, args=[club.slug])
    r = client.get(url)
    assert r.status_code == 403


@override_settings(MAIL_ENABLED=True, RESEND_API_KEY="")
def test_contact_email_save_invalid_remove(club, club_admin, login):
    client = _club_admin_client(club, club_admin, login)
    url = reverse(CONTACT_PATH_NAME, args=[club.slug])

    # Valid address: saved, rendered plainly (no raw template braces).
    r = client.post(url, {"contact_email": VALID_EMAIL}, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    content = r.content.decode()
    assert "Contact email saved." in content
    assert VALID_EMAIL in content
    assert "{{" not in content and "}}" not in content

    # The saved value survives a reload.
    settings_url = reverse(SETTINGS_PATH_NAME, args=[club.slug])
    r = client.get(settings_url)
    soup = _parse(r.content)
    assert soup.find("input", id="id_contact_email").get("value") == VALID_EMAIL

    # Invalid address: 400 with the server error text.
    r = client.post(url, {"contact_email": INVALID_EMAIL}, HTTP_HX_REQUEST="true")
    assert r.status_code == 400
    assert "Enter a valid email address." in r.content.decode()

    # Blank save is refused and changes nothing.
    r = client.post(url, {"contact_email": ""}, HTTP_HX_REQUEST="true")
    assert r.status_code == 400
    assert "Enter an email, or use Remove." in r.content.decode()

    # Remove clears it.
    r = client.post(url, {"action": "remove"}, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    assert "Contact email removed." in r.content.decode()
    assert _parse(r.content).find("input", id="id_contact_email").get("value") == ""


@override_settings(MAIL_ENABLED=True, RESEND_API_KEY="")
def test_test_email_with_no_key_is_refused_and_writes_no_row(club, club_admin, login):
    client = _club_admin_client(club, club_admin, login)
    url = reverse(TEST_PATH_NAME, args=[club.slug])
    gm = Membership.objects.filter(club=club, is_club_admin=True).first()
    assert gm is not None
    before = EmailMessage.objects.filter(kind="test").count()
    r = client.post(url, {"recipient": gm.pk})
    assert r.status_code == 400
    assert EmailMessage.objects.filter(kind="test").count() == before


@override_settings(MAIL_ENABLED=True, RESEND_API_KEY="")
def test_test_email_no_recipient(club, club_admin, login):
    client = _club_admin_client(club, club_admin, login)
    url = reverse(TEST_PATH_NAME, args=[club.slug])
    r = client.post(url, {})
    assert r.status_code == 400
    assert "Select a recipient." in r.content.decode()


# ---------------------------------------------------------------------------
# Email preferences as a player
# ---------------------------------------------------------------------------


def _kind_card(soup: BeautifulSoup, label: str):
    for card in soup.select(".wm-card"):
        title = card.find("h2", class_="wm-card-title")
        if title and title.get_text(strip=True) == label:
            return card
    return None


@pytest.mark.story("U307")
@pytest.mark.parametrize(
    ("kind", "label"),
    [
        ("reminder", "Session reminders"),
        ("notice", "Session notices (canceled/changed)"),
        ("newsletter", "Newsletter"),
    ],
)
def test_preferences_toggle_flips_and_survives_reload(club, player, login, kind, label):
    client = login(player)
    url = reverse(PREFERENCES_PATH_NAME, args=[club.slug])

    r = client.get(url)
    assert r.status_code == 200
    soup = _parse(r.content)
    assert _kind_card(soup, "Session reminders") is not None
    assert _kind_card(soup, "Session notices (canceled/changed)") is not None

    for enabled, badge, action in (("off", "Off", "disabled"), ("on", "On", "enabled")):
        r = client.post(url, {"kind": kind, "enabled": enabled}, follow=True)
        assert r.redirect_chain == [(url, 302)]
        assert f"{label} {action}." in _parse(r.content).get_text()
        soup = _parse(client.get(url).content)
        assert _kind_card(soup, label).select_one(".wm-badge").get_text(strip=True) == badge

    # The back link returns to the club home.
    back = soup.find("a", class_="wm-back-link")
    assert back is not None
    assert back.get("href") == reverse(CLUB_HOME_NAME, args=[club.slug])


def test_preferences_always_on_kinds_have_no_button(club, player, login):
    client = login(player)
    url = reverse(PREFERENCES_PATH_NAME, args=[club.slug])
    r = client.get(url)
    assert r.status_code == 200
    soup = _parse(r.content)
    # Always-on kinds render a badge but no toggle form/button.
    for label in ("Welcome email", "Password reset email"):
        card = _kind_card(soup, label)
        assert card is not None
        assert card.find("span", class_="wm-badge").get_text(strip=True) == "Always on"
        assert card.find("button") is None
    # Only the four optional kinds have toggle buttons (inside their cards).
    assert len(soup.select(".wm-card button[type=submit]")) == 4


# ---------------------------------------------------------------------------
# Browser-free test: the seeded demo password reaches login()
# ---------------------------------------------------------------------------


class _FakeServer:
    """Minimal stand-in for the :class:`Server` returned by :func:`run_server`."""

    base_url = "http://127.0.0.1:1"

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _FakeBrowser:
    """Minimal stand-in for a Playwright browser; no real browser is started."""

    version = "test"

    def new_context(self, **kwargs):
        return self

    def new_page(self):
        return self

    def close(self):
        pass


class _FakePlaywright:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_seeded_password_reaches_login(monkeypatch):
    """main() reads env["DEMO_PASSWORD"] and passes it to login() for both roles.

    check_width() and check_player_403() receive the seeded password and forward
    it to login() (admin and player). No browser and no database are needed.
    """
    from scripts.flow_checks import flow_11_club_settings as mod

    captured: dict[str, str | None] = {}

    def fake_check_width(server, width, spec, browser, password=None):
        captured["check_width"] = password
        return {"controls": 0, "problems": []}

    def fake_check_player_403(server, browser, width, password=None):
        captured["check_player_403"] = password
        return 0, []

    def seed(path):
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE demo_seed (id INTEGER)")
        return {"DEMO_PASSWORD": "seeded-random-pw-123"}

    monkeypatch.setattr(mod, "fresh_demo_db", seed)
    monkeypatch.setattr(mod, "run_server", lambda env: _FakeServer())
    monkeypatch.setattr(mod, "launch_browser", lambda pw: (_FakeBrowser(), "chromium"))
    monkeypatch.setattr(mod, "check_width", fake_check_width)
    monkeypatch.setattr(mod, "check_player_403", fake_check_player_403)
    monkeypatch.setattr(mod, "sync_playwright", lambda: _FakePlaywright())

    rc = mod.main(argv=["--runs", "a"])

    assert rc == 0
    assert captured["check_width"] == "seeded-random-pw-123"
    assert captured["check_player_403"] == "seeded-random-pw-123"


def _main_form_payload(soup):
    form = soup.select_one("#club-settings-form")
    data = {}
    for field in form.select("input[name], select[name]"):
        if field.has_attr("disabled"):
            continue
        if field.get("type") in {"checkbox", "radio"} and not field.has_attr("checked"):
            continue
        if field.name == "select":
            option = field.select_one("option[selected]") or field.select_one("option")
            data[field["name"]] = option["value"]
        else:
            data[field["name"]] = field.get("value", "on")
    return data


@pytest.mark.story("U655")
def test_club_settings_save_time_zone(club, club_admin, login):
    client = _club_admin_client(club, club_admin, login)
    url = reverse(SETTINGS_PATH_NAME, args=[club.slug])
    soup = _parse(client.get(url).content)
    save = soup.select("#club-settings-form button.btn-primary")
    assert [button.get_text(strip=True) for button in save] == ["Save"]
    data = _main_form_payload(soup)
    assert data["form"] == "all"
    assert client.post(url, {**data, "timezone": "America/New_York"}).status_code == 302
    assert _main_form_payload(_parse(client.get(url).content))["timezone"] == "America/New_York"


@pytest.mark.story("U734")
def test_ability_scores_save_and_reject_all_methods_off(club, club_admin, login):
    client = _club_admin_client(club, club_admin, login)
    url = reverse(SETTINGS_PATH_NAME, args=[club.slug])
    data = _main_form_payload(_parse(client.get(url).content))
    data.update(array_on="on", point_buy_budget="30", roll_formula="3d6")
    data.pop("roll_on", None)
    assert client.post(url, data).status_code == 302

    soup = _parse(client.get(url).content)
    saved = _main_form_payload(soup)
    assert "roll_on" not in saved
    assert saved["array_on"] == "on"
    assert saved["point_buy_budget"] == "30"
    assert saved["roll_formula"] == "3d6"
    assert "Saved formula: 3d6." in soup.get_text()

    methods = ("roll_on", "array_on", "point_buy_on", "free_on")
    invalid = {field: value for field, value in saved.items() if field not in methods}
    invalid["timezone"] = "America/New_York"
    response = client.post(url, invalid)
    assert response.status_code == 200
    assert "Nothing was saved" in response.content.decode()
    assert "Turn on at least one method." in response.content.decode()
    reloaded = _main_form_payload(_parse(client.get(url).content))
    for field in (*methods, "timezone"):
        assert reloaded.get(field) == saved.get(field)


@pytest.mark.story("U741")
def test_hit_point_method_survives_reload(club, club_admin, login):
    client = _club_admin_client(club, club_admin, login)
    url = reverse(SETTINGS_PATH_NAME, args=[club.slug])
    soup = _parse(client.get(url).content)
    data = _main_form_payload(soup)
    other = soup.select_one("input[name=hit_point_method]:not([checked])")["value"]
    assert client.post(url, {**data, "hit_point_method": other}).status_code == 302
    assert _main_form_payload(_parse(client.get(url).content))["hit_point_method"] == other


@pytest.mark.story("E11")
@override_settings(MAIL_ENABLED=True, RESEND_API_KEY=DUMMY_KEY)
def test_failed_test_email_agrees_with_recent_row(club, club_admin, login, monkeypatch):
    def fail_post(*args, **kwargs):
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(httpx.Client, "post", fail_post)
    client = _club_admin_client(club, club_admin, login)
    recipient = club_admin.memberships.get(club=club)
    response = client.post(
        reverse(TEST_PATH_NAME, args=[club.slug]),
        {"recipient": recipient.pk},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    card = _parse(response.content)
    assert card.select_one(".alert-danger .wm-alert-title").get_text(strip=True) == "Failed"
    assert not card.select(".alert-success")
    settings = _parse(client.get(reverse(SETTINGS_PATH_NAME, args=[club.slug])).content)
    for rendered in (card, settings):
        rows = rendered.select(".wm-card:has(#id_recipient) tbody tr")
        assert len(rows) == 1
        _, address, state, reason = [cell.get_text(strip=True) for cell in rows[0].select("td")]
        assert address == club_admin.email
        assert state == "Queued"
        assert reason == "network: ConnectError"
        assert reason in card.select_one(".alert-danger").get_text()
