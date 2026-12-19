"""Retag species and species features by rules edition.

Half-Elf and Half-Orc "Ability Score Increase" is SRD 5.1 text, so it is 2014 only. The three
Goliath features are SRD 5.2.1 text, so they are 2024 only. Aasimar is for both editions.
The texts are literals, because the seed data changes over time and a migration must not
follow it. Only rows that still hold the seeded values change. No row is deleted, so picks
that point at a feature stay linked.

This is a copy of the helper as it was when the migration was written, so the migration does
not follow later app code.
"""

from django.db import migrations

ASI = "Ability Score Increase"
ASI_TEXTS = {
    "half-elf": "Your Charisma score increases by 2, and two other scores of your choice by 1.",
    "half-orc": "Your Strength score increases by 2, and your Constitution score by 1.",
}
# name -> (level, seeded description)
GOLIATH_FEATURES = {
    "Giant Ancestry": (
        1,
        "Choose a boon from your giant ancestors. Use it a number of times equal "
        "to Proficiency Bonus per Long Rest.",
    ),
    "Large Form": (
        5,
        "As a Bonus Action, become Large for 10 minutes: Advantage on Strength "
        "checks and Speed +10 feet. Once per Long Rest.",
    ),
    "Powerful Build": (
        1,
        "You have Advantage on ability checks to end the Grappled condition. You "
        "count as one size larger for carrying capacity.",
    ),
}


def _retag(feature_model, species_name, name, level, description, old, new):
    rows = feature_model.objects.filter(
        species__name__iexact=species_name,
        name=name,
        is_srd=True,
        level=level,
        edition=old,
        description=description,
    )
    for row in rows:
        clash = feature_model.objects.filter(
            species_id=row.species_id, name__iexact=name, edition=new
        ).exists()
        if not clash:
            row.edition = new
            row.save(update_fields=["edition"])


def retag_species_editions(species_model, feature_model):
    """Apply the new edition tags to rows that still hold the seeded values."""
    for species_name, text in ASI_TEXTS.items():
        _retag(feature_model, species_name, ASI, 1, text, "", "2014")
    for name, (level, text) in GOLIATH_FEATURES.items():
        _retag(feature_model, "Goliath", name, level, text, "", "2024")
    species_model.objects.filter(name="Aasimar", edition="2024").update(edition="")


def restore_species_editions(species_model, feature_model):
    """Undo ``retag_species_editions`` on rows that still hold the new tags."""
    for species_name, text in ASI_TEXTS.items():
        _retag(feature_model, species_name, ASI, 1, text, "2014", "")
    for name, (level, text) in GOLIATH_FEATURES.items():
        _retag(feature_model, "Goliath", name, level, text, "2024", "")
    species_model.objects.filter(name="Aasimar", edition="").update(edition="2024")


def forward(apps, schema_editor):
    retag_species_editions(
        apps.get_model("character_options", "Species"),
        apps.get_model("character_options", "OptionFeature"),
    )


def backward(apps, schema_editor):
    restore_species_editions(
        apps.get_model("character_options", "Species"),
        apps.get_model("character_options", "OptionFeature"),
    )


class Migration(migrations.Migration):

    dependencies = [
        ("character_options", "0008_customvaluereview"),
    ]

    operations = [
        migrations.RunPython(forward, backward),
    ]
