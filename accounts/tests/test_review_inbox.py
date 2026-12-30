"""Tests for the review inbox page, registry and decide route, driven by a fake source."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts import review_inbox as registry
from accounts.review_inbox import ALREADY_DECIDED, OPEN_PAGE, InboxDecisionError
from accounts.tests._inbox_fake import FakeSource

pytestmark = pytest.mark.story("U574")


@pytest.fixture
def fake():
    source = FakeSource(key="fake", label="Fake queue")
    registry.register(source)
    yield source
    registry.unregister("fake")


@pytest.fixture
def other_fake():
    source = FakeSource(key="other", label="Other queue")
    registry.register(source)
    yield source
    registry.unregister("other")


@pytest.fixture
def gm(game_master, login):
    return login(game_master)


def _url(name, club, *args):
    return reverse(f"accounts:{name}", args=[club.slug, *args])


def test_register_is_idempotent_and_rejects_a_different_source_with_the_same_key(fake):
    assert registry.register(fake) is fake
    with pytest.raises(ValueError):
        registry.register(FakeSource(key="fake"))


def test_sources_for_drops_a_hidden_source(fake, other_fake, rf):
    other_fake.visible_rule = lambda request: False
    assert registry.sources_for(rf.get("/")) == [fake]
    assert registry.source_for(rf.get("/"), "other") is None


def test_empty_state_with_no_sources(gm, club):
    response = gm.get(_url("review_inbox", club))
    assert response.status_code == 200
    assert "Nothing is waiting for you." in response.content.decode()


def test_list_is_oldest_first_across_sources_and_filters(gm, club, fake, other_fake):
    now = timezone.now()
    fake.add("a", now - timedelta(days=1), title="Middle")
    other_fake.add("b", now - timedelta(days=3), title="Oldest")
    fake.add("c", now, title="Newest")
    body = gm.get(_url("review_inbox", club)).content.decode()
    assert body.index("Oldest") < body.index("Middle") < body.index("Newest")
    filtered = gm.get(_url("review_inbox", club) + "?source=fake").content.decode()
    assert "Oldest" not in filtered and "Middle" in filtered


def test_htmx_list_returns_the_fragment(gm, club, fake):
    fake.add("a", timezone.now(), title="Only")
    response = gm.get(_url("review_inbox", club), HTTP_HX_REQUEST="true")
    body = response.content.decode()
    assert "Only" in body and "<html" not in body


def test_players_get_404_on_every_route(login, player, club, fake):
    client = login(player)
    fake.add("a", timezone.now())
    assert client.get(_url("review_inbox", club)).status_code == 404
    assert client.get(_url("review_inbox_preview", club, "fake", "a")).status_code == 404
    data = {"source": "fake", "item_key": "a", "action": "approve"}
    assert client.post(_url("review_inbox_decide", club), data).status_code == 404
    assert fake.calls == []


def test_hidden_source_gives_404_everywhere(gm, club, fake):
    fake.add("a", timezone.now())
    fake.visible_rule = lambda request: False
    assert gm.get(_url("review_inbox", club) + "?source=fake").status_code == 404
    assert gm.get(_url("review_inbox_preview", club, "fake", "a")).status_code == 404
    data = {"source": "fake", "item_key": "a", "action": "approve"}
    assert gm.post(_url("review_inbox_decide", club), data).status_code == 404
    assert fake.calls == []


def test_preview_shows_source_html_and_unknown_key_is_404(gm, club, fake):
    fake.add("a", timezone.now(), title="Rope")
    response = gm.get(_url("review_inbox_preview", club, "fake", "a"))
    assert "Preview: Rope" in response.content.decode()
    assert gm.get(_url("review_inbox_preview", club, "fake", "zzz")).status_code == 404


def test_decide_calls_source_once_in_atomic_and_second_post_says_already_decided(gm, club, fake):
    fake.add("a", timezone.now())
    data = {"source": "fake", "item_key": "a", "action": "approve", "reason": " ok "}
    first = gm.post(_url("review_inbox_decide", club), data, HTTP_HX_REQUEST="true")
    assert first.status_code == 200
    assert "Approved a" in first["HX-Trigger"]
    assert fake.in_atomic is True
    assert fake.calls == [{"item_key": "a", "action": "approve", "reason": "ok"}]
    second = gm.post(_url("review_inbox_decide", club), data, HTTP_HX_REQUEST="true")
    assert ALREADY_DECIDED in second["HX-Trigger"]
    assert len(fake.calls) == 1


def test_quick_flag_false_refuses_that_action_only(gm, club, fake):
    fake.add("a", timezone.now(), quick_approve=False)
    url = _url("review_inbox_decide", club)
    base = {"source": "fake", "item_key": "a"}
    refused = gm.post(url, {**base, "action": "approve"}, HTTP_HX_REQUEST="true")
    assert OPEN_PAGE in refused["HX-Trigger"] and fake.calls == []
    gm.post(url, {**base, "action": "reject"}, HTTP_HX_REQUEST="true")
    assert [c["action"] for c in fake.calls] == ["reject"]


def test_decision_error_becomes_a_toast(gm, club, fake):
    fake.add("a", timezone.now())

    def boom(request, item_key, action, reason):
        raise InboxDecisionError("Nope, not today.")

    fake.decide = boom
    data = {"source": "fake", "item_key": "a", "action": "approve"}
    response = gm.post(_url("review_inbox_decide", club), data, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert "Nope, not today." in response["HX-Trigger"]


def test_bad_action_is_400_and_plain_post_redirects(gm, club, fake):
    fake.add("a", timezone.now())
    url = _url("review_inbox_decide", club)
    assert gm.post(url, {"source": "fake", "item_key": "a", "action": "x"}).status_code == 400
    response = gm.post(url, {"source": "fake", "item_key": "a", "action": "reject"})
    assert response.status_code == 302


def test_nav_entry_and_dropdown_link(gm, login, player, club, fake):
    entry = _url("review_inbox", club)
    assert entry in gm.get(reverse("accounts:index", args=[club.slug])).content.decode()
    assert (
        entry not in login(player).get(reverse("accounts:index", args=[club.slug])).content.decode()
    )


@pytest.mark.story("U575")
def test_page_loads_the_keyboard_script_and_hint(gm, club, fake):
    fake.add("a", timezone.now())
    body = gm.get(_url("review_inbox", club)).content.decode()
    assert "js/review_inbox.js" in body
    assert "j/k move, a approve, r reject, o open" in body
    assert 'id="inbox-hint"' in body


@pytest.mark.story("U575")
def test_rows_have_approve_reject_and_open_buttons(gm, club, fake):
    now = timezone.now()
    fake.add("a", now)
    fake.add("b", now, quick_approve=False)
    body = gm.get(_url("review_inbox", club)).content.decode()
    decide = _url("review_inbox_decide", club)
    assert body.count(f'action="{decide}"') == 3
    assert body.count("data-inbox-approve") == 1
    assert body.count("data-inbox-reject") == 2
    assert body.count(">Open</a>") == 2
    assert "wm-key-hint" in body
    assert 'class="row g-3"' not in body


@pytest.mark.story("U575")
def test_row_form_posts_a_plain_approve(gm, club, fake):
    fake.add("a", timezone.now())
    response = gm.post(
        _url("review_inbox_decide", club),
        {"source": "fake", "item_key": "a", "action": "approve", "filter": ""},
    )
    assert response.status_code == 302
    assert [c["action"] for c in fake.calls] == ["approve"]
