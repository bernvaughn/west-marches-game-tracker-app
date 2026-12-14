"""Tests for enchantment pages (list and create)."""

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


@pytest.mark.story("U215")
def test_enchantment_list_gm_refused(client, db, club, game_master, login):
    """GM (not club admin) should be refused access to list page."""
    client = login(game_master)
    response = client.get(reverse("items:enchantments", args=[club.slug]))
    assert response.status_code == 403


@pytest.mark.story("U215")
def test_enchantment_list_member_refused(client, db, club, player, login):
    """Plain member should be refused access to list page."""
    client = login(player)
    response = client.get(reverse("items:enchantments", args=[club.slug]))
    assert response.status_code == 403


@pytest.mark.story("U215")
def test_enchantment_list_anonymous_redirected(client, db, club):
    """Anonymous user should be redirected to login."""
    response = client.get(reverse("items:enchantments", args=[club.slug]))
    assert response.status_code == 302
    assert "/accounts/login/" in response.url


@pytest.mark.story("U215")
def test_enchantment_create_gm_refused(client, db, club, game_master, login):
    """GM (not club admin) should be refused access to create page."""
    client = login(game_master)
    response = client.get(reverse("items:enchantment_create", args=[club.slug]))
    assert response.status_code == 403


@pytest.mark.story("U215")
def test_enchantment_create_member_refused(client, db, club, player, login):
    """Plain member should be refused access to create page."""
    client = login(player)
    response = client.get(reverse("items:enchantment_create", args=[club.slug]))
    assert response.status_code == 403


@pytest.mark.story("U215")
def test_enchantment_list_other_club_not_visible(client, db, club, other_club, club_admin, login):
    """Enchantments from other clubs should never appear."""
    client = login(club_admin)
    # Create enchantment in other club
    Enchantment.objects.create(
        club=other_club,
        name_pattern="OtherClub{base}Pattern",
        flat_cp=100,
    )
    # Create enchantment in current club
    Enchantment.objects.create(
        club=club,
        name_pattern="MyClub{base}Pattern",
        flat_cp=50,
    )
    response = client.get(reverse("items:enchantments", args=[club.slug]))
    assert "MyClub{base}Pattern" in response.content.decode()
    assert "OtherClub{base}Pattern" not in response.content.decode()


@pytest.mark.story("U215")
def test_enchantment_create_page_renders_all_fields(client, db, club, club_admin, login):
    """Create GET should render every form field."""
    client = login(club_admin)
    response = client.get(reverse("items:enchantment_create", args=[club.slug]))
    assert response.status_code == 200
    form = response.context["form"]
    # Check all expected fields are present
    expected_fields = [
        "name_pattern",
        "flat",
        "rarity",
        "description",
        "traits",
        "gm_details",
        "no_starting_equipment",
        "cannot_be_removed",
        "choice_label",
        "choices",
        "tags_added",
        "tags_removed",
        "require_all",
        "require_any",
        "require_none",
    ]
    for field_name in expected_fields:
        assert field_name in form.fields, f"Field {field_name} missing from form"
    # retired should NOT be in form (later task)
    assert "retired" not in form.fields


@pytest.mark.story("U215")
def test_enchantment_create_post_saves_all_fields(client, db, club, club_admin, login):
    """POST should save all fields correctly."""
    client = login(club_admin)
    tag1 = ItemTag.objects.create(club=club, name="Tag1")
    tag2 = ItemTag.objects.create(club=club, name="Tag2")
    tag3 = ItemTag.objects.create(club=club, name="Tag3")

    response = post(
        client,
        reverse("items:enchantment_create", args=[club.slug]),
        data={
            "name_pattern": "Magic{base}Sword",
            "flat_pp": 0,
            "flat_gp": 1,
            "flat_sp": 5,
            "flat_cp": 0,  # 1 gp + 5 sp = 150 cp
            "rarity": "rare",
            "description": "A magical sword",
            "traits": "Sharp, glowing",
            "gm_details": "Only GM sees this",
            "no_starting_equipment": "on",
            "cannot_be_removed": "on",
            "choice_label": "Damage type",
            "choices": "Fire\nCold\nLightning",
            "tags_added": [tag1.pk, tag2.pk],
            "tags_removed": [tag3.pk],
            "require_all": [tag1.pk],
            "require_any": [tag2.pk],
            "require_none": [tag3.pk],
        },
        user=club_admin,
    )
    assert response.redirect_chain[0][0] == reverse("items:enchantments", args=[club.slug])

    enc = Enchantment.objects.get(club=club, name_pattern="Magic{base}Sword")
    assert enc.flat_cp == 150
    assert enc.rarity == "rare"
    assert enc.description == "A magical sword"
    assert enc.traits == "Sharp, glowing"
    assert enc.gm_details == "Only GM sees this"
    assert enc.no_starting_equipment is True
    assert enc.cannot_be_removed is True
    assert enc.choice_label == "Damage type"
    assert enc.choices == ["Fire", "Cold", "Lightning"]
    assert set(enc.tags_added.values_list("pk", flat=True)) == {tag1.pk, tag2.pk}
    assert set(enc.tags_removed.values_list("pk", flat=True)) == {tag3.pk}
    assert set(enc.require_all.values_list("pk", flat=True)) == {tag1.pk}
    assert set(enc.require_any.values_list("pk", flat=True)) == {tag2.pk}
    assert set(enc.require_none.values_list("pk", flat=True)) == {tag3.pk}


@pytest.mark.story("U215")
def test_enchantment_create_pattern_two_base_refused(client, db, club, club_admin, login):
    """Pattern with two {base} should be refused."""
    client = login(club_admin)
    response = client.post(
        reverse("items:enchantment_create", args=[club.slug]),
        data={
            "name_pattern": "{base}Magic{base}Sword",
            "flat_cp": 100,
        },
    )
    assert response.status_code == 200
    err = response.context["form"].errors["name_pattern"]
    assert "The pattern must contain {base} exactly once." in err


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


@pytest.mark.story("U208")
def test_enchantment_edit_round_trip(client, db, club, club_admin, login):
    client = login(club_admin)
    enc = Enchantment.objects.create(
        club=club,
        name_pattern="{base} +1",
        choices=["Fire", "Cold"],
        choice_label="Damage",
        retired=True,
        flat_cp=100,
    )
    tag_fields = ("tags_added", "tags_removed", "require_all", "require_any", "require_none")
    saved_tags = {
        field: ItemTag.objects.create(club=club, name=field, retired=True) for field in tag_fields
    }
    active_tag = ItemTag.objects.create(club=club, name="Active")
    for field, tag in saved_tags.items():
        getattr(enc, field).add(tag)
    url = reverse("items:enchantment_edit", args=[club.slug, enc.pk])
    list_url = reverse("items:enchantments", args=[club.slug])
    listing = client.get(list_url, {"retired": "1"})
    assert f'href="{url}"' in listing.content.decode()

    form = client.get(url).context["form"]
    assert form["name_pattern"].value() == "{base} +1"
    assert form["flat"].value() == 100
    assert form["choices"].value() == "Fire\nCold"
    assert form["choice_label"].value() == "Damage"
    for field, tag in saved_tags.items():
        assert form[field].value() == [tag.pk]
        assert set(form.fields[field].queryset) == {active_tag, tag}

    response = client.post(
        url,
        {
            "name_pattern": "{base} +2",
            "flat_cp": 200,
            "choices": "Lightning\nThunder",
            "choice_label": "Element",
            **{field: [active_tag.pk] for field in tag_fields},
        },
    )
    assert response.status_code == 302
    assert response.url == list_url
    enc.refresh_from_db()
    assert enc.name_pattern == "{base} +2"
    assert enc.flat_cp == 200
    assert enc.retired
    form = client.get(url).context["form"]
    assert form["choices"].value() == "Lightning\nThunder"
    assert form["choice_label"].value() == "Element"
    for field in tag_fields:
        assert form[field].value() == [active_tag.pk]


@pytest.mark.story("U208")
def test_enchantment_edit_can_clear_choices_and_label(client, db, club, club_admin, login):
    client = login(club_admin)
    enc = Enchantment.objects.create(
        club=club,
        name_pattern="{base} +1",
        choices=["Fire"],
        choice_label="Damage",
    )
    url = reverse("items:enchantment_edit", args=[club.slug, enc.pk])

    response = client.post(
        url, {"name_pattern": enc.name_pattern, "choices": "", "choice_label": ""}
    )

    assert response.status_code == 302
    enc.refresh_from_db()
    assert enc.choices == []
    assert enc.choice_label == ""


@pytest.mark.story("U208")
def test_enchantment_edit_empty_tag_field_excludes_retired_tags(
    client, db, club, club_admin, login
):
    client = login(club_admin)
    enc = Enchantment.objects.create(club=club, name_pattern="{base} +1")
    ItemTag.objects.create(club=club, name="Retired", retired=True)
    active_tag = ItemTag.objects.create(club=club, name="Active")
    url = reverse("items:enchantment_edit", args=[club.slug, enc.pk])

    form = client.get(url).context["form"]

    assert list(form.fields["tags_added"].queryset) == [active_tag]


@pytest.mark.story("U211")
def test_enchantment_edit_updates_existing_generated_item(client, db, club, club_admin, login):
    from items.tests.factories import make_arrows, make_generated_item

    client = login(club_admin)
    base = make_arrows(club)
    mundane = ItemTag.objects.create(club=club, name="Mundane")
    magic = ItemTag.objects.create(club=club, name="Magic")
    base.tags.add(mundane)
    enc = Enchantment.objects.create(club=club, name_pattern="{base} +1", flat_cp=5)
    generated = make_generated_item(base, enc)
    assert generated.name == "Arrows +1"
    assert generated.value_cp == 200
    assert list(generated.tags.all()) == [mundane]

    response = client.post(
        reverse("items:enchantment_edit", args=[club.slug, enc.pk]),
        {
            "name_pattern": "Silver {base}",
            "flat_cp": 15,
            "tags_added": [magic.pk],
            "tags_removed": [mundane.pk],
        },
    )

    assert response.status_code == 302
    generated.refresh_from_db()
    assert generated.name == "Silver Arrows"
    assert generated.value_cp == 400
    assert list(generated.tags.all()) == [magic]


@pytest.mark.story("U207")
@pytest.mark.parametrize("role", ["game_master", "player"])
def test_enchantment_edit_non_admin_refused(client, db, club, role, request, login):
    client = login(request.getfixturevalue(role))
    enc = Enchantment.objects.create(club=club, name_pattern="{base} +1")
    url = reverse("items:enchantment_edit", args=[club.slug, enc.pk])

    assert client.get(url).status_code == 403
    assert client.post(url, {"name_pattern": "{base} +2"}).status_code == 403
    enc.refresh_from_db()
    assert enc.name_pattern == "{base} +1"


@pytest.mark.story("U207")
def test_enchantment_edit_other_club_refused(client, db, club, other_club, club_admin, login):
    client = login(club_admin)
    enc = Enchantment.objects.create(club=other_club, name_pattern="{base} +1")
    url = reverse("items:enchantment_edit", args=[club.slug, enc.pk])

    assert client.get(url).status_code == 404
    assert client.post(url, {"name_pattern": "{base} +2"}).status_code == 404
    enc.refresh_from_db()
    assert enc.name_pattern == "{base} +1"


@pytest.mark.story("U207")
@pytest.mark.parametrize(
    ("pattern", "error"),
    [
        ("No placeholder", "The pattern must contain {base} exactly once."),
        ("{base} and {base}", "The pattern must contain {base} exactly once."),
        ("SILVER {base}", "An enchantment with this pattern already exists."),
    ],
)
def test_enchantment_edit_rejects_invalid_pattern(
    client, db, club, club_admin, login, pattern, error
):
    client = login(club_admin)
    enc = Enchantment.objects.create(club=club, name_pattern="{base} +1", flat_cp=100)
    Enchantment.objects.create(club=club, name_pattern="Silver {base}")
    url = reverse("items:enchantment_edit", args=[club.slug, enc.pk])

    response = client.post(url, {"name_pattern": pattern, "flat_cp": 200})

    assert response.status_code == 200
    assert error in response.context["form"].errors["name_pattern"]
    enc.refresh_from_db()
    assert enc.name_pattern == "{base} +1"
    assert enc.flat_cp == 100
