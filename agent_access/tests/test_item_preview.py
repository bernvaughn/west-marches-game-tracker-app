import pytest
from .test_mcp_detail import _make_item

def test_item_preview_shows_base_item_link_for_retired_base(club_admin, club, login, gm_connection):
    """A pending item-update on a generated item whose base is retired shows the base name as a link."""
    # Create base item "Longsword"
    base = _make_item(club, name="Longsword")
    # Retire the base item
    base.retired = True
    base.save()
    
    # Create a pending item-update on the base item itself
    # Include the base item's PK in the payload so the preview can find it
    change = _create_item_update_change(
        club,
        gm_connection,
        {"symbol": "ENCH", "new_name": "Enchanted Longsword", "item_id": base.pk},
        name=base.name,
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