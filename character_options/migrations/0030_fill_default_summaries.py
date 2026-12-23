"""Fill the plain line on default options that still have none."""

from django.db import migrations

CLASS_LINES = {
    "Barbarian": "very strong, gets angry in a fight and is hard to hurt.",
    "Bard": "uses music and words to cast spells and help friends.",
    "Cleric": "gets magic from a god, heals friends and fights evil.",
    "Druid": "uses nature magic and can turn into an animal.",
    "Fighter": "tough, good with any weapon.",
    "Monk": "fast, fights with bare hands and needs no armor.",
    "Paladin": "a holy knight in heavy armor who can heal.",
    "Ranger": "a hunter, good with a bow and at home outdoors.",
    "Rogue": "quiet and quick, hits hard from hiding and picks locks.",
    "Sorcerer": "born with magic, casts strong spells.",
    "Warlock": "made a deal with a strange power to get magic.",
    "Wizard": "learns magic from books and knows many spells.",
}

SPECIES_LINES = {
    "Aasimar": "has a touch of heaven, can heal and glow with light.",
    "Dragonborn": "looks like a dragon and can breathe fire or ice.",
    "Dwarf": "short and sturdy, hard to poison, sees in the dark.",
    "Elf": "graceful, sees in the dark and does not need sleep.",
    "Gnome": "small and clever, hard to fool with magic.",
    "Goliath": "very big and strong, with the blood of giants.",
    "Half-Elf": "part human, part elf, friendly and good at many things.",
    "Half-Orc": "part human, part orc, strong and hard to knock down.",
    "Halfling": "small, brave and lucky.",
    "Human": "can be good at anything, an easy first choice.",
    "Orc": "strong and fast, keeps going when badly hurt.",
    "Tiefling": "has horns and a tail, and knows a little magic.",
}

BACKGROUND_LINES = {
    "Acolyte": "grew up in a temple and knows about gods.",
    "Artisan": "made and sold things with their hands.",
    "Charlatan": "lived by tricks, lies and fake names.",
    "Criminal": "lived by theft and knows the wrong people.",
    "Entertainer": "sang, danced or acted for a crowd.",
    "Farmer": "worked the land, strong and patient.",
    "Guard": "kept watch at a gate or wall.",
    "Guide": "grew up outdoors and knows the wild paths.",
    "Hermit": "lived alone, far from other people.",
    "Merchant": "bought and sold goods, good with coins and deals.",
    "Noble": "grew up rich, with a family name people know.",
    "Sage": "spent years with books and knows many facts.",
    "Sailor": "worked on ships and knows the sea.",
    "Scribe": "copied books and letters, careful with words.",
    "Soldier": "trained for war and fought in an army.",
    "Wayfarer": "grew up poor on the streets and learned to get by.",
}


def fill_lines(apps, schema_editor):
    for model_name, lines in (
        ("CharacterClass", CLASS_LINES),
        ("Species", SPECIES_LINES),
        ("Background", BACKGROUND_LINES),
    ):
        model = apps.get_model("character_options", model_name)
        for name, line in lines.items():
            model.objects.filter(name__iexact=name, summary="").update(summary=line)


class Migration(migrations.Migration):
    dependencies = [("character_options", "0029_option_summary")]

    operations = [migrations.RunPython(fill_lines, migrations.RunPython.noop)]
