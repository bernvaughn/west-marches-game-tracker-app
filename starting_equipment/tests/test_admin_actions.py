"""Admin actions and save rules for starting equipment templates (U108)."""

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from starting_equipment.models import StartingEquipmentTemplate

pytestmark = pytest.mark.django_db


@pytest.fixture
def other_template(other_club):
    return StartingEquipmentTemplate.objects.create(club=other_club, name="Other", is_active=True)


def _post_action(client, pks):
    return client.post(
        reverse("admin:starting_equipment_startingequipmenttemplate_changelist"),
        {"action": "make_active_template", "_selected_action": pks},
        follow=True,
    )


def _active(obj):
    obj.refresh_from_db()
    return obj.is_active


def _messages(response):
    return [str(m) for m in get_messages(response.wsgi_request)]


@pytest.mark.story("U108")
def test_changelist_and_change_form_load(login, site_admin, template):
    client = login(site_admin)
    url = reverse("admin:starting_equipment_startingequipmenttemplate_changelist")
    response = client.get(url)
    assert response.status_code == 200
    assert "make_active_template" in response.content.decode()
    change = reverse(
        "admin:starting_equipment_startingequipmenttemplate_change", args=[template.pk]
    )
    assert client.get(change).status_code == 200


@pytest.mark.story("U108")
def test_action_one_row_switches_active(
    login, site_admin, template, inactive_template, other_template
):
    response = _post_action(login(site_admin), [inactive_template.pk])
    assert response.status_code == 200
    assert _active(inactive_template)
    assert not _active(template)
    assert _active(other_template)


@pytest.mark.story("U108")
def test_action_two_rows_refused(login, site_admin, template, inactive_template, other_template):
    response = _post_action(login(site_admin), [template.pk, inactive_template.pk])
    assert any("exactly one" in m for m in _messages(response))
    assert _active(template)
    assert not _active(inactive_template)
    assert _active(other_template)


@pytest.mark.story("U108")
def test_action_already_active_changes_nothing(
    login, site_admin, template, inactive_template, other_template
):
    response = _post_action(login(site_admin), [template.pk])
    assert any("already active" in m for m in _messages(response))
    assert _active(template)
    assert not _active(inactive_template)
    assert _active(other_template)


@pytest.mark.story("U108")
def test_change_form_save_active_turns_off_others(
    login, site_admin, club, template, inactive_template, other_template
):
    data = {
        "name": inactive_template.name,
        "club": club.pk,
        "description": "",
        "is_active": "on",
    }
    for prefix in ("class_entries", "background_entries", "level_coins"):
        data[f"{prefix}-TOTAL_FORMS"] = "0"
        data[f"{prefix}-INITIAL_FORMS"] = "0"
        data[f"{prefix}-MIN_NUM_FORMS"] = "0"
        data[f"{prefix}-MAX_NUM_FORMS"] = "1000"
    url = reverse(
        "admin:starting_equipment_startingequipmenttemplate_change", args=[inactive_template.pk]
    )
    response = login(site_admin).post(url, data)
    assert response.status_code == 302
    assert _active(inactive_template)
    assert not _active(template)
    assert _active(other_template)
