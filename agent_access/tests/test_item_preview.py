"""Tests for item preview rendering (A25)."""

import pytest
from django.urls import reverse

from agent_access.models import ProposedChange
from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item

pytestmark = [pytest.mark.django_db]


def _make_item_update_change(club, gm_connection, payload, before, status="pending"):
    """Create a ProposedChange for item_update."""
    conn, _ = gm_connection
    return ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="item_update",
        payload=payload,
        before=before,
        status=status,
    )


@pytest.mark.story("A25")
def test_item_preview_shows_base_item_link_for_retired_base(club_admin, club, login, gm_connection):
    """Pending item_update on generated item with retired base shows base link."""
    # Create base item "Longsword"
    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)

    # Create an enchantment
    enchantment = make_enchantment(club, name_pattern="{base} +1")

    # Create a generated item (enchanted Longsword)
    gen = make_generated_item(base, enchantment, choice="")

    # Retire the base item (cascades and retires the generated item)
    base.retired = True
    base.save()
    gen.refresh_from_db()
    assert gen.retired is True

    # Create a pending item_update on the generated item
    # The preview looks up by item_id and finds the retired item
    change = _make_item_update_change(
        club,
        gm_connection,
        {"name": gen.name, "symbol": "ENCH", "new_name": "Enchanted Longsword +2"},
        before={"item_id": gen.pk},
        status="pending",
    )

    # Log in as club admin and request the change detail page
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()

    # The base item name should be a link to the item detail view
    base_url = reverse("items:detail", args=[club.slug, base.pk])
    assert f'href="{base_url}"' in content
    # Ensure the link text is the base item's name
    assert "Longsword" in content
    # Ensure there is an <a> tag around the name
    assert "<a" in content and "Longsword" in content


@pytest.mark.story("A25")
def test_item_preview_shows_base_item_link_for_active_base(club_admin, club, login, gm_connection):
    """Pending item_update on generated item with active base shows base link."""
    # Create base item "Longsword"
    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)

    # Create an enchantment
    enchantment = make_enchantment(club, name_pattern="{base} +1")

    # Create a generated item (enchanted Longsword)
    gen = make_generated_item(base, enchantment, choice="")

    # Base is NOT retired
    assert base.retired is False
    assert gen.retired is False

    # Create a pending item_update on the generated item
    change = _make_item_update_change(
        club,
        gm_connection,
        {"name": gen.name, "symbol": "ENCH", "new_name": "Enchanted Longsword +2"},
        before={"item_id": gen.pk},
        status="pending",
    )

    # Log in as club admin and request the change detail page
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()

    # The base item name should be a link to the item detail view
    base_url = reverse("items:detail", args=[club.slug, base.pk])
    assert f'href="{base_url}"' in content
    # Ensure the link text is the base item's name
    assert "Longsword" in content
    # Ensure there is an <a> tag around the name
    assert "<a" in content and "Longsword" in content
