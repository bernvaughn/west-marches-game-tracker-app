"""Club admins edit armor data in the item form and see it on the item page."""

import pytest
from django.urls import reverse

from items.models import Item

pytestmark = pytest.mark.django_db


def form_data(**kw):
    data = {"name": "Chain shirt", "value": "50", "weight_units": "1", "value_units": "1"}
    data.update(kw)
    return data


@pytest.mark.story("U731")
def test_create_with_armor_shows_ac_on_the_page(club, club_admin_client):
    r = club_admin_client.post(
        reverse("items:create", args=[club.slug]),
        form_data(armor_base_ac="14", armor_dex="max2"),
    )
    assert r.status_code == 302, r.context["form"].errors if r.context else r
    item = Item.objects.get(club=club, name="Chain shirt")
    assert (item.armor_base_ac, item.armor_dex, item.ac_bonus) == (14, "max2", None)
    page = club_admin_client.get(reverse("items:detail", args=[club.slug, item.pk]))
    assert "AC 14 + Dex (max 2)" in page.content.decode()


@pytest.mark.story("U731")
def test_invalid_armor_shows_one_error_on_its_field(club, club_admin_client):
    r = club_admin_client.post(
        reverse("items:create", args=[club.slug]), form_data(armor_dex="full")
    )
    assert r.status_code == 200
    form = r.context["form"]
    assert form.errors["armor_dex"] == ["A Dexterity rule needs a base AC."]
    assert r.content.decode().count("A Dexterity rule needs a base AC.") == 1
    assert not Item.objects.filter(club=club, name="Chain shirt").exists()
