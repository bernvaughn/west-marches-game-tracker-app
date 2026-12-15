"""Tests for the Consumables dashboard provider."""

import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.dashboard_providers import (
    ConsumablesDashboardProvider,
    get_providers,
    register_provider,
)
from accounts.models import Membership
from items.magic_types import MagicType
from items.models import Item, ItemTag
from ledger.services import Line, record_many


@pytest.fixture
def provider():
    return ConsumablesDashboardProvider()


@pytest.fixture(autouse=True)
def register_consumables_provider():
    """Ensure the provider is registered for tests."""
    for p in get_providers():
        if p.key == "consumables":
            break
    else:
        register_provider(ConsumablesDashboardProvider())
    yield
    # Cleanup not needed for tests


class MockRequest:
    def __init__(self, club, user):
        self.club = club
        self.user = user


@pytest.mark.django_db
def test_consumables_provider_should_not_show_when_many_non_consumable(
    player, club, character, item
):
    """Provider should NOT show when character has many of a non-consumable item (3 Wolf pelts)."""
    provider = ConsumablesDashboardProvider()

    # Give character 3 of a non-consumable item (no magic type, no traits)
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

    request = MockRequest(club, player)
    membership = Membership.objects.get(user=player, club=club)

    assert provider.should_show(request, club, character, membership) is False


@pytest.mark.django_db
def test_consumables_provider_should_show_when_magic_type_potion(player, club, character):
    """Provider should show a Healing Potion even at quantity 1."""
    provider = ConsumablesDashboardProvider()
    potion = Item.objects.create(
        club=club, name="Healing Potion", magic_type=MagicType.POTION, value_cp=50
    )

    record_many(
        [
            dict(
                character=character,
                kind="award",
                lines=[Line(item=potion, quantity=1)],
                note="Test",
                actor=player,
            )
        ]
    )

    request = MockRequest(club, player)
    membership = Membership.objects.get(user=player, club=club)

    assert provider.should_show(request, club, character, membership) is True


@pytest.mark.django_db
@pytest.mark.story("U323")
def test_consumables_provider_should_show_when_tag_consumable(player, club, character, item):
    """Provider should show when item has 'consumable' tag."""
    provider = ConsumablesDashboardProvider()

    # Add a consumable tag to item
    item.tags.add(ItemTag.objects.create(club=club, name="Consumable"))

    # Give character 1 of the item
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

    request = MockRequest(club, player)
    membership = Membership.objects.get(user=player, club=club)

    assert provider.should_show(request, club, character, membership) is True


@pytest.mark.django_db
def test_consumables_provider_should_not_show_when_no_items(player, club, character):
    """Provider should NOT show when character has no items."""
    provider = ConsumablesDashboardProvider()

    request = MockRequest(club, player)
    membership = Membership.objects.get(user=player, club=club)

    assert provider.should_show(request, club, character, membership) is False


@pytest.mark.django_db
def test_consumables_provider_get_context_includes_consumable_excludes_pelts(
    player, club, character, item
):
    """Provider context lists a Healing Potion and excludes 3 non-consumable pelts."""
    provider = ConsumablesDashboardProvider()
    potion = Item.objects.create(
        club=club, name="Healing Potion", magic_type=MagicType.POTION, value_cp=50
    )

    # 3 non-consumable pelts + 1 potion
    record_many(
        [
            dict(
                character=character,
                kind="award",
                lines=[
                    Line(item=item, quantity=3),
                    Line(item=potion, quantity=1),
                ],
                note="Test",
                actor=player,
            )
        ]
    )

    request = MockRequest(club, player)
    membership = Membership.objects.get(user=player, club=club)

    ctx = provider.get_context(request, club, character, membership)

    assert "consumable_items" in ctx
    assert len(ctx["consumable_items"]) == 1
    ci = ctx["consumable_items"][0]
    assert ci["item"] == potion
    assert ci["quantity"] == 1
    assert "consume_partial_url" in ci
    # Check URL format
    expected_url = reverse("accounts:consumable_consume_partial", args=[club.slug, potion.pk])
    assert ci["consume_partial_url"] == expected_url


@pytest.mark.django_db
def test_consumable_consume_partial_view_200_for_potion_quantity_1(player, club, character):
    """Consume view accepts a Potion even at quantity 1."""
    potion = Item.objects.create(
        club=club, name="Healing Potion", magic_type=MagicType.POTION, value_cp=50
    )
    record_many(
        [
            dict(
                character=character,
                kind="award",
                lines=[Line(item=potion, quantity=1)],
                note="Test",
                actor=player,
            )
        ]
    )

    client = Client()
    client.force_login(player)

    url = reverse("accounts:consumable_consume_partial", args=[club.slug, potion.pk])
    response = client.get(url, HTTP_HX_REQUEST="true")

    assert response.status_code == 200
    content = response.content.decode()
    assert potion.name in content


@pytest.mark.django_db
@pytest.mark.story("U323")
def test_consumable_consume_partial_view_returns_modal(player, club, character, item):
    """Test the consumable_consume_partial view returns modal HTML."""
    # Give character 2 of the item
    record_many(
        [
            dict(
                character=character,
                kind="award",
                lines=[Line(item=item, quantity=2)],
                note="Test",
                actor=player,
            )
        ]
    )

    # Make item consumable via tag
    item.tags.add(ItemTag.objects.create(club=club, name="Consumable"))

    client = Client()
    client.force_login(player)

    url = reverse("accounts:consumable_consume_partial", args=[club.slug, item.pk])
    response = client.get(url, HTTP_HX_REQUEST="true")

    assert response.status_code == 200
    content = response.content.decode()
    assert "Consume 1" in content
    assert item.name in content
    assert "Consume" in content  # Submit button
    assert "Cancel" in content


@pytest.mark.django_db
def test_consumable_consume_partial_view_404_for_non_consumable(player, club, character, item):
    """Test the consumable_consume_partial view returns 404 for non-consumable."""
    # Give character 1 of a non-consumable item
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

    client = Client()
    client.force_login(player)

    url = reverse("accounts:consumable_consume_partial", args=[club.slug, item.pk])
    response = client.get(url, HTTP_HX_REQUEST="true")

    assert response.status_code == 404


@pytest.mark.django_db
def test_consumable_consume_partial_view_404_for_no_item(player, club, character, item):
    """Test the consumable_consume_partial view returns 404 when character has none."""
    client = Client()
    client.force_login(player)

    url = reverse("accounts:consumable_consume_partial", args=[club.slug, item.pk])
    response = client.get(url, HTTP_HX_REQUEST="true")

    assert response.status_code == 404


@pytest.mark.django_db
def test_consumables_provider_get_context_single_query(player, club, character):
    """get_context makes exactly one items query regardless of item count."""
    provider = ConsumablesDashboardProvider()

    # Create 3 consumable items
    potion1 = Item.objects.create(
        club=club, name="Potion 1", magic_type=MagicType.POTION, value_cp=50
    )
    potion2 = Item.objects.create(
        club=club, name="Potion 2", magic_type=MagicType.POTION, value_cp=75
    )
    scroll = Item.objects.create(
        club=club, name="Scroll 1", magic_type=MagicType.SCROLL, value_cp=100
    )

    record_many(
        [
            dict(
                character=character,
                kind="award",
                lines=[
                    Line(item=potion1, quantity=2),
                    Line(item=potion2, quantity=1),
                    Line(item=scroll, quantity=3),
                ],
                note="Test",
                actor=player,
            )
        ]
    )

    request = MockRequest(club, player)
    membership = Membership.objects.get(user=player, club=club)

    with CaptureQueriesContext(connection) as ctx:
        provider.get_context(request, club, character, membership)

    # Should only query items_item table once
    item_queries = [q for q in ctx.captured_queries if 'FROM "items_item"' in q["sql"]]
    assert len(item_queries) == 1, f"Expected 1 item query, got {len(item_queries)}: {item_queries}"
    tag_queries = [q for q in ctx.captured_queries if 'FROM "items_itemtag"' in q["sql"]]
    assert len(tag_queries) <= 1, f"Expected at most 1 tag query, got {len(tag_queries)}"


@pytest.mark.django_db
def test_consumables_provider_should_show_single_query(player, club, character):
    """should_show makes exactly one items query regardless of item count."""
    provider = ConsumablesDashboardProvider()

    potion1 = Item.objects.create(
        club=club, name="Potion 1", magic_type=MagicType.POTION, value_cp=50
    )
    potion2 = Item.objects.create(
        club=club, name="Potion 2", magic_type=MagicType.POTION, value_cp=75
    )
    scroll = Item.objects.create(
        club=club, name="Scroll 1", magic_type=MagicType.SCROLL, value_cp=100
    )

    record_many(
        [
            dict(
                character=character,
                kind="award",
                lines=[
                    Line(item=potion1, quantity=2),
                    Line(item=potion2, quantity=1),
                    Line(item=scroll, quantity=3),
                ],
                note="Test",
                actor=player,
            )
        ]
    )

    request = MockRequest(club, player)
    membership = Membership.objects.get(user=player, club=club)

    with CaptureQueriesContext(connection) as ctx:
        provider.should_show(request, club, character, membership)

    item_queries = [q for q in ctx.captured_queries if 'FROM "items_item"' in q["sql"]]
    assert len(item_queries) == 1, f"Expected 1 item query, got {len(item_queries)}: {item_queries}"
    tag_queries = [q for q in ctx.captured_queries if 'FROM "items_itemtag"' in q["sql"]]
    assert len(tag_queries) <= 1, f"Expected at most 1 tag query, got {len(tag_queries)}"


@pytest.mark.story("U323")
@pytest.mark.django_db
def test_is_consumable_needs_exact_tag_name(club, item):
    """A tag that only contains the word does not make an item consumable."""
    from accounts.dashboard_providers import is_consumable

    item.tags.add(
        ItemTag.objects.create(club=club, name="non-consumable"),
        ItemTag.objects.create(club=club, name="consumables"),
    )
    assert not is_consumable(item)
    item.tags.add(ItemTag.objects.create(club=club, name="CONSUMABLE", retired=True))
    assert is_consumable(item)
