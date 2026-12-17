# Extra rows added to the fresh demo database: 5 Explorer's Packs for Aria and Flow 5 Weapon Cache.
SEED_EXTRAS = """
from accounts.models import Club, User
from items.models import Item, Container, ContainerSlot, ContainerSlotOption
from ledger.services import Line, record
from player_characters.models import Character

club = Club.objects.get(slug="demo")
aria = Character.objects.get(club=club, name="Aria Windrunner")
gm = User.objects.get(email="gm@example.com")
pack = Item.objects.get(club=club, name="Explorer's Pack")
lines = [Line(pack, 5)]
record(aria, "award", lines, note="Flow 5 seed: award Explorer's Packs", actor=gm)
print("Awarded 5 Explorer's Packs to Aria")

# Flow 5 Weapon Cache container
cache_container = Container.objects.create(club=club, name="Flow 5 Weapon Cache", is_container=True)
slot = ContainerSlot.objects.create(container=cache_container, name="Weapon", chance=100)
option = ContainerSlotOption.objects.create(container=cache_container, name="Longsword +1", qty=1)
lines = [Line(cache_container, 1)]
record(aria, "award", lines, note="Flow 5 seed: award Flow 5 Weapon Cache", actor=gm)
print("Awarded 1 Flow 5 Weapon Cache to Aria")
""", "old_text_includes_newline": true, "new_text_includes_newline": true