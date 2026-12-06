"""Unit tests for coin_spinner static files served with content hash."""

from django.contrib.staticfiles.storage import staticfiles_storage


def test_coin_spinner_js_served_with_content_hash():
    """coin_spinner.js is served with a content-hash version query parameter."""
    url = staticfiles_storage.url("js/coin_spinner.js")
    assert url.startswith("/static/js/coin_spinner.js")
    assert "?v=" in url
    hash_part = url.split("?v=")[1]
    assert len(hash_part) == 12
    assert all(c in "0123456789abcdef" for c in hash_part)


def test_coin_spinner_css_served_with_content_hash():
    """coin_spinner.css is served with a content-hash version query parameter."""
    url = staticfiles_storage.url("css/coin_spinner.css")
    assert url.startswith("/static/css/coin_spinner.css")
    assert "?v=" in url
    hash_part = url.split("?v=")[1]
    assert len(hash_part) == 12
    assert all(c in "0123456789abcdef" for c in hash_part)


def test_coin_spinner_js_referenced_in_template():
    """coin_spinner.js is referenced in _fanfare_assets.html via {% static %}."""
    from pathlib import Path

    partial_html = (
        Path(__file__).resolve().parent.parent.parent
        / "player_characters"
        / "templates"
        / "player_characters"
        / "characters"
        / "_fanfare_assets.html"
    )
    content = partial_html.read_text()
    assert "js/coin_spinner.js" in content
    assert "{% static 'js/coin_spinner.js' %}" in content


def test_coin_spinner_css_referenced_in_template():
    """coin_spinner.css is referenced in _fanfare_assets.html via {% static %}."""
    from pathlib import Path

    partial_html = (
        Path(__file__).resolve().parent.parent.parent
        / "player_characters"
        / "templates"
        / "player_characters"
        / "characters"
        / "_fanfare_assets.html"
    )
    content = partial_html.read_text()
    assert "css/coin_spinner.css" in content
    assert "{% static 'css/coin_spinner.css' %}" in content


def test_coin_spinner_files_exist():
    """coin_spinner.js and .css files exist on disk."""
    from pathlib import Path

    base = Path(__file__).resolve().parent.parent.parent
    js_path = base / "static" / "js" / "coin_spinner.js"
    css_path = base / "static" / "css" / "coin_spinner.css"
    assert js_path.is_file(), f"Missing: {js_path}"
    assert css_path.is_file(), f"Missing: {css_path}"
    assert js_path.stat().st_size > 100
    assert css_path.stat().st_size > 100
