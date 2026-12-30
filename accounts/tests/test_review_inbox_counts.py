"""The review inbox updates its chips and the top-bar Approvals count after a decision."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts import approvals
from accounts import review_inbox as registry
from accounts.tests._inbox_fake import FakeSource

pytestmark = pytest.mark.story("U574")


@pytest.fixture
def fake():
    source = FakeSource(key="fake", label="Fake queue")
    registry.register(source)
    yield source
    registry.unregister("fake")


@pytest.fixture
def waiting(fake):
    """An approvals provider that counts the fake source's items."""

    def provider(request):
        return ("Fake queue", len(fake.items_list), "/x/")

    approvals.register(provider)
    yield provider
    approvals._providers.remove(provider)


@pytest.fixture
def gm(game_master, login):
    return login(game_master)


def _url(name, club):
    return reverse(f"accounts:{name}", args=[club.slug])


def _decide(gm, club, key="a"):
    data = {"source": "fake", "item_key": key, "action": "approve"}
    return gm.post(_url("review_inbox_decide", club), data, HTTP_HX_REQUEST="true")


def test_decide_response_swaps_chips_and_badge(gm, club, fake, waiting):
    now = timezone.now()
    fake.add("a", now)
    fake.add("b", now)
    body = _decide(gm, club).content.decode()
    assert 'id="inbox-chips"' in body and 'hx-swap-oob="true"' in body
    assert "All (1)" in body and "Fake queue (1)" in body
    assert 'id="approvals-dropdown"' in body
    assert 'approvals-total">1<' in body


def test_badge_placeholder_when_nothing_is_left(gm, club, fake, waiting):
    fake.add("a", timezone.now())
    body = _decide(gm, club).content.decode()
    assert "All (0)" in body
    assert '<div id="approvals-dropdown" hidden hx-swap-oob="true"></div>' in body


def test_plain_and_list_gets_have_no_oob(gm, club, fake):
    fake.add("a", timezone.now())
    assert "hx-swap-oob" not in gm.get(_url("review_inbox", club)).content.decode()
    htmx = gm.get(_url("review_inbox", club), HTTP_HX_REQUEST="true")
    assert "hx-swap-oob" not in htmx.content.decode()
