"""Browser-free tests for the pure helpers in scripts/flow_checks/flow_7_gm.py."""

import pytest

from scripts.flow_checks.flow_7_gm import (
    batch_text,
    expected_for,
    filter_expected,
    money,
    pk_in,
)


def test_money_reads_coins_with_commas_and_no_match():
    assert money("COINS 57 gp") == 57
    assert money("COINS 1,250 gp") == 1250
    assert money("COINS 0 gp") == 0
    assert money("no coins here") is None
    assert money("") is None
    assert money("COINS 57") is None  # missing 'gp'


def test_filter_expected_drops_matching_problems_keeps_others():
    problems = [
        "http 403 http://localhost:1234/c/demo/accounts/messages/",
        "console error: Failed to load resource: the server responded with a status of 403 ()",
        "http 403 http://localhost:1234/c/demo/other/page/",
        "console error: something else broke",
        "csp violation: script-src",
    ]
    expected = [
        "http 403 http://localhost:1234/c/demo/accounts/messages/",
    ]
    filtered = filter_expected(problems, expected)
    # The exact URL+status match is dropped.
    assert "http 403 http://localhost:1234/c/demo/accounts/messages/" not in filtered
    # The console error for the same 403 is NOT dropped (different text).
    assert (
        "console error: Failed to load resource: the server responded with a status of 403 ()"
        in filtered
    )
    # A different 403 URL is kept.
    assert "http 403 http://localhost:1234/c/demo/other/page/" in filtered
    # Other errors are kept.
    assert "console error: something else broke" in filtered
    assert "csp violation: script-src" in filtered


def test_expected_for_builds_url_status_match():
    assert expected_for(403, "http://localhost:1", "/c/demo/foo/") == [
        "http 403 http://localhost:1/c/demo/foo/",
        "the server responded with a status of 403",
    ]
    assert expected_for(500, "http://localhost:1", "/c/demo/foo/") == [
        "http 500 http://localhost:1/c/demo/foo/",
        "the server responded with a status of 500",
    ]
    assert expected_for(200, "http://localhost:1", "/c/demo/foo/") == []


def test_filter_expected_keeps_other_403_and_500_on_same_url():
    problems = [
        "http 403 http://localhost:1/c/demo/foo/",
        "http 403 http://localhost:1/c/demo/bar/",
        "http 500 http://localhost:1/c/demo/foo/",
        "console error: Failed to load resource: status 500",
    ]
    expected = expected_for(403, "http://localhost:1", "/c/demo/foo/")
    filtered = filter_expected(problems, expected)
    # The deliberate 403 on foo/ is dropped.
    assert "http 403 http://localhost:1/c/demo/foo/" not in filtered
    # A 403 on a different URL survives.
    assert "http 403 http://localhost:1/c/demo/bar/" in filtered
    # A 500 on the same URL survives (bare URL would have hidden it).
    assert "http 500 http://localhost:1/c/demo/foo/" in filtered
    # Other console errors survive.
    assert "console error: Failed to load resource: status 500" in filtered


def test_filter_expected_empty_expected_returns_all():
    problems = ["http 403 http://example.com/", "console error: boom"]
    assert filter_expected(problems, []) == problems
    assert filter_expected(problems, None) == problems


def test_batch_text_returns_js_expression_for_n_grants():
    assert "Batch: 1 grant" in batch_text(1)
    assert "Batch: 2 grants" in batch_text(2)
    assert batch_text(1) != batch_text(2)
    # The expression should be a valid JS snippet.
    expr = batch_text(1)
    assert expr.startswith("((document.querySelector")
    assert ".includes(" in expr


def test_batch_text_output_for_1_and_2_grants():
    """Read the function first - this documents the expected output format."""
    # For 1 grant: "Batch: 1 grant"
    # For 2 grants: "Batch: 2 grants" (plural)
    assert batch_text(1) == (
        "((document.querySelector('#app-modal .modal-footer')||{}).innerText||'')"
        ".includes('Batch: 1 grant')"
    )
    assert batch_text(2) == (
        "((document.querySelector('#app-modal .modal-footer')||{}).innerText||'')"
        ".includes('Batch: 2 grants')"
    )


def test_pk_in_reads_the_request_id_from_a_reward_link():
    assert pk_in("/c/demo/rewards/requests/12/grant/") == "12"
    assert pk_in("/c/demo/rewards/requests/3/decline/") == "3"
    assert pk_in("/c/demo/accounts/messages/") == ""
    assert pk_in(None) == ""


@pytest.mark.story("U986")
def test_coin_reader_ignores_full_unit_name():
    from scripts.flow_checks.flow_7_gm import money

    for text in ("COINS 60 gpgold pieces", "COINS 60 gp\ngold pieces", "COINS 60 gp"):
        assert money(text) == 60
