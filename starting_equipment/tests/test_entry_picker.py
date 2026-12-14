"""Tests for the shared item picker widget in starting equipment forms."""

import pytest
from django.urls import reverse

from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item
from items.widgets import ItemPickerWidget
from starting_equipment.forms import (
    BackgroundLineForm,
    ClassLineForm,
    MagicEntitlementForm,
)
from starting_equipment.models import (
    MagicEntitlement,
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
)

pytestmark = pytest.mark.django_db


def u(name, club, *ids):
    keys = {
        "class_entry_create": ["template_pk"],
        "class_entry_edit": ["template_pk", "pk"],
        "background_entry_edit": ["template_pk", "pk"],
        "magic_entitlement_create": ["template_pk"],
        "magic_entitlement_edit": ["template_pk", "pk"],
    }[name]
    kwargs = {"club_slug": club.slug, **dict(zip(keys, ids, strict=True))}
    return reverse(f"starting_equipment:{name}", kwargs=kwargs)


@pytest.fixture
def class_item(club):
    """Item for class equipment."""
    return Item.objects.create(club=club, name="Longsword", value_cp=1500)


@pytest.fixture
def class_item_2(club):
    """Second item for class equipment."""
    return Item.objects.create(club=club, name="Chain Mail", value_cp=7500)


@pytest.fixture
def bg_item(club):
    """Item for background equipment."""
    return Item.objects.create(club=club, name="Holy Symbol", value_cp=500)


@pytest.fixture
def class_entry(template, class_option_fighter):
    """Class entry for Fighter at levels 1-20."""
    return StartingEquipmentClassEntry.objects.create(
        template=template,
        class_option=class_option_fighter,
        min_level=1,
        max_level=20,
        coins_cp=1000,
    )


@pytest.fixture
def bg_entry(template, bg_option_acolyte):
    """Background entry for Acolyte."""
    return StartingEquipmentBackgroundEntry.objects.create(
        template=template,
        background_option=bg_option_acolyte,
        coins_cp=500,
    )


@pytest.fixture
def class_line(class_entry, class_item):
    """Class line with an item."""
    return StartingEquipmentClassLine.objects.create(
        class_entry=class_entry, item=class_item, quantity=1, is_choice=False
    )


@pytest.fixture
def bg_line(bg_entry, bg_item):
    """Background line with an item."""
    return StartingEquipmentBackgroundLine.objects.create(
        background_entry=bg_entry, item=bg_item, quantity=1, is_choice=False
    )


@pytest.fixture
def magic_entitlement(template):
    """Magic entitlement row."""
    return MagicEntitlement.objects.create(
        template=template, min_level=5, max_level=10, rarity="uncommon", count=1
    )


@pytest.mark.story("S5")
def test_class_line_form_uses_item_picker_widget(club, class_entry, class_item):
    """ClassLineForm's item field uses ItemPickerWidget."""
    form = ClassLineForm(club=club)
    assert isinstance(form.fields["item"].widget, ItemPickerWidget)
    assert form.fields["item"].widget.club == club


@pytest.mark.story("S5")
def test_background_line_form_uses_item_picker_widget(club, bg_entry, bg_item):
    """BackgroundLineForm's item field uses ItemPickerWidget."""
    form = BackgroundLineForm(club=club)
    assert isinstance(form.fields["item"].widget, ItemPickerWidget)
    assert form.fields["item"].widget.club == club


@pytest.mark.story("S5")
def test_magic_entitlement_form_no_item_picker(club, magic_entitlement):
    """MagicEntitlementForm does not use ItemPickerWidget (no item field)."""
    form = MagicEntitlementForm(club=club)
    assert "item" not in form.fields


@pytest.mark.story("S5")
def test_class_line_form_queryset_club_scoped(club, other_club, class_entry, class_item):
    """ClassLineForm's item queryset is club-scoped."""
    Item.objects.create(club=other_club, name="Foreign Item", value_cp=100)
    fresh = Item.objects.create(club=club, name="Local Item", value_cp=200)

    form = ClassLineForm(club=club)
    qs = form.fields["item"].queryset
    # The queryset includes both the existing class_item and the fresh item, ordered by name
    assert list(qs) == [fresh, class_item]


@pytest.mark.story("S5")
def test_saved_class_line_data_identical(
    club_admin_client, club, template, class_entry, class_item
):
    """POSTing to create a class line saves the same data as before."""
    url = u("class_entry_edit", club, template.pk, class_entry.pk)
    formset_prefix = "lines"

    response = club_admin_client.post(
        url,
        {
            "class_option": class_entry.class_option.pk,
            "min_level": "1",
            "max_level": "20",
            "coins_cp": "1000",
            f"{formset_prefix}-TOTAL_FORMS": "1",
            f"{formset_prefix}-INITIAL_FORMS": "0",
            f"{formset_prefix}-MIN_NUM_FORMS": "0",
            f"{formset_prefix}-MAX_NUM_FORMS": "1000",
            f"{formset_prefix}-0-item": class_item.pk,
            f"{formset_prefix}-0-quantity": "2",
            f"{formset_prefix}-0-is_choice": "False",
            f"{formset_prefix}-0-choice_group": "",
        },
    )
    assert response.status_code == 302

    line = StartingEquipmentClassLine.objects.get(class_entry=class_entry, item=class_item)
    assert line.quantity == 2
    assert line.is_choice is False
    assert line.choice_group == ""


@pytest.mark.story("S5")
def test_saved_background_line_data_identical(club_admin_client, club, template, bg_entry, bg_item):
    """POSTing to create a background line saves the same data as before."""
    url = u("background_entry_edit", club, template.pk, bg_entry.pk)
    formset_prefix = "lines"

    response = club_admin_client.post(
        url,
        {
            "background_option": bg_entry.background_option.pk,
            "coins_cp": "500",
            f"{formset_prefix}-TOTAL_FORMS": "1",
            f"{formset_prefix}-INITIAL_FORMS": "0",
            f"{formset_prefix}-MIN_NUM_FORMS": "0",
            f"{formset_prefix}-MAX_NUM_FORMS": "1000",
            f"{formset_prefix}-0-item": bg_item.pk,
            f"{formset_prefix}-0-quantity": "1",
            f"{formset_prefix}-0-is_choice": "False",
            f"{formset_prefix}-0-choice_group": "",
        },
    )
    assert response.status_code == 302

    line = StartingEquipmentBackgroundLine.objects.get(background_entry=bg_entry, item=bg_item)
    assert line.quantity == 1
    assert line.is_choice is False


@pytest.mark.story("S5")
def test_saved_magic_entitlement_data_identical(club_admin_client, club, template):
    """POSTing to create a magic entitlement saves the same data as before."""
    url = u("magic_entitlement_create", club, template.pk)

    response = club_admin_client.post(
        url,
        {
            "band": "5-10",
            "rarity": "uncommon",
            "count": "2",
        },
    )
    assert response.status_code == 302

    ent = MagicEntitlement.objects.get(
        template=template, min_level=5, max_level=10, rarity="uncommon"
    )
    assert ent.count == 2


@pytest.mark.story("S5")
def test_entry_form_page_renders_picker_widget(club_admin_client, club, template, class_entry):
    """The entry edit page renders the picker widget for class lines."""
    url = u("class_entry_edit", club, template.pk, class_entry.pk)
    response = club_admin_client.get(url)
    assert response.status_code == 200

    html = response.content.decode()
    # Widget renders search input and hidden input
    assert 'type="search"' in html
    assert 'placeholder="Search items by name, type, or trait..."' in html
    assert 'name="lines-0-item"' in html or 'name="lines-1-item"' in html
    assert 'type="hidden"' in html
    # The "Browse catalogue" button is still present
    assert "Browse catalogue" in html


@pytest.mark.story("S5")
def test_magic_entitlement_form_page_renders_band_rarity(club_admin_client, club, template):
    """The magic entitlement create page renders band and rarity fields."""
    url = u("magic_entitlement_create", club, template.pk)
    response = club_admin_client.get(url)
    assert response.status_code == 200

    html = response.content.decode()
    # No item picker, but band and rarity dropdowns
    assert "Level band" in html
    assert "2–4" in html or "2-4" in html
    assert "Common" in html
    assert "Uncommon" in html
    assert "Rare" in html
    assert "Very rare" in html
    # No "Browse catalogue" button
    assert "Browse catalogue" not in html


@pytest.mark.story("S5")
def test_entry_form_has_back_link_and_cancel_href(club_admin_client, club, template, class_entry):
    """Back link and Cancel button point to the entry list URL."""
    cases = [
        (u("class_entry_create", club, template.pk), "class_entry_list"),
        (u("class_entry_edit", club, template.pk, class_entry.pk), "class_entry_list"),
        (u("magic_entitlement_create", club, template.pk), "magic_entitlement_list"),
    ]
    for entry_url, list_name in cases:
        list_url = reverse(f"starting_equipment:{list_name}", args=[club.slug, template.pk])
        response = club_admin_client.get(entry_url)
        assert response.status_code == 200, entry_url
        html = response.content.decode()
        assert f'href="{list_url}"' in html, f"no Back link to {list_url} in {entry_url}"
        assert f'<a class="btn btn-outline-secondary" href="{list_url}">Cancel</a>' in html, (
            f"no Cancel link to {list_url} in {entry_url}"
        )


@pytest.mark.story("S5")
def test_entry_form_shows_item_value_on_each_line(
    club_admin_client, club, template, class_entry, class_line
):
    """Each class line shows the item's value."""
    url = u("class_entry_edit", club, template.pk, class_entry.pk)
    response = club_admin_client.get(url)
    html = response.content.decode()

    # The item value should be displayed (1500 cp = 15 gp)
    assert "Value:" in html
    assert "15 gp" in html


@pytest.mark.story("S5")
def test_magic_entitlement_form_no_item_value(club_admin_client, club, template, magic_entitlement):
    """The magic entitlement form does not show item value."""
    url = u("magic_entitlement_edit", club, template.pk, magic_entitlement.pk)
    response = club_admin_client.get(url)
    html = response.content.decode()

    # No item value since there's no item field
    assert "Value:" not in html


@pytest.mark.story("S5")
def test_browse_catalogue_button_still_works_in_entry_form(
    club_admin_client, club, template, class_entry
):
    """The 'Browse catalogue' button is present in entry form."""
    url = u("class_entry_edit", club, template.pk, class_entry.pk)
    response = club_admin_client.get(url)
    html = response.content.decode()

    assert "Browse catalogue" in html
    assert f"/c/{club.slug}/items/references/" in html


@pytest.mark.story("S5")
def test_browse_catalogue_button_absent_in_magic_entitlement_form(
    club_admin_client, club, template
):
    """The 'Browse catalogue' button is NOT present in magic entitlement form."""
    url = u("magic_entitlement_create", club, template.pk)
    response = club_admin_client.get(url)
    html = response.content.decode()

    assert "Browse catalogue" not in html


@pytest.mark.story("S5")
def test_widget_search_url_includes_club_slug(club, class_entry):
    """The widget's search URL includes the club slug."""
    form = ClassLineForm(club=club)
    widget = form.fields["item"].widget
    context = widget.get_context("item", None, {})
    assert f"/c/{club.slug}/items/picker/search/" in context["widget"]["search_url"]


@pytest.mark.story("S5")
def test_class_line_form_validation_unchanged(
    club_admin_client, club, template, class_entry, class_item
):
    """ClassLineForm validation works identically to before."""
    url = u("class_entry_edit", club, template.pk, class_entry.pk)
    formset_prefix = "lines"

    # Valid submission
    response = club_admin_client.post(
        url,
        {
            "class_option": class_entry.class_option.pk,
            "min_level": "1",
            "max_level": "20",
            "coins_cp": "1000",
            f"{formset_prefix}-TOTAL_FORMS": "1",
            f"{formset_prefix}-INITIAL_FORMS": "0",
            f"{formset_prefix}-MIN_NUM_FORMS": "0",
            f"{formset_prefix}-MAX_NUM_FORMS": "1000",
            f"{formset_prefix}-0-item": class_item.pk,
            f"{formset_prefix}-0-quantity": "1",
            f"{formset_prefix}-0-is_choice": "False",
            f"{formset_prefix}-0-choice_group": "",
        },
    )
    assert response.status_code == 302

    # Invalid item (non-existent PK) should fail
    response = club_admin_client.post(
        url,
        {
            "class_option": class_entry.class_option.pk,
            "min_level": "1",
            "max_level": "20",
            "coins_cp": "1000",
            f"{formset_prefix}-TOTAL_FORMS": "1",
            f"{formset_prefix}-INITIAL_FORMS": "0",
            f"{formset_prefix}-MIN_NUM_FORMS": "0",
            f"{formset_prefix}-MAX_NUM_FORMS": "1000",
            f"{formset_prefix}-0-item": "99999",
            f"{formset_prefix}-0-quantity": "1",
            f"{formset_prefix}-0-is_choice": "False",
            f"{formset_prefix}-0-choice_group": "",
        },
    )
    assert response.status_code == 200
    formset = response.context["formset"]
    assert any(f.errors for f in formset.forms)


@pytest.mark.story("S5")
def test_stacked_item_value_display(club_admin_client, club, template, class_entry):
    """Stacked items show 'N gp per unit' format."""
    stacked = Item.objects.create(
        club=club, name="Arrow", value_cp=2000, is_stacked=True, value_units=20, unit_name="arrow"
    )
    url = u("class_entry_edit", club, template.pk, class_entry.pk)

    # Create a line with the stacked item
    StartingEquipmentClassLine.objects.create(
        class_entry=class_entry, item=stacked, quantity=1, is_choice=False
    )

    response = club_admin_client.get(url)
    html = response.content.decode()

    # 2000 cp for 20 arrows = 100 cp per arrow = 1 gp per arrow
    assert "Value:" in html
    assert "1 gp per arrow" in html


@pytest.mark.story("U212")
def test_class_line_form_accepts_generated_item(club, class_entry):
    """ClassLineForm accepts a generated item pk."""
    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    form = ClassLineForm(data={"item": str(gen.pk), "quantity": "1"}, club=club)
    assert form.is_valid(), form.errors


@pytest.mark.story("U212")
def test_background_line_form_accepts_generated_item(club, bg_entry):
    """BackgroundLineForm accepts a generated item pk."""
    base = Item.objects.create(club=club, name="Holy Symbol", value_cp=500)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    form = BackgroundLineForm(data={"item": str(gen.pk), "quantity": "1"}, club=club)
    assert form.is_valid(), form.errors


@pytest.mark.story("U212")
def test_class_line_entry_page_renders_enchanted_attr(
    club_admin_client, club, template, class_entry
):
    """Class line entry page renders data-enchanted-starting='1' on the picker rows."""
    url = u("class_entry_edit", club, template.pk, class_entry.pk)
    response = club_admin_client.get(url)
    assert response.status_code == 200

    html = response.content.decode()
    assert "data-enchanted-starting" in html


@pytest.mark.story("U212")
def test_background_line_entry_page_renders_enchanted_attr(
    club_admin_client, club, template, bg_entry
):
    """Background line entry page renders data-enchanted-starting='1' on the picker rows."""
    url = u("background_entry_edit", club, template.pk, bg_entry.pk)
    response = club_admin_client.get(url)
    assert response.status_code == 200

    html = response.content.decode()
    assert "data-enchanted-starting" in html


@pytest.mark.story("U212")
def test_second_club_generated_item_refused(club, other_club, class_entry, bg_entry):
    """Another club's generated item pk is refused by class and background line forms."""
    base = Item.objects.create(club=other_club, name="Foreign Sword", value_cp=1500)
    enchantment = make_enchantment(other_club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    form = ClassLineForm(data={"item": str(gen.pk), "quantity": "1"}, club=club)
    assert not form.is_valid()

    form = BackgroundLineForm(data={"item": str(gen.pk), "quantity": "1"}, club=club)
    assert not form.is_valid()
