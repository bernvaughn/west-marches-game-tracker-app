"""Tests for enchantment pages (list, create, edit)."""

import pytest
from django.urls import reverse

from items.models import Enchantment, ItemTag


# --- Helpers ---
def get(client, url, user=None, follow=True):
    if user:
        client.force_login(user)
    return client.get(url, follow=follow)


def post(client, url, data, user=None, follow=True, **extra):
    if user:
        client.force_login(user)
    return client.post(url, data, follow=follow, **extra)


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
            "flat_cp": 0,
            "flat_gp": 2,
            "flat_sp": 5,
            "flat_sp_cp": 0,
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


@pytest.mark.story("U215")
def test_enchantment_create_blank_choice_label_with_choices_refused(
    client, db, club, club_admin, login
):
    """Blank choice_label with choices should be refused."""
    client = login(club_admin)
    response = client.post(
        reverse("items:enchantment_create", args=[club.slug]),
        data={
            "name_pattern": "Magic{base}Sword",
            "flat_cp": 100,
            "choices": "Fire\nCold",
            "choice_label": "",
        },
    )
    assert response.status_code == 200
    err = response.context["form"].errors["choice_label"]
    assert "A choice label is required when choices are set." in err


@pytest.mark.story("U215")
def test_enchantment_create_duplicate_choices_ignoring_case_refused(
    client, db, club, club_admin, login
):
    """Duplicate choices ignoring case should be refused."""
    client = login(club_admin)
    response = client.post(
        reverse("items:enchantment_create", args=[club.slug]),
        data={
            "name_pattern": "Magic{base}Sword",
            "flat_cp": 100,
            "choices": "Fire\nfire\nCold",
            "choice_label": "Type",
        },
    )
    assert response.status_code == 200
    err = response.context["form"].errors["choices"]
    assert "Choices must be unique, ignoring case." in err


@pytest.mark.story("U215")
def test_enchantment_create_blank_choices_gives_empty_list(client, db, club, club_admin, login):
    """Blank choices should result in empty list."""
    client = login(club_admin)
    response = client.post(
        reverse("items:enchantment_create", args=[club.slug]),
        data={
            "name_pattern": "Magic{base}Sword",
            "flat_cp": 100,
            "choices": "",
            "choice_label": "",
        },
        follow=True,
    )
    assert response.redirect_chain[0][0] == reverse("items:enchantments", args=[club.slug])
    enc = Enchantment.objects.get(club=club, name_pattern="Magic{base}Sword")
    assert enc.choices == []


@pytest.mark.story("U215")
def test_enchantment_tag_fields_other_club_not_in_queryset(
    client, db, club, other_club, club_admin, login
):
    """Tag fields should not offer tags from other clubs."""
    client = login(club_admin)
    other_tag = ItemTag.objects.create(club=other_club, name="OtherTag")
    response = client.get(reverse("items:enchantment_create", args=[club.slug]))
    form = response.context["form"]
    for field_name in ["tags_added", "tags_removed", "require_all", "require_any", "require_none"]:
        assert other_tag.pk not in [t.pk for t in form.fields[field_name].queryset]


@pytest.mark.story("U215")
def test_enchantment_tag_fields_post_other_club_pk_refused(
    client, db, club, other_club, club_admin, login
):
    """POST with other club's tag pk should be refused."""
    client = login(club_admin)
    other_tag = ItemTag.objects.create(club=other_club, name="OtherTag")
    response = post(
        client,
        reverse("items:enchantment_create", args=[club.slug]),
        data={
            "name_pattern": "Magic{base}Sword",
            "flat_cp": 100,
            "tags_added": [other_tag.pk],
        },
        user=club_admin,
    )
    assert response.status_code == 200
    # Should have a validation error for the tag field
    assert "tags_added" in response.context["form"].errors


@pytest.mark.story("U215")
def test_enchantment_duplicate_pattern_case_insensitive(client, db, club, club_admin, login):
    """Duplicate pattern should be caught case-insensitively."""
    client = login(club_admin)
    Enchantment.objects.create(
        club=club,
        name_pattern="Magic{base}Sword",
        flat_cp=100,
    )
    response = client.post(
        reverse("items:enchantment_create", args=[club.slug]),
        data={
            "name_pattern": "magic{base}sword",  # different case
            "flat_cp": 200,
        },
    )
    assert response.status_code == 200
    err = response.context["form"].errors["name_pattern"]
    assert "An enchantment with this pattern already exists." in err


@pytest.mark.story("U215")
def test_nav_link_enchantments_beside_tags(client, db, club, club_admin, login):
    """Nav entry 'Enchantments' should appear beside 'Item tags' for admin."""
    url = reverse("club_home", args=[club.slug])
    resp = get(client, url, club_admin)
    content = resp.content.decode()
    # Check both links exist
    tags_url = reverse("items:tags", args=[club.slug])
    ench_url = reverse("items:enchantments", args=[club.slug])
    assert f'href="{tags_url}"' in content
    assert f'href="{ench_url}"' in content


@pytest.mark.story("U215")
def test_nav_link_enchantments_absent_for_member(client, db, club, player, login):
    """Nav entry 'Enchantments' should be absent for plain member."""
    url = reverse("club_home", args=[club.slug])
    resp = get(client, url, player)
    content = resp.content.decode()
    # Item tags should also be absent for member
    tags_url = reverse("items:tags", args=[club.slug])
    ench_url = reverse("items:enchantments", args=[club.slug])
    assert f'href="{tags_url}"' not in content
    assert f'href="{ench_url}"' not in content


@pytest.mark.story("U215")
def test_signal_path_create_enchantment_with_existing_base(client, db, club, club_admin, login):
    """Create enchantment with existing base item - signal should not crash."""
    client = login(club_admin)
    from items.enchanting import get_or_create_generated_item
    from items.models import Item

    # Create a base item
    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)

    # Create an enchantment
    response = post(
        client,
        reverse("items:enchantment_create", args=[club.slug]),
        data={
            "name_pattern": "Enchanted{base}",
            "flat_cp": 500,
            "rarity": "uncommon",
        },
        user=club_admin,
    )
    assert response.redirect_chain[0][0] == reverse("items:enchantments", args=[club.slug])

    enc = Enchantment.objects.get(club=club, name_pattern="Enchanted{base}")
    # Trigger signal by creating generated item
    generated = get_or_create_generated_item(base, enc)
    assert generated.name == "EnchantedLongsword"
    assert generated.base_item == base
    assert generated.enchantment == enc


@pytest.mark.story("U215")
def test_enchantment_edit_page(client, db, club, club_admin, login):
    """Edit page should display the form with existing values."""
    client = login(club_admin)
    # Create an enchantment to edit
    enc = Enchantment.objects.create(
        club=club,
        name_pattern="EditPattern{base}",
        flat_cp=100,
        rarity="common",
        description="Original description",
        choices=["Fire", "Cold"],
        choice_label="Damage type",
    )
    tag_a = ItemTag.objects.create(club=club, name="TagA")
    enc.tags_added.set([tag_a])
    response = client.get(reverse("items:enchantment_edit", args=[club.slug, enc.pk]))
    assert response.status_code == 200
    assert "Edit EditPattern{base}" in response.context["page_title"]
    form = response.context["form"]
    # Verify fields are populated
    assert form["name_pattern"].value() == "EditPattern{base}"
    assert form["flat"].value() == 100
    assert form["rarity"].value() == "common"
    assert form["description"].value() == "Original description"
    assert form["choices"].value() == "Fire\nCold"
    assert form["choice_label"].value() == "Damage type"
    assert tag_a.pk in form["tags_added"].value()


@pytest.mark.story("U215")
def test_enchantment_edit_success(client, db, club, club_admin, login):
    """Successful edit should save changes and redirect."""
    client = login(club_admin)
    enc = Enchantment.objects.create(
        club=club,
        name_pattern="Old{base}Pattern",
        flat_cp=100,
        rarity="common",
        description="Old desc",
        choices=["Fire"],
        choice_label="Damage",
    )
    tag_a = ItemTag.objects.create(club=club, name="TagA")
    enc.tags_added.set([tag_a])
    response = post(
        client,
        reverse("items:enchantment_edit", args=[club.slug, enc.pk]),
        data={
            "name_pattern": "New{base}Pattern",
            "flat_cp": 200,
            "rarity": "rare",
            "description": "New desc",
            "choices": "Cold\nLightning",
            "choice_label": "Damage type",
            "tags_added": [tag_a.pk],
            "tags_removed": [],
            "require_all": [],
            "require_any": [],
            "require_none": [],
        },
        follow=True,
    )
    assert response.redirect_chain[0][0] == reverse("items:enchantments", args=[club.slug])
    enc.refresh_from_db()
    assert enc.name_pattern == "New{base}Pattern"
    assert enc.flat_cp == 200
    assert enc.rarity == "rare"
    assert enc.description == "New desc"
    assert set(enc.choices) == {"Cold", "Lightning"}
    assert enc.choice_label == "Damage type"
    assert enc.tags_added.count() == 1


@pytest.mark.story("U215")
def test_enchantment_edit_duplicate_pattern(client, db, club, club_admin, login):
    """Edit with duplicate pattern should show validation error."""
    client = login(club_admin)
    # Create an enchantment
    enc = Enchantment.objects.create(
        club=club,
        name_pattern="Magic{base}Sword",
        flat_cp=100,
    )
    # Create another enchantment with a different pattern
    Enchantment.objects.create(
        club=club,
        name_pattern="Other{base}Pattern",
        flat_cp=150,
    )
    # Try to edit enc to have the same pattern as the other enchantment
    response = post(
        client,
        reverse("items:enchantment_edit", args=[club.slug, enc.pk]),
        data={
            "name_pattern": "Other{base}Pattern",
            "flat_cp": 200,
        },
    )
    assert response.status_code == 200
    err = response.context["form"].errors["name_pattern"]
    assert "An enchantment with this pattern already exists." in err


@pytest.mark.story("U215")
def test_enchantment_edit_access_controls(client, db, club, club_admin, game_master, player, login):
    """Only club admin can access edit page."""
    # Create an enchantment to test with
    enc = Enchantment.objects.create(
        club=club,
        name_pattern="Test{base}",
        flat_cp=100,
    )
    # Admin can access - need to log in as admin first
    client = login(club_admin)
    resp = client.get(reverse("items:enchantment_edit", args=[club.slug, enc.pk]))
    assert resp.status_code == 200

    # GM (not admin) should get 403
    client = login(game_master)
    resp = client.get(reverse("items:enchantment_edit", args=[club.slug, enc.pk]))
    assert resp.status_code == 403

    # Player should get 403
    client = login(player)
    resp = client.get(reverse("items:enchantment_edit", args=[club.slug, enc.pk]))
    assert resp.status_code == 403
