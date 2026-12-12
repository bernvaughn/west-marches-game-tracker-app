import pytest
from items.models import Item
from items.enchanting import get_or_create_generated_item
from items.tests.factories import make_enchantment
from ledger.services import Line, record

@pytest.mark.django_db
def test_debug_holds(club, player, character):
    base = Item.objects.create(club=club, name="Old Sword", value_cp=100)
    enchantment = make_enchantment(club)
    gen = get_or_create_generated_item(base, enchantment)
    base.retired = True
    base.save()
    
    from ledger.services import Line, record
    record(character, "award", [Line(item=gen, quantity=1)])
    
    from accounts.models import Membership
    membership = Membership.objects.get(user=player, club=club)
    
    from ledger.models import LedgerLine
    from django.db import models
    
    # Test the aggregate directly
    qs = LedgerLine.objects.filter(entry__character__owner=membership, item=gen)
    print("Query:", qs.query, flush=True)
    agg = qs.aggregate(total=models.Sum("quantity"))
    print("Aggregate result:", agg, flush=True)
    total = agg.get("total__sum", 0)
    print("Total:", total, flush=True)
    print("Total > 0:", total > 0, flush=True)
    
    # Test the function
    from items.views.views import _membership_holds_item
    holds = _membership_holds_item(membership, Item.objects.get(pk=2))
    print("Function result:", holds, flush=True)
