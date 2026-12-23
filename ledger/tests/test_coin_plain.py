import pytest

from ledger.tests.helpers import coin_plain

OLD = '<span class="coin coin-gp">5 gp</span>'
NEW = (
    '<span class="coin coin-gp">5 <abbr class="wm-coin-unit" title="gold pieces" data-wm-tooltip>'
    '<span aria-hidden="true">gp</span><span class="visually-hidden">gold pieces</span>'
    "</abbr></span>"
)


@pytest.mark.story("U986")
def test_today_markup_is_unchanged():
    assert coin_plain(OLD) == OLD


@pytest.mark.story("U986")
def test_new_markup_reads_like_today():
    assert coin_plain(NEW) == OLD


@pytest.mark.story("U986")
def test_negative_amount_and_several_units():
    html = (
        "-" + NEW + " " + NEW.replace("5 ", "2 ").replace(">gp<", ">sp<").replace("gold", "silver")
    )
    assert (
        coin_plain(html)
        == '-<span class="coin coin-gp">5 gp</span> <span class="coin coin-gp">2 sp</span>'
    )


@pytest.mark.story("U986")
def test_html_without_coins_is_unchanged():
    html = '<p class="a">Hello <abbr title="x">AC</abbr></p>'
    assert coin_plain(html) == html
