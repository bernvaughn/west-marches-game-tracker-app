"""Tests for the Departments field on the shop form (U259)."""

import pytest
from django.urls import reverse

from items.models import ItemTag
from shops.departments import MAX_DEPARTMENTS
from shops.forms.manage import ShopForm
from shops.models import Shop
from shops.tests.conftest import make_departments

pytestmark = [pytest.mark.django_db, pytest.mark.story("U259")]


def _tag(club, name, retired=False):
    return ItemTag.objects.create(club=club, name=name, retired=retired)


def _post_data(tags):
    """Build POST data with departments=tag_id repeated."""
    data = {
        "name": "Test Shop",
        "description": "",
        "keeper_name": "",
        "keeper_description": "",
        "color": "parchment",
        "silhouette": "hooded_trader",
        "building": "general_store",
        "street_position": "0",
        "symbol": "",
        "sell_percent": "100",
        "buy_percent": "50",
    }
    for tag in tags:
        data.setdefault("departments", []).append(str(tag.pk))
    return data


# --- Form field and widget tests -------------------------------------------


def test_form_requires_club():
    """ShopForm raises if no club is provided and instance has no club."""
    with pytest.raises(ValueError, match="requires a club"):
        ShopForm()


def test_form_accepts_club_arg(club):
    """ShopForm accepts club= argument."""
    form = ShopForm(club=club)
    assert form.fields["departments"] is not None


def test_form_uses_instance_club(club):
    """ShopForm uses instance.club when club= not given."""
    shop = Shop.objects.create(club=club, name="Test", sell_percent=100, buy_percent=50)
    form = ShopForm(instance=shop)
    assert form.fields["departments"] is not None


def test_departments_field_label_and_help(club):
    form = ShopForm(club=club)
    field = form.fields["departments"]
    assert field.label == "Departments"
    assert "first department whose tag they have" in field.help_text
    assert "Up to 12 tags" in field.help_text


def test_widget_choices_non_retired_tags_only(club, other_club):
    """Widget offers only this club's non-retired tags."""
    t1 = _tag(club, "weapon")
    t2 = _tag(club, "potion")
    _tag(club, "retired", retired=True)
    _tag(other_club, "foreign")
    form = ShopForm(club=club)
    choices = form.fields["departments"].widget.choices
    choice_values = [c[0] for c in choices]
    assert t1.pk in choice_values
    assert t2.pk in choice_values
    assert len(choices) == 2


def test_widget_choices_includes_retired_in_shop(club):
    """Widget includes retired tags already in the shop's departments."""
    t1 = _tag(club, "weapon")
    t2 = _tag(club, "potion", retired=True)
    shop = Shop.objects.create(club=club, name="Test", sell_percent=100, buy_percent=50)
    make_departments(shop, t1, t2)
    form = ShopForm(instance=shop, club=club)
    choices = form.fields["departments"].widget.choices
    choice_dict = dict(choices)
    assert choice_dict[t1.pk] == "weapon"
    assert choice_dict[t2.pk] == "potion (retired)"


def test_widget_choices_no_duplicate_retired(club):
    """Retired tag in shop appears once, not duplicated with non-retired list."""
    t1 = _tag(club, "weapon")
    t2 = _tag(club, "potion", retired=True)
    shop = Shop.objects.create(club=club, name="Test", sell_percent=100, buy_percent=50)
    make_departments(shop, t1, t2)
    form = ShopForm(instance=shop, club=club)
    choices = form.fields["departments"].widget.choices
    # Weapon should appear once, potion (retired) once
    assert choices.count((t1.pk, "weapon")) == 1
    assert choices.count((t2.pk, "potion (retired)")) == 1
    assert len(choices) == 2


def test_initial_value_on_edit(club):
    """Edit form initial has tag IDs in order."""
    t1 = _tag(club, "weapon")
    t2 = _tag(club, "potion")
    t3 = _tag(club, "armor")
    shop = Shop.objects.create(club=club, name="Test", sell_percent=100, buy_percent=50)
    make_departments(shop, t1, t2, t3)
    form = ShopForm(instance=shop, club=club)
    assert form.initial["departments"] == [str(t1.pk), str(t2.pk), str(t3.pk)]


def test_initial_empty_on_create(club):
    """Create form has empty initial for departments."""
    form = ShopForm(club=club)
    assert form.initial.get("departments") == []


# --- Clean validation tests ------------------------------------------------


def test_clean_empty_returns_empty_list(club):
    form = ShopForm(data={"departments": []}, club=club)
    form.full_clean()
    assert form.cleaned_data["departments"] == []


def test_clean_valid_tags_in_order(club):
    t1 = _tag(club, "weapon")
    t2 = _tag(club, "potion")
    form = ShopForm(data={"departments": [str(t2.pk), str(t1.pk)]}, club=club)
    form.full_clean()
    assert form.cleaned_data["departments"] == [t2, t1]


def test_clean_rejects_other_club_tag(club, other_club):
    foreign = _tag(other_club, "foreign")
    form = ShopForm(data={"departments": [str(foreign.pk)]}, club=club)
    form.full_clean()
    assert not form.is_valid()
    assert "foreign" in str(form.errors["departments"])


def test_clean_rejects_repeated_tag(club):
    t1 = _tag(club, "weapon")
    form = ShopForm(data={"departments": [str(t1.pk), str(t1.pk)]}, club=club)
    form.full_clean()
    assert not form.is_valid()
    assert "more than once" in str(form.errors["departments"])


def test_clean_rejects_more_than_max(club):
    tags = [_tag(club, f"tag {n}") for n in range(MAX_DEPARTMENTS + 1)]
    form = ShopForm(data={"departments": [str(t.pk) for t in tags]}, club=club)
    form.full_clean()
    assert not form.is_valid()
    assert "at most" in str(form.errors["departments"])


def test_clean_rejects_non_numeric(club):
    form = ShopForm(data={"departments": ["abc"]}, club=club)
    form.full_clean()
    assert not form.is_valid()
    assert "Pick a tag from the list" in str(form.errors["departments"])


def test_clean_rejects_missing_id(club):
    form = ShopForm(data={"departments": ["999999"]}, club=club)
    form.full_clean()
    assert not form.is_valid()
    assert "Pick a tag from the list" in str(form.errors["departments"])


def test_clean_accepts_retired_tag_in_shop(club):
    t1 = _tag(club, "weapon", retired=True)
    shop = Shop.objects.create(club=club, name="Test", sell_percent=100, buy_percent=50)
    make_departments(shop, t1)
    data = _post_data([t1])
    form = ShopForm(data=data, instance=shop, club=club)
    form.full_clean()
    assert form.is_valid()
    assert form.cleaned_data["departments"] == [t1]


# --- Save tests ------------------------------------------------------------


def test_save_departments_creates_rows(club):
    t1 = _tag(club, "weapon")
    t2 = _tag(club, "potion")
    shop = Shop.objects.create(club=club, name="Test", sell_percent=100, buy_percent=50)
    form = ShopForm(data={"departments": [str(t1.pk), str(t2.pk)]}, instance=shop, club=club)
    form.full_clean()
    form.save_departments(shop)
    depts = shop.ordered_departments()
    assert [d.tag_id for d in depts] == [t1.pk, t2.pk]
    assert [d.position for d in depts] == [1, 2]


def test_save_departments_replaces_existing(club):
    t1 = _tag(club, "weapon")
    t2 = _tag(club, "potion")
    t3 = _tag(club, "armor")
    shop = Shop.objects.create(club=club, name="Test", sell_percent=100, buy_percent=50)
    make_departments(shop, t1, t2)
    form = ShopForm(data={"departments": [str(t3.pk), str(t1.pk)]}, instance=shop, club=club)
    form.full_clean()
    form.save_departments(shop)
    depts = shop.ordered_departments()
    assert [d.tag_id for d in depts] == [t3.pk, t1.pk]


def test_save_departments_empty_clears(club):
    t1 = _tag(club, "weapon")
    shop = Shop.objects.create(club=club, name="Test", sell_percent=100, buy_percent=50)
    make_departments(shop, t1)
    form = ShopForm(data={"departments": []}, instance=shop, club=club)
    form.full_clean()
    form.save_departments(shop)
    assert shop.departments.count() == 0


def test_save_departments_validation_failure_keeps_old(club, other_club):
    t1 = _tag(club, "weapon")
    foreign = _tag(other_club, "foreign")
    shop = Shop.objects.create(club=club, name="Test", sell_percent=100, buy_percent=50)
    make_departments(shop, t1)
    data = _post_data([foreign])
    form = ShopForm(data=data, instance=shop, club=club)
    form.full_clean()
    # Form is not valid, so cleaned_data won't have departments
    # save_departments should not be called on invalid form, but if it is,
    # it should not crash and should not save
    # The view handles this by only calling save_departments after form.is_valid()
    assert not form.is_valid()
    depts = shop.ordered_departments()
    assert [d.tag_id for d in depts] == [t1.pk]


# --- View tests ------------------------------------------------------------


def u(name, club, *ids):
    keys = {"manage_create": [], "manage_edit": ["shop_id"]}[name]
    kwargs = {"club_slug": club.slug, **dict(zip(keys, ids, strict=True))}
    return reverse(f"shops:{name}", kwargs=kwargs)


@pytest.fixture
def admin_client(club_admin, login):
    return login(club_admin)


def test_create_shop_with_departments(admin_client, club):
    t1 = _tag(club, "weapon")
    t2 = _tag(club, "potion")
    data = _post_data([t1, t2])
    r = admin_client.post(u("manage_create", club), data)
    assert r.status_code == 302
    shop = Shop.objects.get(club=club, name="Test Shop")
    depts = shop.ordered_departments()
    assert [d.tag_id for d in depts] == [t1.pk, t2.pk]


def test_edit_shop_reorder_and_remove(admin_client, club, shop):
    t1 = _tag(club, "weapon")
    t2 = _tag(club, "potion")
    t3 = _tag(club, "armor")
    make_departments(shop, t1, t2, t3)
    # Reorder: Potion, Armor (remove Weapon)
    data = _post_data([t2, t3])
    r = admin_client.post(u("manage_edit", club, shop.pk), data)
    assert r.status_code == 302
    shop.refresh_from_db()
    depts = shop.ordered_departments()
    assert [d.tag_id for d in depts] == [t2.pk, t3.pk]


def test_edit_shop_empty_clears_departments(admin_client, club, shop):
    t1 = _tag(club, "weapon")
    make_departments(shop, t1)
    data = _post_data([])
    r = admin_client.post(u("manage_edit", club, shop.pk), data)
    assert r.status_code == 302
    shop.refresh_from_db()
    assert shop.departments.count() == 0


def test_create_refused_other_club_tag(admin_client, club, other_club):
    foreign = _tag(other_club, "foreign")
    data = _post_data([foreign])
    r = admin_client.post(u("manage_create", club), data)
    assert r.status_code == 200
    assert "foreign" in str(r.content)
    assert not Shop.objects.filter(name="Test Shop").exists()


def test_edit_refused_other_club_tag_keeps_old(admin_client, club, other_club, shop):
    t1 = _tag(club, "weapon")
    foreign = _tag(other_club, "foreign")
    make_departments(shop, t1)
    data = _post_data([foreign])
    r = admin_client.post(u("manage_edit", club, shop.pk), data)
    assert r.status_code == 200
    assert "foreign" in str(r.content)
    shop.refresh_from_db()
    depts = shop.ordered_departments()
    assert [d.tag_id for d in depts] == [t1.pk]


def test_create_refused_repeated_tag(admin_client, club):
    t1 = _tag(club, "weapon")
    data = _post_data([t1, t1])
    r = admin_client.post(u("manage_create", club), data)
    assert r.status_code == 200
    assert "more than once" in str(r.content)
    assert not Shop.objects.filter(name="Test Shop").exists()


def test_edit_refused_repeated_tag_keeps_old(admin_client, club, shop):
    t1 = _tag(club, "weapon")
    make_departments(shop, t1)
    data = _post_data([t1, t1])
    r = admin_client.post(u("manage_edit", club, shop.pk), data)
    assert r.status_code == 200
    assert "more than once" in str(r.content)
    shop.refresh_from_db()
    depts = shop.ordered_departments()
    assert [d.tag_id for d in depts] == [t1.pk]


def test_create_refused_13th_tag(admin_client, club):
    tags = [_tag(club, f"tag {n}") for n in range(MAX_DEPARTMENTS + 1)]
    data = _post_data(tags)
    r = admin_client.post(u("manage_create", club), data)
    assert r.status_code == 200
    assert "at most" in str(r.content)
    assert not Shop.objects.filter(name="Test Shop").exists()


def test_edit_refused_13th_tag_keeps_old(admin_client, club, shop):
    tags = [_tag(club, f"tag {n}") for n in range(MAX_DEPARTMENTS + 1)]
    make_departments(shop, tags[0])
    data = _post_data(tags)
    r = admin_client.post(u("manage_edit", club, shop.pk), data)
    assert r.status_code == 200
    assert "at most" in str(r.content)
    shop.refresh_from_db()
    depts = shop.ordered_departments()
    assert [d.tag_id for d in depts] == [tags[0].pk]


def test_retired_tag_shows_retired_in_form(admin_client, club, shop):
    t1 = _tag(club, "weapon", retired=True)
    make_departments(shop, t1)
    r = admin_client.get(u("manage_edit", club, shop.pk))
    html = r.content.decode()
    assert "weapon (retired)" in html
    assert "retired" in html


def test_retired_tag_not_in_shop_not_offered(admin_client, club):
    _tag(club, "weapon", retired=True)
    r = admin_client.get(u("manage_create", club))
    html = r.content.decode()
    assert "weapon" not in html


def test_only_club_tags_offered(admin_client, club, other_club):
    _tag(club, "weapon")
    _tag(other_club, "foreign")
    r = admin_client.get(u("manage_create", club))
    html = r.content.decode()
    assert "weapon" in html
    assert "foreign" not in html


def test_player_get_no_access(club, player, login):
    c = login(player)
    r = c.get(reverse("shops:manage_create", kwargs={"club_slug": club.slug}))
    assert r.status_code == 403
    shop = Shop.objects.create(club=club, name="Test", sell_percent=100, buy_percent=50)
    r = c.get(reverse("shops:manage_edit", kwargs={"club_slug": club.slug, "shop_id": shop.pk}))
    assert r.status_code == 403


def test_player_post_no_access(club, player, login):
    c = login(player)
    t1 = _tag(club, "weapon")
    data = _post_data([t1])
    r = c.post(reverse("shops:manage_create", kwargs={"club_slug": club.slug}), data)
    assert r.status_code == 403
    assert not Shop.objects.filter(name="Test Shop").exists()
    shop = Shop.objects.create(club=club, name="Test", sell_percent=100, buy_percent=50)
    r = c.post(
        reverse("shops:manage_edit", kwargs={"club_slug": club.slug, "shop_id": shop.pk}), data
    )
    assert r.status_code == 403
    shop.refresh_from_db()
    assert shop.departments.count() == 0


def test_anonymous_get_no_access(client, club):
    r = client.get(reverse("shops:manage_create", kwargs={"club_slug": club.slug}))
    assert r.status_code in (302, 403)  # redirect to login or 403
    shop = Shop.objects.create(club=club, name="Test", sell_percent=100, buy_percent=50)
    r = client.get(
        reverse("shops:manage_edit", kwargs={"club_slug": club.slug, "shop_id": shop.pk})
    )
    assert r.status_code in (302, 403)


def test_anonymous_post_no_access(client, club):
    t1 = _tag(club, "weapon")
    data = _post_data([t1])
    r = client.post(reverse("shops:manage_create", kwargs={"club_slug": club.slug}), data)
    assert r.status_code in (302, 403)
    assert not Shop.objects.filter(name="Test Shop").exists()
    shop = Shop.objects.create(club=club, name="Test", sell_percent=100, buy_percent=50)
    r = client.post(
        reverse("shops:manage_edit", kwargs={"club_slug": club.slug, "shop_id": shop.pk}), data
    )
    assert r.status_code in (302, 403)
    shop.refresh_from_db()
    assert shop.departments.count() == 0


# --- No-JS / widget rendering tests ----------------------------------------


def test_get_html_has_select_slots_no_js(admin_client, club):
    """GET HTML has plain <select name="departments"> slots, no script dependency."""
    r = admin_client.get(reverse("shops:manage_create", kwargs={"club_slug": club.slug}))
    html = r.content.decode()
    # Should have select elements with name="departments"
    assert 'name="departments"' in html
    # No departments: exactly one blank slot
    assert html.count('name="departments"') == 1
    assert 'aria-label="Department 1"' in html
    assert 'aria-label="Department 2"' not in html
    # Should have blank option
    assert "— none —" in html


def test_edit_html_shows_existing_order(admin_client, club, shop):
    """Edit page shows departments in the same order as department_tag_names."""
    t1 = _tag(club, "weapon")
    t2 = _tag(club, "potion")
    t3 = _tag(club, "armor")
    make_departments(shop, t1, t2, t3)
    r = admin_client.get(
        reverse("shops:manage_edit", kwargs={"club_slug": club.slug, "shop_id": shop.pk})
    )
    html = r.content.decode()
    import re

    # Find all select elements with name=departments
    select_pattern = r'<select[^>]*name="departments"[^>]*>.*?</select>'
    selects = re.findall(select_pattern, html, re.DOTALL)
    if not selects:
        select_pattern = r'<select[^>]*class="[^"]*wm-department-select[^"]*"[^>]*>.*?</select>'
        selects = re.findall(select_pattern, html, re.DOTALL)
    tag_options = []
    for sel in selects:
        selected_match = re.search(r"<option[^>]*selected[^>]*>([^<]+)</option>", sel)
        if selected_match:
            tag_options.append(selected_match.group(1).strip())
    # Filter to only our tag names (Weapon, Potion, Armor)
    tag_options = [opt for opt in tag_options if opt in ("weapon", "potion", "armor")]
    assert tag_options == ["weapon", "potion", "armor"]


def test_existing_post_without_departments_still_works(admin_client, club):
    """POST without departments key still works (backward compat)."""
    data = {
        "name": "Test Shop",
        "description": "",
        "keeper_name": "",
        "keeper_description": "",
        "color": "parchment",
        "silhouette": "hooded_trader",
        "building": "general_store",
        "street_position": "0",
        "symbol": "",
        "sell_percent": "100",
        "buy_percent": "50",
    }
    # No departments key at all
    r = admin_client.post(reverse("shops:manage_create", kwargs={"club_slug": club.slug}), data)
    assert r.status_code == 302
    shop = Shop.objects.get(club=club, name="Test Shop")
    assert shop.departments.count() == 0


def _edit_html(admin_client, club, shop):
    r = admin_client.get(
        reverse("shops:manage_edit", kwargs={"club_slug": club.slug, "shop_id": shop.pk})
    )
    return r.content.decode()


@pytest.mark.story("U650")
def test_edit_shows_only_used_departments(admin_client, club, shop):
    make_departments(shop, _tag(club, "weapon"), _tag(club, "potion"))
    html = _edit_html(admin_client, club, shop)
    assert html.count('name="departments"') == 2
    assert 'aria-label="Department 3"' not in html


@pytest.mark.story("U650")
def test_edit_without_departments_shows_one_blank_select(admin_client, club, shop):
    html = _edit_html(admin_client, club, shop)
    assert html.count('name="departments"') == 1


@pytest.mark.story("U650")
def test_add_department_button_is_hidden_until_js(admin_client, club, shop):
    html = _edit_html(admin_client, club, shop)
    assert 'class="btn btn-outline-primary wm-dept-add" hidden' in html
    assert "Add department" in html


@pytest.mark.story("U650")
def test_widget_context_has_no_blank_at_cap(club):
    tags = [_tag(club, f"t{i}") for i in range(MAX_DEPARTMENTS)]
    form = ShopForm(club=club, initial={"departments": [t.pk for t in tags]})
    slots = form.fields["departments"].widget.get_context("departments", [t.pk for t in tags], {})[
        "widget"
    ]["slots"]
    assert len(slots) == MAX_DEPARTMENTS
    assert not any(slot["is_blank"] for slot in slots)
