"""Admin FK widgets for Club, Membership and SiteFeedback."""

import re

import pytest
from django.core.checks import run_checks
from django.urls import reverse

from accounts.models import Membership, SiteFeedback

pytestmark = pytest.mark.story("U__PR__")


def autocomplete_ids(html):
    """Return the ids of the inputs rendered as admin autocomplete widgets."""
    return {
        m
        for tag in re.findall(r"<select[^>]*>", html)
        if "admin-autocomplete" in tag
        for m in re.findall(r'id="(id_[a-z_]+)"', tag)
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    "model,fields",
    [
        ("club", {"id_owner"}),
        ("membership", {"id_deactivated_by"}),
        (
            "sitefeedback",
            {"id_status_changed_by", "id_status_changed_by_token", "id_previous_report"},
        ),
    ],
)
def test_change_form_uses_autocomplete(site_admin, login, club, model, fields):
    objs = {
        "club": club,
        "membership": Membership.objects.create(user=site_admin, club=club),
        "sitefeedback": SiteFeedback.objects.create(body="Broken", user=site_admin, club=club),
    }
    client = login(site_admin)
    changelist = client.get(reverse(f"admin:accounts_{model}_changelist"))
    assert changelist.status_code == 200
    response = client.get(reverse(f"admin:accounts_{model}_change", args=[objs[model].pk]))
    assert response.status_code == 200
    assert fields <= autocomplete_ids(response.content.decode())


@pytest.mark.django_db
def test_no_admin_check_errors():
    assert [e for e in run_checks() if e.id.startswith("admin.")] == []
