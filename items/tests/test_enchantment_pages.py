"""Tests for enchantment pages (list and create)."""

import pytest

from django.urls import reverse


@pytest.mark.story("U215")
def test_enchantment_list_page(client, db):
    """List page should be accessible and show table with correct columns."""
    # Create a club and log in as admin
    club = client.application_defaults["club"]
    client.force_login(client.application_defaults["admin_user"])

    response = client.get(reverse("items:enchantments"))
    assert response.status_code == 200
    assert "Enchantments" in response.context["page_title"]
    # Table should have header rows
    assert "Pattern" in response.context["response"].context["templated_content"]
    assert "Rarity" in response.context["response"].context["templated_content"]
    assert "Flat price" in response.context["response"].context["templated_content"]
    assert "Tags" in response.context["response"].context["templated_content"]
    assert "Choices" in response.context["response"].context["templated_content"]
    assert "Generated items" in response.context["response"].context["templated_content"]
    assert "Retired?" in response.context["response"].context["templated_content"]
    # Should show retired toggle button
    if response.context["show_retired"]:
        assert "Hide retired" in response.context["response"].content.decode()
    else:
        assert "Show retired" in response.context["response"].content.decode()


@pytest.mark.story("U215")
def test_enchantment_list_shows_retired_filter(client, db):
    """Retired toggle should filter the list."""
    client.force_login(client.application_defaults["admin_user"])

    # Create a retired enchantment
    Enchantment.objects.create_superuser(
        club=client.application_defaults["club"],
        name_pattern="TestPattern",
        flat_cp=100,
        retired=True,
    )
    # Create a non-retired enchantment
    Enchantment.objects.create_superuser(
        club=client.application_defaults["club"],
        name_pattern="ActivePattern",
        flat_cp=50,
        retired=False,
    )

    # Non-retired view
    resp = client.get(reverse("items:enchantments"))
    assert "ActivePattern" in resp.context["response"].content.decode()
    assert "TestPattern" not in resp.context["response"].content.decode()

    # Retired view
    resp = client.get(reverse("items:enchantments") + "?retired=1")
    assert "TestPattern" in resp.context["response"].content.decode()
    assert "ActivePattern" not in resp.context["response"].content.decode()


@pytest.mark.story("U215")
def test_enchantment_create_page(client, db):
    """Create page should display the form."""
    client.force_login(client.application_defaults["admin_user"])
    response = client.get(reverse("items:enchantment_create"))
    assert response.status_code == 200
    assert "New enchantment" in response.context["page_title"]
    # Form should be present
    assert "name_pattern" in response.context["form"].fields


@pytest.mark.story("U215")
def test_enchantment_create_success(client, db):
    """Successful creation should redirect to list and show success message."""
    client.force_login(client.application_defaults["admin_user"])
    response = client.post(
        reverse("items:enchantment_create"),
        data={
            "name_pattern": "NewPattern",
            "flat_cp": 250,
            "rarity": "common",
            "description": "A test enchantment",
            "choices": "Fire,Cold",
        },
        follow=True,
    )
    # Should redirect to list page
    assert response.redirect_chain[0][0] == reverse("items:enchantments")
    # Success message
    assert "Enchantment created." in response.context["messages"][0].message


@pytest.mark.story("U215")
def test_enchantment_create_duplicate_pattern(client, db):
    """Creating duplicate pattern should show validation error."""
    client.force_login(client.application_defaults["admin_user"])
    # Pre‑create an enchantment with the same pattern
    Enchantment.objects.create_superuser(
        club=client.application_defaults["club"],
        name_pattern="DuplicatePattern",
        flat_cp=100,
    )
    response = client.post(
        reverse("items:enchantment_create"),
        data={
            "name_pattern": "DuplicatePattern",
            "flat_cp": 200,
        },
    )
    assert response.status_code == 200
    # Error should be shown
    assert "An enchantment with this pattern already exists." in response.context["form"].errors["name_pattern"]


@pytest.mark.story("U215")
def test_enchantment_create_invalid_pattern(client, db):
    """Invalid pattern (missing {base}) should show validation error."""
    client.force_login(client.application_defaults["admin_user"])
    response = client.post(
        reverse("items:enchantment_create"),
        data={
            "name_pattern": "InvalidPattern",  # missing {base}
            "flat_cp": 100,
        },
    )
    assert response.status_code == 200
    assert "The pattern must contain {base} exactly once." in response.context["form"].errors["name_pattern"]