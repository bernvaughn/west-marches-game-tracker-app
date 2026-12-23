import re

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.models import Club, Membership
from downtime import models, services
from player_characters.models import Character, SelectedCharacter

pytestmark = [pytest.mark.django_db, pytest.mark.story("U394")]


@pytest.fixture
def club():
    return Club.objects.create(name="Layout Club", slug="layout-club")


@pytest.fixture
def member(club):
    user = get_user_model().objects.create_user(
        "layout@example.com", password="pw", display_name="Layout"
    )
    return Membership.objects.create(user=user, club=club)


@pytest.fixture
def character(club, member):
    char = Character.objects.create(name="Hero", club=club, owner=member, strength=8)
    SelectedCharacter.objects.create(membership=member, character=char)
    services.award(char, 5)
    return char


@pytest.fixture
def client_in(client, member):
    client.force_login(member.user)
    return client


@pytest.fixture
def adventure(club):
    action = models.DowntimeAction.objects.create(club=club, name="Deep Dungeon", cost=2)
    root = models.AdventurePrompt.objects.create(action=action, text="Go", order=0, is_root=True)
    open_outcome = models.AdventureOutcome.objects.create(action=action)
    models.AdventureChoice.objects.create(
        prompt=root, label="Walk in", order=0, outcome=open_outcome, gate_kind=""
    )
    models.DowntimeEntry.objects.create(
        action=action, outcome=open_outcome, label="Visible Gem", weight=5, coins=1
    )
    models.DowntimeEntry.objects.create(
        action=action, outcome=open_outcome, label="Secret Crown", weight=5, coins=1, shown=False
    )
    hidden_outcome = models.AdventureOutcome.objects.create(action=action)
    models.AdventureChoice.objects.create(
        prompt=root,
        label="Lift the gate",
        order=1,
        outcome=hidden_outcome,
        gate_kind="ability",
        gate_ability="strength",
        gate_min=20,
    )
    models.DowntimeEntry.objects.create(
        action=action, outcome=hidden_outcome, label="Hidden Hoard", weight=5, coins=1
    )
    return action


@pytest.fixture
def plain(club):
    action = models.DowntimeAction.objects.create(club=club, name="Plain Chore", cost=1)
    models.DowntimeEntry.objects.create(action=action, label="Pay", weight=1, coins=1)
    return action


def play_html(client, club):
    return client.get(reverse("downtime:play", args=[club.slug])).content.decode()


def confirm_html(client, club, action):
    url = reverse("downtime:adventure_start", args=[club.slug, action.pk])
    return client.get(url).content.decode()


def card_of(html, name):
    return html.split(f"<h3>{name}</h3>")[1].split("</li>")[0]


def test_adventure_card_has_one_start_button(client_in, club, character, adventure, plain):
    html = play_html(client_in, club)
    card = card_of(html, "Deep Dungeon")
    assert card.count(">Start adventure<span") == 1
    assert ">Start<span" not in card
    assert 'name="play"' not in card and "icon-play" not in card
    assert "Find in town" in card
    assert ">Start<span" in card_of(html, "Plain Chore")


def test_adventure_card_no_character(client, club, member, adventure):
    client.force_login(member.user)
    card = card_of(play_html(client, club), "Deep Dungeon")
    assert "You have no character." in card
    assert ">Start adventure<span" not in card


def test_rewards_closed_on_card_and_confirm(client_in, club, character, adventure):
    for html in (
        card_of(play_html(client_in, club), "Deep Dungeon"),
        confirm_html(client_in, club, adventure),
    ):
        match = re.search(r"<details([^>]*)>\s*<summary>Possible rewards</summary>", html)
        assert match
        assert "open" not in match.group(1).split()
        assert "Visible Gem" in html


def test_secret_and_hidden_awards_not_shown(client_in, club, character, adventure):
    for html in (
        play_html(client_in, club),
        confirm_html(client_in, club, adventure),
    ):
        assert "Secret Crown" not in html
        assert "Hidden Hoard" not in html
        assert "+ 1 other potential items" in html


def test_confirm_page_order_and_markup(client_in, club, character, adventure):
    html = confirm_html(client_in, club, adventure)
    order = [
        html.index("<h2>Confirm point cost</h2>"),
        html.index("You are about to spend"),
        html.index("Possible rewards"),
        html.index(">Start adventure<span"),
        html.index(">Cancel</a>"),
    ]
    assert order == sorted(order)
    header = html.split('<div class="wm-chalk-header">')[1].split("</div>")[0]
    assert "You are about to spend" not in header
    assert "Possible rewards" not in header
    assert not re.search(r"<script(?![^>]*\bsrc=)", html.split("<main")[-1])
    assert not re.search(r"\son[a-z]+=", html)
