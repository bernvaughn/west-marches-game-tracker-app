"""Guard: no editable first-party admin renders a plain foreign key select."""

import pytest
from django import forms
from django.apps import apps
from django.contrib import admin
from django.contrib.admin.widgets import (
    AutocompleteSelect,
    ForeignKeyRawIdWidget,
    RelatedFieldWidgetWrapper,
)
from django.contrib.auth import get_user_model
from django.test import RequestFactory

from core.tests.test_admin_coverage import first_party_app_configs, is_test_only_model

ALLOWED_WIDGETS = (AutocompleteSelect, ForeignKeyRawIdWidget, forms.HiddenInput)

# Keyed "app_label.Model.field". Each entry needs a reason.
ALLOWLIST = {
    # ItemAdminForm limits the choices to the item's club.
    "items.Item.leaves_behind",
    # ContentType has no admin and few rows.
    "shops.FavoriteShop.content_type",
}


def plain_fk_fields(form_class, skip=None):
    """Return names of single-choice model fields with a plain widget."""
    names = []
    for name, field in form_class.base_fields.items():
        if name == skip:
            continue
        if isinstance(field, forms.ModelMultipleChoiceField):
            continue
        if not isinstance(field, forms.ModelChoiceField):
            continue
        widget = field.widget
        while isinstance(widget, RelatedFieldWidgetWrapper):
            widget = widget.widget
        if not isinstance(widget, ALLOWED_WIDGETS):
            names.append(name)
    return names


def find_plain_fk_selects(request):
    """Return a sorted list of (admin label, "app.Model.field") gaps."""
    labels = {config.label for config in first_party_app_configs()}
    found = set()
    for model, model_admin in admin.site._registry.items():
        if model._meta.app_label not in labels or is_test_only_model(model):
            continue
        label = type(model_admin).__name__
        if model_admin.has_add_permission(request) or model_admin.has_change_permission(request):
            for field in plain_fk_fields(model_admin.get_form(request)):
                found.add((label, f"{model._meta.label}.{field}"))
        for inline in model_admin.get_inline_instances(request):
            if not (
                inline.has_add_permission(request, None) or inline.has_change_permission(request)
            ):
                continue
            formset = inline.get_formset(request)
            skip = getattr(getattr(formset, "fk", None), "name", None)
            inline_model = inline.model
            for field in plain_fk_fields(formset.form, skip=skip):
                found.add(
                    (f"{label}.{type(inline).__name__}", f"{inline_model._meta.label}.{field}")
                )
    return sorted(found)


@pytest.fixture
def superuser_request(db):
    user = get_user_model().objects.create_superuser(
        email="fk-guard@example.com", password="x-guard-pass"
    )
    request = RequestFactory().get("/admin/")
    request.user = user
    return request


@pytest.mark.django_db
@pytest.mark.story("U2402")
def test_no_plain_fk_select_in_editable_admins(superuser_request):
    gaps = [
        (admin_label, key)
        for admin_label, key in find_plain_fk_selects(superuser_request)
        if key not in ALLOWLIST
    ]
    lines = "\n".join(f"  {admin_label}: {key}" for admin_label, key in gaps)
    assert not gaps, (
        "These admin fields render a plain foreign key select. Add each one to "
        f"autocomplete_fields or raw_id_fields:\n{lines}"
    )


@pytest.mark.story("U2402")
def test_allowlist_entries_name_real_fields():
    for key in ALLOWLIST:
        app_label, model_name, field = key.split(".")
        model = apps.get_model(app_label, model_name)
        assert model._meta.get_field(field).is_relation, key


@pytest.mark.django_db
@pytest.mark.story("U2402")
def test_allowlist_has_no_stale_entries(superuser_request):
    found = {key for _, key in find_plain_fk_selects(superuser_request)}
    stale = sorted(ALLOWLIST - found)
    assert not stale, f"Remove these fixed fields from ALLOWLIST: {stale}"


@pytest.mark.story("U2402")
def test_guard_detects_plain_select():
    from goals.models import ClubGoal

    class PlainForm(forms.ModelForm):
        class Meta:
            model = ClubGoal
            fields = ["club"]

    class HiddenForm(forms.ModelForm):
        class Meta:
            model = ClubGoal
            fields = ["club"]
            widgets = {"club": forms.HiddenInput}

    assert plain_fk_fields(PlainForm) == ["club"]
    assert plain_fk_fields(HiddenForm) == []
