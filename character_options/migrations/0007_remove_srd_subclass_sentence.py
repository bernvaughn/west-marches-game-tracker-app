"""Remove the fixed subclass list from the seeded subclass-choice texts.

The list of subclasses is now read from the club's active subclasses. The texts are
literals, because the seed data changes over time and a migration must not follow it.


This is a copy of the helper as it was when the migration was written, so the migration does
not follow later app code.
"""

from django.db import migrations

SUBCLASS_SENTENCE_FIXES = {
    "Choose a Druid subclass. The SRD has Circle of the Land.": "Choose a Druid subclass.",
    "Choose a Fighter subclass. The SRD has Champion.": "Choose a Fighter subclass.",
    "Choose a Monk subclass. The SRD has Warrior of the Open Hand.": "Choose a Monk subclass.",
    "Choose a druid circle. The SRD has Circle of the Land. It grants features at "
    "levels 2, 3, 6, 10 and 14.": "Choose a druid circle. It grants features at "
    "levels 2, 3, 6, 10 and 14.",
    "Choose a martial archetype. The SRD has Champion. It grants features at levels "
    "3, 7, 10, 15 and 18.": "Choose a martial archetype. It grants features at levels "
    "3, 7, 10, 15 and 18.",
    "Choose a monastic tradition. The SRD has Way of the Open Hand. It grants "
    "features at levels 3, 6, 11 and 17.": "Choose a monastic tradition. It grants "
    "features at levels 3, 6, 11 and 17.",
}


def _rewrite(feature_model, pairs):
    for old, new in pairs:
        feature_model.objects.filter(choice_kind="subclass", description=old).update(
            description=new
        )


def remove_srd_subclass_sentence(feature_model):
    """Drop the "The SRD has ..." sentence from rows that still hold the seeded text."""
    _rewrite(feature_model, SUBCLASS_SENTENCE_FIXES.items())


def restore_srd_subclass_sentence(feature_model):
    """Undo ``remove_srd_subclass_sentence`` on rows that still hold the new seeded text."""
    _rewrite(feature_model, ((new, old) for old, new in SUBCLASS_SENTENCE_FIXES.items()))

def forward(apps, schema_editor):
    remove_srd_subclass_sentence(apps.get_model("character_options", "OptionFeature"))


def backward(apps, schema_editor):
    restore_srd_subclass_sentence(apps.get_model("character_options", "OptionFeature"))


class Migration(migrations.Migration):

    dependencies = [
        ("character_options", "0006_optionfeature_uses_recharge_level_table"),
    ]

    operations = [
        migrations.RunPython(forward, backward),
    ]
