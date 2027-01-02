"""Demo pets for seed_demo command.

Each pet has a name, kind, symbol, description, boon, and value.
The demo pets are idempotent and can be run multiple times without creating duplicates.
"""

from django.contrib.auth import get_user_model

from pets.history import record_history
from pets.models import Pet
from player_characters.models import Character

User = get_user_model()


def _seed_pet(gm, *, character, name, **attributes):
    # Earlier demo seeds gave each pet its character's name. Reuse those rows and their history.
    pet, created = Pet.objects.get_or_create(
        character=character,
        name__in=[name, character.name],
        defaults={"name": name},
        **attributes,
    )
    if created:
        record_history(pet, "awarded", gm)
    elif pet.name != name:
        pet.name = name
        pet.save(update_fields=["name"])


def seed(club):
    """Seed demo pets for the given club."""
    # Look up characters by name (created in player_characters demo)
    aria = Character.objects.get(club=club, name="Aria Windrunner")
    borin = Character.objects.get(club=club, name="Borin Stonefist")
    wren = Character.objects.get(club=club, name="Wren Thistledown")
    gm = User.objects.get(email="gm@example.com")

    # Nutkin - active, shown
    _seed_pet(
        gm,
        character=aria,
        name="Nutkin",
        kind="squirrel",
        symbol="🐿️",
        description="A friendly squirrel that loves to explore.",
        boon="Always finds hidden treasures.",
        value_cp=150,
        is_active=True,
        shown_to_others=True,
        status="owned",
    )

    # Stripes - active, shown
    _seed_pet(
        gm,
        character=borin,
        name="Stripes",
        kind="tiger",
        symbol="🐯",
        description="A fierce tiger that guards the camp.",
        boon="Gains +10% combat effectiveness.",
        value_cp=200,
        is_active=True,
        shown_to_others=True,
        status="owned",
    )

    # Hoot - hidden, not active
    _seed_pet(
        gm,
        character=wren,
        name="Hoot",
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
