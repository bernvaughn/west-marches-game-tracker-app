from importlib import import_module

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model

from tests.browser import context_page, session_cookie


@pytest.mark.django_db
@pytest.mark.story("U612")
def test_session_cookie_belongs_to_the_user():
    user = get_user_model().objects.create_user(email="cookie@example.com", password="x")
    value = session_cookie(user)
    assert value
    store = import_module(settings.SESSION_ENGINE).SessionStore(session_key=value)
    assert store["_auth_user_id"] == str(user.pk)


class _FakeContext:
    def __init__(self):
        self.cookies = []

    def add_cookies(self, cookies):
        self.cookies.extend(cookies)

    def new_page(self):
        return "page"


class _FakeBrowser:
    def __init__(self):
        self.options = []
        self.context = _FakeContext()

    def new_context(self, **options):
        self.options.append(options)
        return self.context


class _FakeServer:
    url = "http://live.test"


@pytest.mark.story("U612")
def test_context_page_options_are_optional_and_pass_through():
    browser = _FakeBrowser()
    assert context_page(browser, _FakeServer(), "abc") == "page"
    assert browser.options[0] == {"viewport": {"width": 1280, "height": 800}}
    assert browser.context.cookies == [
        {"name": "sessionid", "value": "abc", "url": "http://live.test"}
    ]
    context_page(
        browser, _FakeServer(), "abc", width=390, color_scheme="dark", java_script_enabled=False
    )
    assert browser.options[1] == {
        "viewport": {"width": 390, "height": 800},
        "color_scheme": "dark",
        "java_script_enabled": False,
    }
