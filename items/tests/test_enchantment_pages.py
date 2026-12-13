"""Tests for enchantment pages (list and create)."""

import pytest
from django.urls import reverse

from items.models import Enchantment


@pytest.mark.story("U215")
def test_enchantment_list_page(client, db, club, club_admin, login):
    """List page should be accessible and show table with correct columns."""
    client = login(club_admin)

    response = client.get(reverse("items:enchantments", args=[club.slug]))
    assert response.status_code == 200
    assert "Enchantments" in response.context["page_title"]
    # Table should have header rows
    content = response.content.decode()
    assert "Pattern" in content
    assert "Rarity" in content
    assert "Flat price" in content
    assert "Tags" in content
    assert "Choices" in content
    assert "Generated items" in content
    assert "Retired?" in content
    # Should show retired toggle button
    content = response.content.decode()
    if response.context["show_retired"]:
        assert "Hide retired" in content
    else:
        assert "Show retired" in content


@pytest.mark.story("U215")
def test_enchantment_list_shows_retired_filter(client, db, club, club_admin, login):
    """Retired toggle should filter the list."""
    client = login(club_admin)

    # Create a retired enchantment
    Enchantment.objects.create(
        club=club,
        name_pattern="TestPattern",
        flat_cp=100,
        retired=True,
    )
    # Create a non-retired enchantment
    Enchantment.objects.create(
        club=club,
        name_pattern="ActivePattern",
        flat_cp=50,
        retired=False,
    )

    # Non-retired view
    resp = client.get(reverse("items:enchantments", args=[club.slug]))
    assert "ActivePattern" in resp.content.decode()
    assert "TestPattern" not in resp.content.decode()

    # Retired view (shows all, active and retired)
    resp = client.get(reverse("items:enchantments", args=[club.slug]) + "?retired=1")
    assert "TestPattern" in resp.content.decode()
    assert "ActivePattern" in resp.content.decode()


@pytest.mark.story("U215")
def test_enchantment_create_page(client, db, club, club_admin, login):
    """Create page should display the form."""
    client = login(club_admin)
    response = client.get(reverse("items:enchantment_create", args=[club.slug]))
    assert response.status_code == 200
    assert "New enchantment" in response.context["page_title"]
    # Form should be present
    assert "name_pattern" in response.context["form"].fields


@pytest.mark.story("U215")
def test_enchantment_create_success(client, db, club, club_admin, login):
    """Successful creation should redirect to list and show success message."""
    client = login(club_admin)
    response = client.post(
        reverse("items:enchantment_create", args=[club.slug]),
        data={
            "name_pattern": "New{base}Pattern",
            "flat_pp": 0,
            "flat_gp": 2,
            "flat_sp": 5,
            "flat_cp": 0,
            "rarity": "common",
            "description": "A test enchantment",
        },
        follow=True,
    )
    # Should redirect to list page
    assert response.redirect_chain[0][0] == reverse("items:enchantments", args=[club.slug])
    # Success message
    messages = list(response.context["messages"])
    assert "Enchantment created." in str(messages[0])


@pytest.mark.story("U215")
def test_enchantment_create_duplicate_pattern(client, db, club, club_admin, login):
    """Creating duplicate pattern should show validation error."""
    client = login(club_admin)
    # Pre‑create an enchantment with the same pattern
    Enchantment.objects.create(
        club=club,
        name_pattern="Duplicate{base}",
        flat_cp=100,
    )
    response = client.post(
        reverse("items:enchantment_create", args=[club.slug]),
        data={
            "name_pattern": "Duplicate{base}",
            "flat_cp": 200,
        },
    )
    assert response.status_code == 200
    # Error should be shown
    assert (
        "An enchantment with this pattern already exists."
        in response.context["form"].errors["name_pattern"]
    )


@pytest.mark.story("U215")
def test_enchantment_create_invalid_pattern(client, db, club, club_admin, login):
    """Invalid pattern (missing {base}) should show validation error."""
    client = login(club_admin)
    response = client.post(
        reverse("items:enchantment_create", args=[club.slug]),
        data={
            "name_pattern": "InvalidPattern",  # missing {base}
            "flat_cp": 100,
        },
    )
    assert response.status_code == 200
    assert (
        "The pattern must contain {base} exactly once."
        in response.context["form"].errors["name_pattern"]
    )
