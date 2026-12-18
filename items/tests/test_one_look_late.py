import pytest
from django.urls import reverse

from items.forms import ItemForm

pytestmark = [pytest.mark.django_db]

HINT = (
    "Everyday goods use Trivial to Exotic. Magic items use Common to Legendary, "
    "the same scale as enchantments."
)


@pytest.mark.story("U639")
def test_item_form_pages_link_back_to_catalogue(login, club, club_admin, item):
    index = reverse("items:index", args=[club.slug])
    for name, args in [("create", [club.slug]), ("edit", [club.slug, item.pk])]:
        body = login(club_admin).get(reverse(f"items:{name}", args=args)).content.decode()
        assert body.count('class="wm-back-link') == 1
        start = body.index("Back to catalogue")
        assert f'href="{index}"' in body[body.rindex("<a", 0, start) : start]


@pytest.mark.story("U662")
def test_rarity_field_explains_both_scales(login, club, club_admin):
    assert ItemForm(club=club).fields["rarity"].help_text == HINT
    body = login(club_admin).get(reverse("items:create", args=[club.slug])).content.decode()
    assert "Everyday goods use Trivial to Exotic." in body


@pytest.mark.story("U662")
def test_locked_rarity_text_wins(club):
    form = ItemForm(club=club, locked_rarity="common")
    assert form.fields["rarity"].help_text == "Locked to the slot's rarity"
