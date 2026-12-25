"""Tests for the HeaderDashboardProvider."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.dashboard_providers import (
    HeaderDashboardProvider,
    get_providers,
    register_provider,
)
from accounts.models import Membership
from ledger.services import Line, record_many
from player_characters.junk import JunkMark
from player_characters.life import mark_dead
from player_characters.models import Character


@pytest.fixture
def provider():
    return HeaderDashboardProvider()


@pytest.fixture(autouse=True)
def register_header_provider():
    """Ensure the provider is registered for tests."""
    for p in get_providers():
        if p.key == "header":
            break
    else:
        register_provider(HeaderDashboardProvider())
    yield


class MockRequest:
    def __init__(self, club, user):
        self.club = club
        self.user = user


def _membership(player, club):
    return Membership.objects.get(user=player, club=club)


@pytest.mark.django_db
def test_provider_attributes(provider):
    """Provider has the expected key, order and template."""
    assert provider.key == "header"
    assert provider.order == 0
    assert provider.template == "accounts/_dashboard_header_stats.html"


@pytest.mark.django_db
def test_provider_should_show_is_true(provider, player, club, character):
    """should_show always returns True."""
    request = MockRequest(club, player)
    membership = _membership(player, club)

    assert provider.should_show(request, club, character, membership) is True


@pytest.mark.django_db
def test_provider_get_context_returns_expected_keys(provider, player, club, character):
    """get_context returns all header context keys."""
    request = MockRequest(club, player)
    membership = _membership(player, club)

    ctx = provider.get_context(request, club, character, membership)

    assert "coin_summary" in ctx
    assert "downtime_balance" in ctx
    assert "junk_count" in ctx
    assert "junk_value" in ctx


@pytest.mark.django_db
def test_provider_context_coins(provider, player, club, character, item):
    """coin_summary.available reflects awarded coins."""
    record_many(
        [
            dict(
                character=character,
                kind="award",
                lines=[Line(item=item, quantity=1), Line(coins=1000)],
                note="Test",
                actor=player,
            )
        ]
    )

    request = MockRequest(club, player)
    membership = _membership(player, club)

    ctx = provider.get_context(request, club, character, membership)

    assert ctx["coin_summary"].available == 1000


@pytest.mark.django_db
def test_provider_context_junk_count_and_value(provider, player, club, character, item):
    """junk_count and junk_value reflect marked junk."""
    item.value_cp = 250
    item.save(update_fields=["value_cp"])

    record_many(
        [
            dict(
                character=character,
                kind="award",
                lines=[Line(item=item, quantity=3)],
                note="Test",
                actor=player,
            )
        ]
    )
    JunkMark.objects.create(character=character, item=item, quantity=2)

    request = MockRequest(club, player)
    membership = _membership(player, club)

    ctx = provider.get_context(request, club, character, membership)

    # junk_count is the number of junk rows (one per marked item)
    assert ctx["junk_count"] == 1
    assert ctx["junk_value"] == 500


@pytest.mark.django_db
def test_dashboard_view_renders_header_stats(club, player, character, item, login):
    """Dashboard view renders header stats via the provider."""
    record_many(
        [
            dict(
                character=character,
                kind="award",
                lines=[Line(coins=1000)],
                note="Test",
                actor=player,
            )
        ]
    )

    record_many(
        [
            dict(
                character=character,
                kind="award",
                lines=[Line(item=item, quantity=1)],
                note="Test",
                actor=player,
            )
        ]
    )
    JunkMark.objects.create(character=character, item=item, quantity=1)

    c = login(player)
    resp = c.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert character.name in content
    assert "Downtime Points" in content
    assert "Junk Items" in content
    assert "Junk Value" in content


# --- S1: Switch menu in dashboard header ---


@pytest.fixture
def second_char(club, player):
    """Second character for switch menu tests."""
    membership = Membership.objects.get(user=player, club=club)
    return Character.objects.create(
        club=club,
        owner=membership,
        name="Wren",
        level=2,
        char_class="Rogue",
        species="Elf",
    )


@pytest.fixture
def dead_char(club, player):
    """Dead character for switch menu tests."""
    membership = Membership.objects.get(user=player, club=club)
    c = Character.objects.create(
        club=club,
        owner=membership,
        name="DeadAria",
        level=3,
        char_class="Ranger",
        species="Human",
    )
    mark_dead(c, by=membership, died_on=timezone.localdate())
    return c


@pytest.fixture
def incomplete_char(club, player):
    """Character missing class/species -> has info rows in Ready card."""
    membership = Membership.objects.get(user=player, club=club)
    return Character.objects.create(
        club=club,
        owner=membership,
        name="Incomplete",
        # Missing char_class, species, background
    )


@pytest.mark.story("S1")
def test_dashboard_header_switch_menu_lists_other_character(
    club, player, character, second_char, login
):
    """Dashboard HTML Switch menu lists the other character with coins and 'N to do'."""
    # Add coins to second character
    record_many(
        [
            dict(
                character=second_char,
                kind="award",
                lines=[Line(coins=1200)],  # 12 gp
                note="Test",
                actor=player,
            )
        ]
    )

    c = login(player)
    resp = c.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    content = resp.content.decode()

    # The Switch dropdown should list the other character (Wren)
    # Find the dropdown menu section (after 'Switch' button, before 'Print session pack')
    switch_start = content.find("Switch</button>")
    switch_end = content.find("Print session pack")
    dropdown = content[switch_start:switch_end]

    # Should list the other character
    assert "Wren" in dropdown
    # Should show coins
    assert "12 gp" in dropdown
    # The to-do badge loads after the page: a slot keeps its space
    assert f"wm-todo-slot-{second_char.pk}" in dropdown
    # The fragment fills the slot with Wren's count
    fragment = c.get(reverse("characters:todo_badges", args=[club.slug])).content.decode()
    assert f"wm-todo-slot-{second_char.pk}" in fragment
    assert "to do" in fragment


@pytest.mark.story("S1")
def test_dashboard_header_switch_menu_dead_no_count(club, player, dead_char, login):
    """Dead character in Switch menu shows no 'N to do' count."""
    # Need a living character as current to see the switch menu
    membership = Membership.objects.get(user=player, club=club)
    Character.objects.create(
        club=club,
        owner=membership,
        name="Living",
        level=1,
        char_class="Fighter",
        species="Human",
    )

    c = login(player)
    resp = c.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    content = resp.content.decode()

    # Dead character shows life badge but no slot and no 'to do'
    assert f"wm-todo-slot-{dead_char.pk}" not in content
    dead_section = content[content.find("DeadAria") : content.find("DeadAria") + 200]
    assert "Died" in dead_section  # life badge
    assert "to do" not in dead_section


@pytest.mark.story("U1322")
@pytest.mark.django_db
def test_header_partial_returns_the_stats_row_with_the_balance(client, player, club, character):
    from downtime.services import award

    award(characters=character, delta=7, note="test", kind="award", club=club)
    client.force_login(player)
    response = client.get(reverse("accounts:dashboard_partial", args=[club.slug, "header"]))
    assert response.status_code == 200
    content = response.content.decode()
    assert 'id="dashboard-card-header"' in content
    assert "Downtime Points" in content


@pytest.mark.story("U1322")
@pytest.mark.django_db
def test_dashboard_shows_the_refreshable_stats_row(client, player, club, character):
    client.force_login(player)
    response = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    content = response.content.decode()
    assert 'id="dashboard-card-header"' in content
    assert "Coins (available)" in content
