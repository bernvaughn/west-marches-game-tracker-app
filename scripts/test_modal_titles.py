"""Every pop-up fragment has one titled .modal-title, so the pop-up gets a name. No browser."""

from html.parser import HTMLParser

import pytest

from accounts.models import User
from scripts.screenshot_pages import PAGES, ROLES
from scripts.test_screenshot_pages import demo  # noqa: F401

MODAL_PAGES = [p for p in PAGES if p.modal_url and p.action != "search_open"]


class _Titles(HTMLParser):
    def __init__(self):
        super().__init__()
        self.titles = []
        self._stack = []  # open tags; None for tags that are not a title
        self._open = []  # indexes into self.titles of titles still open

    def handle_starttag(self, tag, attrs):
        is_title = "modal-title" in (dict(attrs).get("class") or "").split()
        if tag in ("br", "img", "input", "hr", "meta", "link"):
            if is_title:
                self.titles.append("")
            return
        self._stack.append(len(self.titles) if is_title else None)
        if is_title:
            self.titles.append("")
            self._open.append(len(self.titles) - 1)

    def handle_endtag(self, tag):
        if self._stack:
            idx = self._stack.pop()
            if idx is not None and idx in self._open:
                self._open.remove(idx)

    def handle_data(self, data):
        for idx in self._open:
            self.titles[idx] += data


def _titles(html):
    parser = _Titles()
    parser.feed(html)
    return [t.strip() for t in parser.titles]


@pytest.mark.story("U891")
def test_every_modal_fragment_has_one_title(client, demo):  # noqa: F811
    problems = []
    for page in MODAL_PAGES:
        client.logout()
        email = ROLES[page.role]
        if email:
            client.force_login(User.objects.get(email=email))
        resp = client.get(page.modal_url(demo), HTTP_HX_REQUEST="true")
        if resp.status_code != 200:
            problems.append(f"{page.name}: gave {resp.status_code}")
            continue
        titles = _titles(resp.content.decode())
        if len(titles) != 1 or not titles[0]:
            problems.append(f"{page.name}: modal-title found {titles!r}")
    assert not problems, "\n".join(problems)


@pytest.mark.story("U891")
def test_titles_helper_catches_a_missing_title():
    assert _titles('<div class="modal-body">x</div>') == []
    assert _titles('<h2 class="modal-title"></h2>') == [""]
    assert _titles('<h2 class="modal-title">Buy</h2>') == ["Buy"]
    assert _titles('<h2 class="modal-title">Buy <em>it</em></h2><p>x</p>') == ["Buy it"]
