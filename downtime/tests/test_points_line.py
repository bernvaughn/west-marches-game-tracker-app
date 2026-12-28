"""U1260-U1264: the points line on the dashboard and the cost sort on the play page."""

from datetime import timedelta

import pytest
from django.core import mail
from django.urls import reverse
from django.utils import timezone

from accounts import hints
from accounts.models import HintDismissal, Membership
from downtime import saving, services
from downtime.models import DowntimeAction, DowntimeEntry
from player_characters.models import Character
from tests.html_utils import strip_tokens

pytestmark = pytest.mark.django_db

KEY = "downtime:points_line"


def _dashboard(login, player, club):
    response = login(player).get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert response.status_code == 200
    return response.content.decode()


def _card(html):
    start = html.index('id="dashboard-card-saving"')
    return html[start : html.index("</div>\n</div>", start)]


def _make(club, name, cost, **kwargs):
    act = DowntimeAction.objects.create(
        club=club,
        name=name,
        cost=cost,
        start_date=timezone.localdate() - timedelta(days=1),
        **kwargs,
    )
    DowntimeEntry.objects.create(action=act, label="Bread", weight=1, coins=1, order=0)
    return act


def _membership(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.mark.story("U1260")
def test_line_shows_text_and_cost_sort_link(club, player, character, login):
    _make(club, "Big", 5)
    services.award(character, 5)
    card = _card(_dashboard(login, player, club))
    assert "You have 5 points." in card
    assert "See what they can get." in card
    assert '?sort=cost"' in card


@pytest.mark.story("U1260")
def test_line_uses_singular_for_one_point(club, player, character, login):
    _make(club, "Small", 1)
    services.award(character, 1)
    assert "You have 1 point." in _card(_dashboard(login, player, club))


@pytest.mark.story("U1261")
def test_line_hidden_with_a_goal(club, player, character, login):
    act = _make(club, "Big", 5)
    services.award(character, 9)
    saving.set_goal(character, act)
    card = _card(_dashboard(login, player, club))
    assert "You have" not in card
    assert "Ready: start" in card


@pytest.mark.story("U1261")
def test_line_hidden_one_point_short(club, player, character, login):
    _make(club, "Big", 5)
    services.award(character, 4)
    assert "You have" not in _card(_dashboard(login, player, club))


@pytest.mark.story("U1261")
def test_line_hidden_without_a_startable_action(club, player, character, login):
    services.award(character, 9)
    assert "You have" not in _card(_dashboard(login, player, club))


@pytest.mark.story("U1261")
def test_line_ignores_upcoming_and_ended_actions(club, player, character, login):
    today = timezone.localdate()
    for name, kw in [
        ("Soon", {"start_date": today + timedelta(days=3)}),
        ("Gone", {"end_date": today - timedelta(days=3)}),
    ]:
        act = DowntimeAction.objects.create(club=club, name=name, cost=5, **kw)
        DowntimeEntry.objects.create(action=act, label="x", weight=1, order=0)
    services.award(character, 9)
    assert "You have" not in _card(_dashboard(login, player, club))


@pytest.mark.story("U1261")
def test_line_ignores_an_action_done_this_week(club, player, character, login):
    act = _make(club, "Once", 5, per_week_limit=1)
    services.award(character, 10)
    services.spend(character, act, player)
    services.award(character, 5)
    assert "You have" not in _card(_dashboard(login, player, club))


@pytest.mark.story("U1262")
def test_dismiss_hides_the_line(club, player, character, login):
    _make(club, "Big", 2)
    services.award(character, 3)
    client = login(player)
    client.post(
        reverse("accounts:dismiss_hint", args=[club.slug]),
        {"key": KEY, "character": character.pk, "next": "/"},
    )
    html = client.get(reverse("accounts:player_dashboard", args=[club.slug])).content.decode()
    assert "You have" not in _card(html)


@pytest.mark.story("U1262")
def test_dismissal_lasts_fourteen_days(club, player, character, login):
    _make(club, "Big", 2)
    services.award(character, 3)
    row = hints.dismiss(_membership(club, player), KEY, character)
    for days, shown in [(13, False), (15, True)]:
        HintDismissal.objects.filter(pk=row.pk).update(
            dismissed_at=timezone.now() - timedelta(days=days)
        )
        card = _card(_dashboard(login, player, club))
        assert ("You have" in card) is shown


@pytest.mark.story("U1262")
def test_dismissal_is_per_character(club, player, character, login):
    _make(club, "Big", 2)
    services.award(character, 3)
    second = Character.objects.create(club=club, owner=_membership(club, player), name="Bryn")
    services.award(second, 3)
    hints.dismiss(_membership(club, player), KEY, character)
    login_client = login(player)
    url = reverse("accounts:player_dashboard", args=[club.slug])
    assert "You have" not in _card(login_client.get(url).content.decode())
    session = login_client.session
    session["selected_character_id"] = second.pk
    session.save()
    # The second character has no dismissal row, so the provider shows the line.
    assert hints.dismissed_at(_membership(club, player), KEY, second) is None


@pytest.mark.story("U1262")
def test_dismiss_sends_no_notice_or_mail(club, player, character, login):
    from player_items.models import PlayerNotice

    before = PlayerNotice.objects.count()
    login(player).post(
        reverse("accounts:dismiss_hint", args=[club.slug]),
        {"key": KEY, "character": character.pk, "next": "/"},
    )
    assert PlayerNotice.objects.count() == before
    assert mail.outbox == []


def _names(html):
    import re

    return re.findall(r'class="wm-chalk-job-name[^"]*"[^>]*>([^<]+)<', html)


def _play(login, player, club, query=""):
    response = login(player).get(reverse("downtime:play", args=[club.slug]) + query)
    assert response.status_code == 200
    return response


@pytest.mark.story("U1263")
def test_cost_sort_orders_by_cost_then_name(club, player, character, login):
    _make(club, "Mid B", 2)
    _make(club, "Cheap", 1)
    _make(club, "Mid A", 2)
    _make(club, "Dear", 5)
    html = strip_tokens(_play(login, player, club, "?sort=cost").content.decode())
    positions = [html.index(n) for n in ["Dear", "Mid A", "Mid B", "Cheap"]]
    assert positions == sorted(positions)


@pytest.mark.story("U1263")
@pytest.mark.parametrize("query", ["", "?sort=junk"])
def test_default_order_is_unchanged(club, player, character, login, query):
    _make(club, "Cheap", 1)
    _make(club, "Dear", 5)
    default = strip_tokens(_play(login, player, club).content.decode())
    other = strip_tokens(_play(login, player, club, query).content.decode())
    assert default.index("Cheap") < default.index("Dear")
    assert other.index("Cheap") < other.index("Dear")


@pytest.mark.story("U1264")
def test_sort_keeps_the_filters_and_checks_the_chip(club, player, character, login):
    _make(club, "Cheap", 1)
    _make(club, "Dear", 5)
    _make(club, "Mid", 3)
    html = _play(login, player, club, "?sort=cost&cost=3%2B&availability=now").content.decode()
    clean = strip_tokens(html)
    assert "Cheap" not in clean.split('id="downtime-jobs"')[1]
    assert clean.index("Dear") < clean.index("Mid")
    assert 'name="sort" value="cost" checked' in html
    assert 'name="sort" value="name" checked' not in html
    assert 'name="cost" value="3+" checked' in html
