import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ.setdefault("DJANGO_SECRET_KEY", "test")

import django

django.setup()

from player_characters.forms import CharacterForm
from player_characters.models import Club

# Create a club
club = Club.objects.create(slug="test", name="Test Club")

# Create a form for a new character
form = CharacterForm(
    data={
        "name": "Test",
        "level": 1,
        "strength": 10,
        "dexterity": 10,
        "constitution": 10,
        "intelligence": 10,
        "wisdom": 10,
        "charisma": 10,
    }
)

# Check ability help text
print("Ability help text:")
for ability in ["strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"]:
    field = form.fields[ability]
    print(
        f"  {ability}: help_text='{field.help_text}', aria-describedby='{field.widget.attrs.get('aria-describedby', 'NOT_SET')}'"
    )

# Check that help text is empty
for ability in ["strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"]:
    field = form.fields[ability]
    assert field.help_text == "", (
        f"Help text should be empty for {ability}, but got: {field.help_text}"
    )

print("All tests passed!")
