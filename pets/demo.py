"""Demo pets for seed_demo command.

Each pet has a name, kind, symbol, description, boon, and value.
The demo pets are idempotent and can be run multiple times without creating duplicates.
"""

from django.core.exceptions import ValidationError
from pets.models import Pet


def seed(club):
    """Seed demo pets for the given club."""
    # Aria Windrunner - active, shown
    Pet.objects.get_or_create(
        character__club=club,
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
    
    # Borin Stonefist - active, shown
    Pet.objects.get_or_create(
        character__club=club,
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
    
    # Wren Thistledown - hidden, not active
    Pet.objects.get_or_create(
        character__club=club,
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


if __name__ == "__main__":
    # This allows running the file directly for testing
    from accounts.models import Club
    
    club = Club.objects.get(slug="demo")
    seed(club)
    print("Demo pets seeded successfully.")