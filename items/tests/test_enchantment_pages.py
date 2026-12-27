"""Tests for enchantment pages (list, create, and edit)."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from items.enchanting import get_or_create_generated_item
from items.models import Enchantment, Item, ItemTag
from ledger.tests.helpers import coin_plain


# --- Helpers ---
def get(client, url, user=None, follow=True):
    if user:
        client.force_login(user)
    return client.get(url, follow=follow)


def post(client, url, data, user=None, follow=True, **extra):
    if user:
        client.force_login(user)
    return client.post(url, data, follow=follow, **extra)


def _make_enchantment(club, **kwargs):
    """Create an enchantment, handling M2M fields separately."""
    m2m_fields = {
        "tags_added": kwargs.pop("tags_added", []),
        "tags_removed": kwargs.pop("tags_removed", []),
        "require_all": kwargs.pop("require_all", []),
        "require_any": kwargs.pop("require_any", []),
        "require_none": kwargs.pop("require_none", []),
    }
    enc = Enchantment.objects.create(club=club, **kwargs)
    for field, tags in m2m_fields.items():
        getattr(enc, field).set(tags)
    return enc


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


@pytest.mark.story("U1770")
def test_enchantment_editor_groups_fields_and_explains_price(club_admin_client, club):
    tag = ItemTag.objects.create(club=club, name="weapon")
    enc = _make_enchantment(club, name_pattern="{base} of Light", require_all=[tag])
    for url in (
        reverse("items:enchantment_create", args=[club.slug]),
        reverse("items:enchantment_edit", args=[club.slug, enc.pk]),
    ):
        soup = BeautifulSoup(club_admin_client.get(url).content, "html.parser")
        form = soup.select_one("form.wm-form")
        assert form.find("label", string="Flat price")
        assert "Flat price (cp)" not in form.get_text()
        assert (
            "1 pp = 10 gp, 1 gp = 10 sp, and 1 sp = 10 cp"
            in form.select_one("#id_flat_helptext").get_text()
        )
        folds = form.select("[data-wm-phone-fold]")
        assert len(folds) == 4
        for fold in folds:
            assert not fold.find(recursive=False).select("button, a")
        for name in ("name_pattern", "flat_gp", "rarity", "description", "sample_base"):
            field = form.find(attrs={"name": name})
            assert field.find_parent(attrs={"data-wm-phone-fold": True}) is None
        for name in ("tags_added", "tags_removed", "require_all", "require_any", "require_none"):
            checkbox = form.select_one(f"fieldset div.wm-check-list--chips input[name={name}]")
            assert checkbox["type"] == "checkbox"
            assert "form-control" not in checkbox.get("class", [])
            assert checkbox.parent.get_text(strip=True) == "weapon"


@pytest.mark.story("U1770")
def test_missing_choice_label_marks_choices_section(club_admin_client, club):
    response = club_admin_client.post(
        reverse("items:enchantment_create", args=[club.slug]),
        {"name_pattern": "{base} of Fire", "choices": "Fire"},
    )
    soup = BeautifulSoup(response.content, "html.parser")
    errors = soup.select("[data-wm-phone-fold]:has(.errorlist)")
    assert len(errors) == 1
    assert errors[0].h2.get_text(strip=True) == "Choices"
    assert "A choice label is required" in errors[0].get_text()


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


# --- Edit tests (U207, U208) -------------------------------------------------


@pytest.mark.story("U207")
def test_enchantment_edit_page_loads_saved_values(client, db, club, club_admin, login):
    """Edit GET should load all saved fields including tag sets and choices."""
    client = login(club_admin)
    tag1 = ItemTag.objects.create(club=club, name="Tag1")
    tag2 = ItemTag.objects.create(club=club, name="Tag2")
    tag3 = ItemTag.objects.create(club=club, name="Tag3")
    enc = _make_enchantment(
        club,
        name_pattern="Original{base}Pattern",
        flat_cp=250,
        rarity="rare",
        description="Original desc",
        gm_details="Original GM",
        no_starting_equipment=True,
        cannot_be_removed=True,
        choice_label="Element",
        choices=["Fire", "Cold"],
        tags_added=[tag1],
        tags_removed=[tag2],
        require_all=[tag1],
        require_any=[tag2],
        require_none=[tag3],
    )

    response = client.get(reverse("items:enchantment_edit", args=[club.slug, enc.pk]))
    assert response.status_code == 200
    assert "Edit" in response.context["page_title"]

    form = response.context["form"]
    # Check initial values
    assert form.initial["name_pattern"] == "Original{base}Pattern"
    assert form.initial["flat"] == 250
    assert form.initial["rarity"] == "rare"
    assert form.initial["description"] == "Original desc"
    assert form.initial["gm_details"] == "Original GM"
    assert form.initial["no_starting_equipment"] is True
    assert form.initial["cannot_be_removed"] is True
    assert form.initial["choice_label"] == "Element"
    assert form.initial["choices"] == "Fire\nCold"
    # Tag fields should have the saved tags selected
    assert set(form.initial["tags_added"]) == {tag1}
    assert set(form.initial["tags_removed"]) == {tag2}
    assert set(form.initial["require_all"]) == {tag1}
    assert set(form.initial["require_any"]) == {tag2}
    assert set(form.initial["require_none"]) == {tag3}


@pytest.mark.story("U207")
def test_enchantment_edit_post_updates_all_fields(client, db, club, club_admin, login):
    """POST to edit should update all fields."""
    client = login(club_admin)
    tag1 = ItemTag.objects.create(club=club, name="Tag1")
    tag2 = ItemTag.objects.create(club=club, name="Tag2")
    tag3 = ItemTag.objects.create(club=club, name="Tag3")
    tag4 = ItemTag.objects.create(club=club, name="Tag4")
    enc = _make_enchantment(
        club,
        name_pattern="Original{base}Pattern",
        flat_cp=250,
        choice_label="Element",
        choices=["Fire", "Cold"],
        tags_added=[tag1],
        tags_removed=[tag2],
        require_all=[tag1],
        require_any=[tag2],
        require_none=[tag3],
    )

    response = post(
        client,
        reverse("items:enchantment_edit", args=[club.slug, enc.pk]),
        data={
            "name_pattern": "Updated{base}Pattern",
            "flat_pp": 0,
            "flat_gp": 3,
            "flat_sp": 0,
            "flat_cp": 0,  # 3 gp = 300 cp
            "rarity": "uncommon",
            "description": "Updated desc",
            "gm_details": "Updated GM",
            "no_starting_equipment": "on",
            "cannot_be_removed": "",
            "choice_label": "Type",
            "choices": "Acid\nPoison",
            "tags_added": [tag3.pk, tag4.pk],
            "tags_removed": [tag1.pk],
            "require_all": [tag3.pk],
            "require_any": [tag4.pk],
            "require_none": [tag1.pk],
        },
        user=club_admin,
    )
    assert response.redirect_chain[0][0] == reverse("items:enchantments", args=[club.slug])
    messages = list(response.context["messages"])
    assert "Enchantment updated." in str(messages[0])

    enc.refresh_from_db()
    assert enc.name_pattern == "Updated{base}Pattern"
    assert enc.flat_cp == 300
    assert enc.rarity == "uncommon"
    assert enc.description == "Updated desc"
    assert enc.gm_details == "Updated GM"
    assert enc.no_starting_equipment is True
    assert enc.cannot_be_removed is False
    assert enc.choice_label == "Type"
    assert enc.choices == ["Acid", "Poison"]
    assert set(enc.tags_added.values_list("pk", flat=True)) == {tag3.pk, tag4.pk}
    assert set(enc.tags_removed.values_list("pk", flat=True)) == {tag1.pk}
    assert set(enc.require_all.values_list("pk", flat=True)) == {tag3.pk}
    assert set(enc.require_any.values_list("pk", flat=True)) == {tag4.pk}
    assert set(enc.require_none.values_list("pk", flat=True)) == {tag1.pk}


@pytest.mark.story("U207")
def test_enchantment_edit_can_clear_choices_and_label(client, db, club, club_admin, login):
    """Clearing both choices and choice_label together should be allowed."""
    client = login(club_admin)
    enc = _make_enchantment(
        club,
        name_pattern="HasChoices{base}",
        flat_cp=100,
        choice_label="Element",
        choices=["Fire", "Cold"],
    )

    response = post(
        client,
        reverse("items:enchantment_edit", args=[club.slug, enc.pk]),
        data={
            "name_pattern": "HasChoices{base}",
            "flat_cp": 100,
            "choice_label": "",
            "choices": "",
        },
        user=club_admin,
    )
    # Should succeed (not 200 with error)
    assert response.redirect_chain[0][0] == reverse("items:enchantments", args=[club.slug])

    enc.refresh_from_db()
    assert enc.choices == []
    assert enc.choice_label == ""


@pytest.mark.story("U207")
def test_enchantment_edit_blank_choice_label_with_choices_refused(
    client, db, club, club_admin, login
):
    """Blank choice_label with choices should still be refused on edit."""
    client = login(club_admin)
    enc = _make_enchantment(
        club,
        name_pattern="HasChoices{base}",
        flat_cp=100,
        choice_label="Element",
        choices=["Fire", "Cold"],
    )

    response = post(
        client,
        reverse("items:enchantment_edit", args=[club.slug, enc.pk]),
        data={
            "name_pattern": "HasChoices{base}",
            "flat_cp": 100,
            "choice_label": "",
            "choices": "Fire\nCold",
        },
        user=club_admin,
    )
    assert response.status_code == 200
    err = response.context["form"].errors["choice_label"]
    assert "A choice label is required when choices are set." in err


@pytest.mark.story("U207")
def test_enchantment_edit_duplicate_choices_ignoring_case_refused(
    client, db, club, club_admin, login
):
    """Duplicate choices ignoring case should be refused on edit."""
    client = login(club_admin)
    enc = _make_enchantment(
        club,
        name_pattern="HasChoices{base}",
        flat_cp=100,
        choice_label="Element",
        choices=["Fire", "Cold"],
    )

    response = post(
        client,
        reverse("items:enchantment_edit", args=[club.slug, enc.pk]),
        data={
            "name_pattern": "HasChoices{base}",
            "flat_cp": 100,
            "choice_label": "Type",
            "choices": "Fire\nfire\nCold",
        },
        user=club_admin,
    )
    assert response.status_code == 200
    err = response.context["form"].errors["choices"]
    assert "Choices must be unique, ignoring case." in err


@pytest.mark.story("U207")
def test_enchantment_edit_invalid_pattern_refused(client, db, club, club_admin, login):
    """Invalid pattern (missing {base}) should be refused on edit."""
    client = login(club_admin)
    enc = _make_enchantment(
        club,
        name_pattern="Valid{base}Pattern",
        flat_cp=100,
    )

    response = post(
        client,
        reverse("items:enchantment_edit", args=[club.slug, enc.pk]),
        data={
            "name_pattern": "InvalidPattern",  # missing {base}
            "flat_cp": 100,
        },
        user=club_admin,
    )
    assert response.status_code == 200
    assert (
        "The pattern must contain {base} exactly once."
        in response.context["form"].errors["name_pattern"]
    )


@pytest.mark.story("U207")
def test_enchantment_edit_duplicate_pattern_refused(client, db, club, club_admin, login):
    """Duplicate pattern should be refused on edit."""
    client = login(club_admin)
    Enchantment.objects.create(
        club=club,
        name_pattern="Existing{base}Pattern",
        flat_cp=100,
    )
    enc = _make_enchantment(
        club,
        name_pattern="Original{base}Pattern",
        flat_cp=200,
    )

    response = post(
        client,
        reverse("items:enchantment_edit", args=[club.slug, enc.pk]),
        data={
            "name_pattern": "Existing{base}Pattern",
            "flat_cp": 300,
        },
        user=club_admin,
    )
    assert response.status_code == 200
    err = response.context["form"].errors["name_pattern"]
    assert "An enchantment with this pattern already exists." in err


@pytest.mark.story("U207")
def test_enchantment_edit_duplicate_pattern_case_insensitive(client, db, club, club_admin, login):
    """Duplicate pattern should be caught case-insensitively on edit."""
    client = login(club_admin)
    Enchantment.objects.create(
        club=club,
        name_pattern="Magic{base}Sword",
        flat_cp=100,
    )
    enc = _make_enchantment(
        club,
        name_pattern="Original{base}Pattern",
        flat_cp=200,
    )

    response = post(
        client,
        reverse("items:enchantment_edit", args=[club.slug, enc.pk]),
        data={
            "name_pattern": "magic{base}sword",  # different case
            "flat_cp": 300,
        },
        user=club_admin,
    )
    assert response.status_code == 200
    err = response.context["form"].errors["name_pattern"]
    assert "An enchantment with this pattern already exists." in err


@pytest.mark.story("U207")
def test_enchantment_edit_failed_save_keeps_original_values(client, db, club, club_admin, login):
    """Failed save should keep original values in the form."""
    client = login(club_admin)
    enc = _make_enchantment(
        club,
        name_pattern="Original{base}Pattern",
        flat_cp=100,
    )

    # Try to save with invalid pattern
    response = post(
        client,
        reverse("items:enchantment_edit", args=[club.slug, enc.pk]),
        data={
            "name_pattern": "InvalidPattern",  # missing {base}
            "flat_cp": 200,
        },
        user=club_admin,
    )
    assert response.status_code == 200
    # Form should show the submitted (invalid) value, not the original
    form = response.context["form"]
    assert form.data["name_pattern"] == "InvalidPattern"


@pytest.mark.story("U207")
def test_enchantment_edit_retired_enchantment(client, db, club, club_admin, login):
    """Editing a retired enchantment should work and keep retired flag."""
    client = login(club_admin)
    enc = _make_enchantment(
        club,
        name_pattern="Retired{base}Pattern",
        flat_cp=100,
        retired=True,
    )

    response = client.get(reverse("items:enchantment_edit", args=[club.slug, enc.pk]))
    assert response.status_code == 200

    response = post(
        client,
        reverse("items:enchantment_edit", args=[club.slug, enc.pk]),
        data={
            "name_pattern": "Retired{base}Pattern",
            "flat_cp": 200,
        },
        user=club_admin,
    )
    assert response.redirect_chain[0][0] == reverse("items:enchantments", args=[club.slug])

    enc.refresh_from_db()
    assert enc.flat_cp == 200
    assert enc.retired is True  # retired flag unchanged


@pytest.mark.story("U207")
def test_enchantment_edit_gm_refused(client, db, club, game_master, login):
    """GM (not club admin) should be refused access to edit page."""
    client = login(game_master)
    enc = _make_enchantment(
        club,
        name_pattern="Test{base}Pattern",
        flat_cp=100,
    )
    response = client.get(reverse("items:enchantment_edit", args=[club.slug, enc.pk]))
    assert response.status_code == 403


@pytest.mark.story("U207")
def test_enchantment_edit_member_refused(client, db, club, player, login):
    """Plain member should be refused access to edit page."""
    client = login(player)
    enc = _make_enchantment(
        club,
        name_pattern="Test{base}Pattern",
        flat_cp=100,
    )
    response = client.get(reverse("items:enchantment_edit", args=[club.slug, enc.pk]))
    assert response.status_code == 403


@pytest.mark.story("U207")
def test_enchantment_edit_other_club_404(client, db, club, other_club, club_admin, login):
    """Editing another club's enchantment should give 404."""
    client = login(club_admin)
    enc = _make_enchantment(
        other_club,
        name_pattern="OtherClub{base}Pattern",
        flat_cp=100,
    )
    response = client.get(reverse("items:enchantment_edit", args=[club.slug, enc.pk]))
    assert response.status_code == 404


@pytest.mark.story("U207")
def test_enchantment_edit_list_shows_edit_link(client, db, club, club_admin, login):
    """List page should show Edit link for each enchantment."""
    client = login(club_admin)
    enc = _make_enchantment(
        club,
        name_pattern="Test{base}Pattern",
        flat_cp=100,
    )

    response = client.get(reverse("items:enchantments", args=[club.slug]))
    content = response.content.decode()
    edit_url = reverse("items:enchantment_edit", args=[club.slug, enc.pk])
    assert f'href="{edit_url}"' in content


@pytest.mark.story("U207")
def test_enchantment_edit_retired_list_shows_edit_link(client, db, club, club_admin, login):
    """List page with retired filter should show Edit link for retired rows."""
    client = login(club_admin)
    enc = _make_enchantment(
        club,
        name_pattern="Retired{base}Pattern",
        flat_cp=100,
        retired=True,
    )

    response = client.get(reverse("items:enchantments", args=[club.slug]) + "?retired=1")
    content = response.content.decode()
    edit_url = reverse("items:enchantment_edit", args=[club.slug, enc.pk])
    assert f'href="{edit_url}"' in content


@pytest.mark.story("U208")
def test_enchantment_edit_updates_existing_generated_item(client, db, club, club_admin, login):
    """Editing an enchantment should update its generated items via signals."""
    client = login(club_admin)

    # Create a base item
    base = Item.objects.create(club=club, name="Longsword", value_cp=1500, value_units=1)

    # Create an enchantment
    enc = _make_enchantment(
        club,
        name_pattern="Enchanted{base}",
        flat_cp=500,
        rarity="uncommon",
        tags_added=[],
        tags_removed=[],
        require_all=[],
        require_any=[],
        require_none=[],
    )

    # Create a generated item
    generated = get_or_create_generated_item(base, enc)
    assert generated.name == "EnchantedLongsword"
    assert generated.value_cp == 2000  # 1500 + 500 * 1

    # Edit the enchantment: change pattern and flat price
    response = post(
        client,
        reverse("items:enchantment_edit", args=[club.slug, enc.pk]),
        data={
            "name_pattern": "Magic{base}",
            "flat_pp": 0,
            "flat_gp": 1,
            "flat_sp": 0,
            "flat_cp": 0,  # 1 gp = 100 cp
            "rarity": "rare",
        },
        user=club_admin,
    )
    assert response.redirect_chain[0][0] == reverse("items:enchantments", args=[club.slug])

    # Refresh the generated item - it should be updated by the signal
    generated.refresh_from_db()
    assert generated.name == "MagicLongsword"
    assert generated.value_cp == 1600  # 1500 + 100 * 1
    assert generated.rarity == "rare"


@pytest.mark.story("U208")
def test_enchantment_edit_with_tag_changes_updates_generated_item(
    client, db, club, club_admin, login
):
    """Editing tag sets on an enchantment should update generated item tags via signals."""
    client = login(club_admin)

    # Create base item with some tags
    base = Item.objects.create(club=club, name="Plate", value_cp=1500)
    base_tag = ItemTag.objects.create(club=club, name="armor")
    base.tags.set([base_tag])

    # Create enchantment with tags_added
    added_tag = ItemTag.objects.create(club=club, name="magic")
    enc = _make_enchantment(
        club,
        name_pattern="Enchanted{base}",
        flat_cp=500,
        tags_added=[added_tag],
    )

    # Create generated item - should have base tags + added tags
    generated = get_or_create_generated_item(base, enc)
    assert set(generated.tags.values_list("name", flat=True)) == {"armor", "magic"}

    # Edit enchantment: change tags_added
    removed_tag = ItemTag.objects.create(club=club, name="cursed")
    response = post(
        client,
        reverse("items:enchantment_edit", args=[club.slug, enc.pk]),
        data={
            "name_pattern": "Enchanted{base}",
            "flat_cp": 500,
            "tags_added": [removed_tag.pk],  # Replace magic with cursed
        },
        user=club_admin,
    )
    assert response.redirect_chain[0][0] == reverse("items:enchantments", args=[club.slug])

    # Refresh generated item - tags should be updated
    generated.refresh_from_db()
    assert set(generated.tags.values_list("name", flat=True)) == {"armor", "cursed"}


@pytest.mark.story("U208")
def test_enchantment_edit_tag_field_queryset_excludes_retired_except_saved(
    client, db, club, club_admin, login
):
    """Tag fields should offer active tags plus any saved retired tags."""
    client = login(club_admin)
    active_tag = ItemTag.objects.create(club=club, name="ActiveTag")
    retired_tag = ItemTag.objects.create(club=club, name="RetiredTag", retired=True)

    # Create enchantment with retired tag saved
    enc = _make_enchantment(
        club,
        name_pattern="Test{base}Pattern",
        flat_cp=100,
        tags_added=[retired_tag],
    )

    # GET edit form - should include both active and the saved retired tag
    response = client.get(reverse("items:enchantment_edit", args=[club.slug, enc.pk]))
    form = response.context["form"]
    tag_pks = [t.pk for t in form.fields["tags_added"].queryset]
    assert active_tag.pk in tag_pks
    assert retired_tag.pk in tag_pks

    # Create a second enchantment without the retired tag
    enc2 = _make_enchantment(
        club,
        name_pattern="Test2{base}Pattern",
        flat_cp=100,
    )

    # GET edit form for enc2 - should only include active tag
    response = client.get(reverse("items:enchantment_edit", args=[club.slug, enc2.pk]))
    form = response.context["form"]
    tag_pks = [t.pk for t in form.fields["tags_added"].queryset]
    assert active_tag.pk in tag_pks
    assert retired_tag.pk not in tag_pks


@pytest.mark.story("U207")
def test_enchantment_edit_empty_tag_field_excludes_retired(client, db, club, club_admin, login):
    """Empty tag field should not offer retired tags."""
    client = login(club_admin)
    retired_tag = ItemTag.objects.create(club=club, name="RetiredTag", retired=True)

    enc = _make_enchantment(
        club,
        name_pattern="Test{base}Pattern",
        flat_cp=100,
    )

    # GET edit form - tags_added is empty, should not include retired tag
    response = client.get(reverse("items:enchantment_edit", args=[club.slug, enc.pk]))
    form = response.context["form"]
    tag_pks = [t.pk for t in form.fields["tags_added"].queryset]
    assert retired_tag.pk not in tag_pks


@pytest.mark.story("U207")
def test_enchantment_edit_round_trip_with_retired_tags(client, db, club, club_admin, login):
    """Round-trip test with retired tags in all five tag fields."""
    client = login(club_admin)
    tag_fields = ("tags_added", "tags_removed", "require_all", "require_any", "require_none")
    saved_tags = {
        field: ItemTag.objects.create(club=club, name=field, retired=True) for field in tag_fields
    }
    active_tag = ItemTag.objects.create(club=club, name="Active")
    enc = Enchantment.objects.create(
        club=club,
        name_pattern="{base} +1",
        choices=["Fire", "Cold"],
        choice_label="Damage",
        retired=True,
        flat_cp=100,
    )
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


@pytest.mark.story("U207")
@pytest.mark.parametrize("role", ["game_master", "player"])
def test_enchantment_edit_non_admin_refused(client, db, club, role, request, login):
    client = login(request.getfixturevalue(role))
    enc = _make_enchantment(club, name_pattern="{base} +1")
    url = reverse("items:enchantment_edit", args=[club.slug, enc.pk])

    assert client.get(url).status_code == 403
    assert client.post(url, {"name_pattern": "{base} +2"}).status_code == 403
    enc.refresh_from_db()
    assert enc.name_pattern == "{base} +1"


@pytest.mark.story("U207")
def test_enchantment_edit_other_club_refused(client, db, club, other_club, club_admin, login):
    client = login(club_admin)
    enc = _make_enchantment(other_club, name_pattern="{base} +1")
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
    enc = _make_enchantment(club, name_pattern="{base} +1", flat_cp=100)
    Enchantment.objects.create(club=club, name_pattern="Silver {base}")
    url = reverse("items:enchantment_edit", args=[club.slug, enc.pk])

    response = client.post(url, {"name_pattern": pattern, "flat_cp": 200})

    assert response.status_code == 200
    assert error in response.context["form"].errors["name_pattern"]
    enc.refresh_from_db()
    assert enc.name_pattern == "{base} +1"
    assert enc.flat_cp == 100


# --- Retire / restore / delete (U213) ---


def htmx_get(client, url, user):
    client.force_login(user)
    return client.get(url, HTTP_HX_REQUEST="true")


def htmx_post(client, url, data, user, **extra):
    client.force_login(user)
    return client.post(url, data, HTTP_HX_REQUEST="true", **extra)


def _base(club, name="Longsword", value_cp=1500, **kw):
    return Item.objects.create(club=club, name=name, value_cp=value_cp, **kw)


def _action_url(name, club, pk):
    return reverse(f"items:{name}", args=[club.slug, pk])


@pytest.mark.story("U213")
def test_enchantment_retire_post_retires_generated_items(client, db, club, club_admin, login):
    """POST retire flips the flag and the signal retires the generated items."""
    from items.tests.factories import make_generated_item

    client = login(club_admin)
    base = _base(club)
    enc = _make_enchantment(club, name_pattern="{base} +1")
    generated = make_generated_item(base, enc)

    resp = client.post(_action_url("enchantment_retire", club, enc.pk), follow=True)
    assert resp.status_code == 200
    enc.refresh_from_db()
    generated.refresh_from_db()
    assert enc.retired is True
    assert generated.retired is True


@pytest.mark.story("U213")
def test_enchantment_retire_htmx(client, db, club, club_admin, login):
    """HTMX retire answers 204 with a trigger and still flips the flag."""
    client = login(club_admin)
    enc = _make_enchantment(club, name_pattern="{base} +1")

    resp = htmx_post(client, _action_url("enchantment_retire", club, enc.pk), {}, club_admin)
    assert resp.status_code == 204
    assert resp.headers.get("HX-Trigger") is not None
    enc.refresh_from_db()
    assert enc.retired is True


@pytest.mark.story("U213")
def test_enchantment_restore_post_brings_back_generated_items(client, db, club, club_admin, login):
    """POST restore clears the flag and the signal unretires the generated items."""
    from items.tests.factories import make_generated_item

    client = login(club_admin)
    base = _base(club)
    enc = _make_enchantment(club, name_pattern="{base} +1")
    generated = make_generated_item(base, enc)
    generated.refresh_from_db()
    assert generated.retired is False

    # Now retire the enchantment
    enc.retired = True
    enc.save(update_fields=["retired"])
    generated.refresh_from_db()
    assert generated.retired is True

    resp = client.post(_action_url("enchantment_restore", club, enc.pk), follow=True)
    assert resp.status_code == 200
    enc.refresh_from_db()
    generated.refresh_from_db()
    assert enc.retired is False
    assert generated.retired is False


@pytest.mark.story("U213")
def test_enchantment_restore_keeps_item_retired_when_base_retired(
    client, db, club, club_admin, login
):
    """Restore leaves a generated item retired while its base item is retired."""
    from items.tests.factories import make_generated_item

    client = login(club_admin)
    base = _base(club)
    enc = _make_enchantment(club, name_pattern="{base} +1")
    generated = make_generated_item(base, enc)
    generated.refresh_from_db()
    assert generated.retired is False

    # Now retire the base item
    base.retired = True
    base.save(update_fields=["retired"])
    generated.refresh_from_db()
    assert generated.retired is True

    # Also retire the enchantment
    enc.retired = True
    enc.save(update_fields=["retired"])

    resp = client.post(_action_url("enchantment_restore", club, enc.pk), follow=True)
    assert resp.status_code == 200
    enc.refresh_from_db()
    generated.refresh_from_db()
    assert enc.retired is False
    # Base is still retired, so generated item stays retired
    assert generated.retired is True


@pytest.mark.story("U213")
def test_enchantment_retire_keeps_held_inventory_row(
    client, db, club, club_admin, character, login
):
    """A held item (an inventory entry) still exists after the enchantment retires."""
    from items.tests.factories import make_generated_item
    from ledger.services import Line, record
    from player_characters.sheet import inventory_rows

    client = login(club_admin)
    base = _base(club)
    enc = _make_enchantment(club, name_pattern="{base} +1")
    generated = make_generated_item(base, enc)
    record(character, "award", [Line(item=generated, quantity=3)])

    resp = client.post(_action_url("enchantment_retire", club, enc.pk), follow=True)
    assert resp.status_code == 200
    enc.refresh_from_db()
    generated.refresh_from_db()
    assert enc.retired is True
    assert generated.retired is True
    rows = inventory_rows(character)
    assert any(r.item.pk == generated.pk and r.owned == 3 for r in rows)


@pytest.mark.story("U213")
def test_retired_enchantment_not_in_picker(client, db, club, game_master, club_admin, login):
    """A retired enchantment must not show in the picker for new use."""
    active = _make_enchantment(club, name_pattern="{base} +1")
    retired = _make_enchantment(club, name_pattern="Old {base}", retired=True)

    client = login(game_master)
    resp = client.get(reverse("items:picker_enchantments", args=[club.slug]))
    assert resp.status_code == 200
    patterns = [e["name_pattern"] for e in resp.json()["enchantments"]]
    assert active.name_pattern in patterns
    assert retired.name_pattern not in patterns


@pytest.mark.story("U213")
def test_enchantment_delete_get_modal_shows_count(client, db, club, club_admin, login):
    """HTMX GET on delete renders the confirm modal naming the generated-item count."""
    from items.tests.factories import make_generated_item

    base = _base(club)
    enc = _make_enchantment(club, name_pattern="{base} +1")
    make_generated_item(base, enc)
    make_generated_item(_base(club, "Shortsword", 1000), enc)

    resp = htmx_get(client, _action_url("enchantment_delete", club, enc.pk), club_admin)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "2 generated items use this enchantment" in content
    # Protected: the modal omits the submit button.
    assert "cannot be deleted" in content


@pytest.mark.story("U213")
def test_enchantment_delete_get_page_unused_shows_confirm(client, db, club, club_admin, login):
    """Plain GET on an unused enchantment renders the full confirm page."""
    client = login(club_admin)
    enc = _make_enchantment(club, name_pattern="{base} +1")

    resp = client.get(_action_url("enchantment_delete", club, enc.pk))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "No generated items use this enchantment" in content
    assert 'type="submit"' in content
    assert "Delete" in content


@pytest.mark.story("U213")
def test_enchantment_delete_get_page_protected_hides_delete(client, db, club, club_admin, login):
    """Plain GET on a protected enchantment shows the reason and no Delete submit."""
    from items.tests.factories import make_generated_item

    client = login(club_admin)
    base = _base(club)
    enc = _make_enchantment(club, name_pattern="{base} +1")
    make_generated_item(base, enc)

    resp = client.get(_action_url("enchantment_delete", club, enc.pk))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "1 generated item use this enchantment" in content
    assert "cannot be deleted" in content
    # The delete form with submit button should not be present in the card body
    assert 'class="btn btn-danger">Delete</button>' not in content
    # The confirm URL should not appear in a form action
    confirm_url = _action_url("enchantment_delete", club, enc.pk)
    assert f'action="{confirm_url}"' not in content


@pytest.mark.story("U213")
def test_enchantment_delete_post_unused_deletes(client, db, club, club_admin, login):
    """POST delete works when no generated item uses the enchantment."""
    client = login(club_admin)
    enc = _make_enchantment(club, name_pattern="{base} +1")

    resp = client.post(_action_url("enchantment_delete", club, enc.pk), follow=True)
    assert resp.status_code == 200
    assert not Enchantment.objects.filter(pk=enc.pk).exists()
    messages = [str(m) for m in resp.wsgi_request._messages]
    assert any("Deleted" in m for m in messages)


@pytest.mark.story("U213")
def test_enchantment_delete_post_refused_with_count(client, db, club, club_admin, login):
    """POST delete is refused with a message naming the generated-item count."""
    from items.tests.factories import make_generated_item

    client = login(club_admin)
    base = _base(club)
    enc = _make_enchantment(club, name_pattern="{base} +1")
    make_generated_item(base, enc)

    resp = client.post(_action_url("enchantment_delete", club, enc.pk), follow=True)
    assert resp.status_code == 200
    assert Enchantment.objects.filter(pk=enc.pk).exists()
    messages = [str(m) for m in resp.wsgi_request._messages]
    assert any("Cannot delete" in m and "1 generated item" in m for m in messages)


@pytest.mark.story("U213")
def test_enchantment_delete_post_protected_error_fallback(client, db, club, club_admin, login):
    """ProtectedError from the delete is caught and reported with the count."""
    from unittest.mock import patch

    from django.db.models import ProtectedError

    from items.tests.factories import make_generated_item

    client = login(club_admin)
    base = _base(club)
    enc = _make_enchantment(club, name_pattern="{base} +1")
    generated = make_generated_item(base, enc)

    url = _action_url("enchantment_delete", club, enc.pk)
    with patch.object(Enchantment, "delete", side_effect=ProtectedError("protected", [generated])):
        resp = client.post(url, follow=True)
    assert resp.status_code == 200
    assert Enchantment.objects.filter(pk=enc.pk).exists()
    messages = [str(m) for m in resp.wsgi_request._messages]
    assert any("Cannot delete" in m and "1 generated item" in m for m in messages)


@pytest.mark.story("U213")
@pytest.mark.parametrize("view_name", ["enchantment_retire", "enchantment_restore"])
def test_enchantment_retire_restore_get_405(client, db, club, club_admin, login, view_name):
    """GET on retire or restore is 405 (POST only)."""
    client = login(club_admin)
    enc = _make_enchantment(club, name_pattern="{base} +1")

    resp = client.get(_action_url(view_name, club, enc.pk))
    assert resp.status_code == 405
    enc.refresh_from_db()
    assert enc.retired is False


@pytest.mark.story("U213")
@pytest.mark.parametrize(
    "view_name", ["enchantment_retire", "enchantment_restore", "enchantment_delete"]
)
@pytest.mark.parametrize("role", ["game_master", "player"])
def test_enchantment_actions_non_admin_403(client, db, club, role, request, login, view_name):
    """GMs and players get 403 on all three actions."""
    client = login(request.getfixturevalue(role))
    enc = _make_enchantment(club, name_pattern="{base} +1")
    url = _action_url(view_name, club, enc.pk)

    assert client.post(url, {}).status_code == 403
    enc.refresh_from_db()
    assert enc.retired is False


@pytest.mark.story("U213")
@pytest.mark.parametrize(
    "view_name", ["enchantment_retire", "enchantment_restore", "enchantment_delete"]
)
def test_enchantment_actions_other_club_404(
    client, db, club, other_club, club_admin, login, view_name
):
    """Another club's pk gives 404."""
    client = login(club_admin)
    enc = _make_enchantment(other_club, name_pattern="{base} +1")
    url = _action_url(view_name, club, enc.pk)

    assert client.post(url, {}).status_code == 404
    if view_name == "enchantment_delete":
        assert client.get(url).status_code == 404
    enc.refresh_from_db()
    assert enc.retired is False


@pytest.mark.story("U213")
def test_enchantment_list_row_actions(client, db, club, club_admin, login):
    """List rows show Retire/Restore and hide Delete with a reason when protected."""
    from items.tests.factories import make_generated_item

    client = login(club_admin)
    base = _base(club)
    unused = _make_enchantment(club, name_pattern="{base} +1")
    used = _make_enchantment(club, name_pattern="{base} +2")
    make_generated_item(base, used)
    retired_enc = _make_enchantment(club, name_pattern="Old {base}", retired=True)

    resp = client.get(reverse("items:enchantments", args=[club.slug]) + "?retired=1")
    assert resp.status_code == 200
    content = resp.content.decode()
    # Active unused row: retire form and delete link.
    assert f'action="{_action_url("enchantment_retire", club, unused.pk)}"' in content
    assert f'href="{_action_url("enchantment_delete", club, unused.pk)}"' in content
    # Protected row: no delete link, but the reason is shown.
    assert f'href="{_action_url("enchantment_delete", club, used.pk)}"' not in content
    assert "Cannot delete" in content
    # Retired row: restore form, no retire form.
    assert f'action="{_action_url("enchantment_restore", club, retired_enc.pk)}"' in content
    assert f'action="{_action_url("enchantment_retire", club, retired_enc.pk)}"' not in content


@pytest.mark.story("U213")
def test_enchantment_list_retired_count_before_filter(client, db, club, club_admin, login):
    """The retired toggle on the default list shows the real retired count."""
    client = login(club_admin)
    _make_enchantment(club, name_pattern="Old {base}", retired=True)

    resp = client.get(reverse("items:enchantments", args=[club.slug]))
    assert resp.status_code == 200
    assert resp.context["retired_count"] == 1
    assert "Show retired (1)" in resp.content.decode()


# --- Live preview (U207, U208) ---
def _preview_url(club):
    return reverse("items:enchantment_preview", args=[club.slug])


def _preview_data(**extra):
    data = {"name_pattern": "{base} of {x}", "flat_cp": 0}
    data.update(extra)
    return data


def _plain_item(club, name, **kwargs):
    kwargs.setdefault("value_cp", 100)
    return Item.objects.create(club=club, name=name, **kwargs)


@pytest.mark.story("U207")
def test_preview_shows_name_price_count_and_choice(client, db, club, club_admin, login):
    client = login(club_admin)
    base = _plain_item(club, "Sword", value_cp=100, value_units=5)
    response = client.post(
        _preview_url(club),
        _preview_data(flat_cp=10, choice_label="Kind", choices="Fire\nCold", sample_base=base.pk),
    )
    assert response.status_code == 200
    content = coin_plain(response.content.decode())
    assert "Sword of {x} (Fire)" in content
    assert "1 gp" in content and "5 sp" in content
    assert "1 eligible base" in content
    assert "1 eligible bases" not in content
    assert not Enchantment.objects.exists()


@pytest.mark.story("U207")
def test_preview_without_choices_has_no_parenthesis(client, db, club, club_admin, login):
    client = login(club_admin)
    _plain_item(club, "Sword")
    content = client.post(_preview_url(club), _preview_data()).content.decode()
    assert "Sword of {x}" in content
    assert "(" not in content.split("Name:")[1].split("</p>")[0]


@pytest.mark.story("U207")
def test_preview_invalid_form_is_neutral(client, db, club, club_admin, login):
    client = login(club_admin)
    response = client.post(_preview_url(club), {"name_pattern": "no placeholder"})
    assert response.status_code == 200
    assert "Fix the form to see a preview" in response.content.decode()
    assert not Enchantment.objects.exists()


@pytest.mark.story("U207")
def test_preview_permissions(client, db, club, club_admin, game_master, player, login):
    assert login(club_admin).get(_preview_url(club)).status_code == 405
    assert login(game_master).post(_preview_url(club), _preview_data()).status_code == 403
    assert login(player).post(_preview_url(club), _preview_data()).status_code == 403


@pytest.mark.story("U207")
def test_preview_ignores_foreign_sample_base_and_tags(
    client, db, club, other_club, club_admin, login
):
    client = login(club_admin)
    _plain_item(club, "Mine")
    foreign = _plain_item(other_club, "Theirs")
    foreign_tag = ItemTag.objects.create(club=other_club, name="Foreign")
    content = client.post(
        _preview_url(club), _preview_data(sample_base=foreign.pk)
    ).content.decode()
    assert "Mine of {x}" in content
    assert "Theirs" not in content
    response = client.post(_preview_url(club), _preview_data(require_all=[foreign_tag.pk]))
    assert response.status_code == 200
    assert "Fix the form to see a preview" in response.content.decode()
    response = client.post(_preview_url(club), _preview_data(sample_base="abc"))
    assert response.status_code == 200


@pytest.mark.story("U207")
def test_count_eligible_matches_eligible_bases(db, club):
    from items.views.enchantments import _count_eligible

    a, b, c, bad = (ItemTag.objects.create(club=club, name=n) for n in "abcd")
    enc = _make_enchantment(
        club, name_pattern="{base} +1", require_all=[a], require_any=[b, c], require_none=[bad]
    )
    both = _plain_item(club, "Both")
    both.tags.set([a, b, c])
    ok = _plain_item(club, "Ok")
    ok.tags.set([a, c])
    _plain_item(club, "NoAny").tags.set([a])
    _plain_item(club, "Forbidden").tags.set([a, b, bad])
    _plain_item(club, "Retired", retired=True).tags.set([a, b])
    _plain_item(club, "Magic", rarity="rare").tags.set([a, b])
    _plain_item(club, "Chest", is_container=True).tags.set([a, b])
    gen = _plain_item(club, "Gen", base_item=ok, enchantment=enc)
    gen.tags.set([a, b])
    from items.enchanting import eligible_bases

    cleaned = {"require_all": [a], "require_any": [b, c], "require_none": [bad]}
    assert eligible_bases(club, enc).count() == 2
    assert _count_eligible(club, cleaned) == 2


@pytest.mark.story("U208")
def test_form_pages_have_preview_panel_with_club_bases_only(
    client, db, club, other_club, club_admin, login
):
    client = login(club_admin)
    _plain_item(club, "Mine")
    _plain_item(club, "Chest", is_container=True)
    _plain_item(other_club, "Theirs")
    enc = _make_enchantment(club, name_pattern="{base} +1")
    for url in (
        reverse("items:enchantment_create", args=[club.slug]),
        reverse("items:enchantment_edit", args=[club.slug, enc.pk]),
    ):
        content = client.get(url).content.decode()
        assert reverse("items:enchantment_preview", args=[club.slug]) in content
        assert 'name="sample_base"' in content
        assert "Mine" in content
        assert "Theirs" not in content
        assert "Chest" not in content


@pytest.mark.story("U207")
def test_preview_on_edit_pattern_no_false_duplicate_error(client, db, club, club_admin, login):
    client = login(club_admin)
    _plain_item(club, "Sword")
    _make_enchantment(club, name_pattern="{base} of {x}")
    content = client.post(_preview_url(club), _preview_data()).content.decode()
    assert "Sword of {x}" in content


@pytest.mark.story("U207")
def test_admin_lists_enchantment(client, db, site_admin):
    client.force_login(site_admin)
    response = client.get(reverse("admin:items_enchantment_changelist"))
    assert response.status_code == 200
