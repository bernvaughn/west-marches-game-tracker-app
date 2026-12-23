"""Helper that checks one admin is scoped by club (not collected by pytest)."""

from django.contrib import admin
from django.urls import reverse


def _filter_names(model_admin, request=None):
    return [entry if isinstance(entry, str) else entry[0] for entry in model_admin.list_filter]


def assert_club_scoped(client, obj, club, other_obj):
    """The club filter keeps ``obj`` and drops ``other_obj``; the form shows the club."""
    from core.tests.test_admin_club_scope import club_path_for

    model = type(obj)
    model_admin = admin.site._registry[model]
    path = club_path_for(model, model_admin)
    assert path, f"{model.__name__} has no club path"
    assert path in _filter_names(model_admin), f"{path} is not in list_filter"
    opts = model._meta
    changelist = reverse(f"admin:{opts.app_label}_{opts.model_name}_changelist")
    response = client.get(changelist, {f"{path}__id__exact": club.pk})
    assert response.status_code == 200
    content = response.content.decode()
    change_url = reverse(f"admin:{opts.app_label}_{opts.model_name}_change", args=[obj.pk])
    other_url = reverse(f"admin:{opts.app_label}_{opts.model_name}_change", args=[other_obj.pk])
    assert change_url in content
    assert other_url not in content
    assert club.name in content
    response = client.get(change_url)
    assert response.status_code == 200
    assert club.name in response.content.decode()
