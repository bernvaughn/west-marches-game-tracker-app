"""Demo pets for seed_demo command.

Each pet has a name, kind, symbol, description, boon, and value.
The demo pets are idempotent and can be run multiple times without creating duplicates.
"""

from django.contrib.auth import get_user_model

from pets.history import record_history
from pets.models import Pet
from player_characters.models import Character

User = get_user_model()


def seed(club):
    """Seed demo pets for the given club."""
    # Look up characters by name (created in player_characters demo)
    aria = Character.objects.get(club=club, name="Aria Windrunner")
    borin = Character.objects.get(club=club, name="Borin Stonefist")
    wren = Character.objects.get(club=club, name="Wren Thistledown")
    gm = User.objects.get(email="gm@example.com")
    
    # Aria Windrunner's pet - active, shown
    pet, created = Pet.objects.get_or_create(
        character=aria,
        name="Aria Windrunner",
        kind="squirrel",
        symbol="🐿️",
        description="A friendly squirrel that loves to explore.",
        boon="Always finds hidden treasures.",
        value_cp=150,
        is_active=True,
        shown_to_others=True,
        status="owned",
    )
    if created:
        record_history(pet, "awarded", gm)
    
    # Borin Stonefist's pet - active, shown
    pet, created = Pet.objects.get_or_create(
        character=borin,
        name="Borin Stonefist",
        kind="tiger",
        symbol="🐯",
        description="A fierce tiger that guards the camp.",
        boon="Gains +10% combat effectiveness.",
        value_cp=200,
        is_active=True,
        shown_to_others=True,
        status="owned",
    )
    if created:
        record_history(pet, "awarded", gm)
    
    # Wren Thistledown's pet - hidden, not active
    pet, created = Pet.objects.get_or_create(
        character=wren,
        name="Wren Thistledown",
        kind="owl",
        symbol="🦉",
        description="A wise owl that watches from above.",
        boon="Grants +5% perception.",
        value_cp=100,
        is_active=False,
        shown_to_others=False,
        status="owned",
    )
    if created:
        record_history(pet, "awarded", gm)


if __name__ == "__main__":
    # This allows running the file directly for testing
    from accounts.models import Club
    
    club = Club.objects.get(slug="demo")
    seed(club)
    print("Demo pets seeded successfully.")