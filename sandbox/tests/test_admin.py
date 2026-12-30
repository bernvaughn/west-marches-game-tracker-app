"""Admin FK widgets for DemoSandbox."""

import re

import pytest
from django.urls import reverse

from sandbox.models import DemoSandbox

pytestmark = pytest.mark.story("U__PR__")


@pytest.mark.django_db
def test_demo_sandbox_uses_autocomplete(site_admin, login, club):
    sandbox = DemoSandbox.objects.create(slot=1, club=club, visitor=site_admin)
    client = login(site_admin)
    assert client.get(reverse("admin:sandbox_demosandbox_changelist")).status_code == 200
    response = client.get(reverse("admin:sandbox_demosandbox_change", args=[sandbox.pk]))
    assert response.status_code == 200
    ids = {
        m
        for tag in re.findall(r"<select[^>]*>", response.content.decode())
        if "admin-autocomplete" in tag
        for m in re.findall(r'id="(id_[a-z_]+)"', tag)
    }
    assert {"id_club", "id_visitor"} <= ids
