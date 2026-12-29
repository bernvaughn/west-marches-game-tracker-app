import pytest
from django.core.management import call_command

from accounts.models import Club
from ledger import demo
from ledger.models import LootParcel, LootParcelLine

pytestmark = [pytest.mark.story("U708"), pytest.mark.django_db]


def test_parcels_are_seeded_once():
    call_command("seed_demo")
    assert LootParcel.objects.count() == 3
    assert LootParcel.objects.get(kind="shared").one_time
    assert all(p.coins and p.lines.exists() for p in LootParcel.objects.all())
    lines = LootParcelLine.objects.count()
    demo.seed_parcels(Club.objects.get(slug="demo"))
    assert LootParcel.objects.count() == 3
    assert LootParcelLine.objects.count() == lines
