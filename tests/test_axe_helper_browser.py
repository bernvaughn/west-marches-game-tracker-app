"""Browser checks for the axe helper. Run with ``-m browser``."""

import pytest

from tests.axe import assert_no_axe_violations, axe_violations
from tests.browser import open_page, session_cookie

pytestmark = [pytest.mark.browser, pytest.mark.story("U893")]

BAD = "document.body.insertAdjacentHTML('beforeend', '<button id=\"axe-probe-bad\"></button>')"


def test_reports_a_known_bad_node(transactional_db, live_server, player):
    from playwright.sync_api import sync_playwright

    session = session_cookie(player)
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, session, "/")
        page.evaluate(BAD)
        found = axe_violations(page, ["button-name"])
        browser.close()
    assert len(found) == 1
    assert [n["target"] for n in found[0]["nodes"]] == [["#axe-probe-bad"]]


def test_passes_a_rule_the_page_meets(transactional_db, live_server, player):
    from playwright.sync_api import sync_playwright

    session = session_cookie(player)
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, session, "/")
        rules = ["html-has-lang", "document-title"]
        found = axe_violations(page, rules)
        assert_no_axe_violations(page, rules)
        browser.close()
    assert found == []


def test_assert_names_rule_target_and_html(transactional_db, live_server, player):
    from playwright.sync_api import sync_playwright

    session = session_cookie(player)
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, session, "/")
        page.evaluate(BAD)
        with pytest.raises(BaseException) as err:
            assert_no_axe_violations(page, ["button-name"])
        browser.close()
    text = str(err.value)
    assert "button-name" in text
    assert "#axe-probe-bad" in text
    assert '<button id="axe-probe-bad">' in text
