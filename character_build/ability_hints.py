"""One plain line that names the abilities a class uses most."""

HINTS: dict[str, str] = {
    "barbarian": "Barbarians use Strength, then Constitution.",
    "bard": "Bards use Charisma, then Dexterity.",
    "cleric": "Clerics use Wisdom, then Constitution.",
    "druid": "Druids use Wisdom, then Constitution.",
    "fighter": "Fighters use Strength or Dexterity, then Constitution.",
    "monk": "Monks use Dexterity and Wisdom.",
    "paladin": "Paladins use Strength and Charisma.",
    "ranger": "Rangers use Dexterity and Wisdom.",
    "rogue": "Rogues use Dexterity, then Constitution.",
    "sorcerer": "Sorcerers use Charisma, then Constitution.",
    "warlock": "Warlocks use Charisma, then Constitution.",
    "wizard": "Wizards use Intelligence, then Constitution.",
}


def class_hint(character) -> str:
    """Return the line for the character's class, or an empty string."""
    name = (character.char_class or "").strip().lower()
    return HINTS.get(name, "")
