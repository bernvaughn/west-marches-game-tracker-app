import pytest

from items import demo
from items.models import Item

pytestmark = [pytest.mark.story("U90"), pytest.mark.django_db]


def test_demo_items_get_descriptions(club):
    demo.seed(club)
    for name in ("Hempen cord", "Parchment", "Rope"):
        assert Item.objects.get(club=club, name=name).description


def test_edited_description_survives_rerun(club):
    demo.seed(club)
    Item.objects.filter(club=club, name="Rope").update(description="Mine.")
    demo.seed(club)
    assert Item.objects.get(club=club, name="Rope").description == "Mine."
