from django.db import migrations, models

from items.trait_conversion import append_to_description, split_traits


def proposal_tags(traits, description):
    """Tag names and the new description for an old proposal's traits text."""
    names, extras = split_traits(traits)
    return names, append_to_description(description, extras)


def forwards(apps, schema_editor):
    ProposedItem = apps.get_model("agent_access", "ProposedItem")
    for row in ProposedItem._base_manager.exclude(traits=""):
        row.tags, row.description = proposal_tags(row.traits, row.description)
        row.save(update_fields=["tags", "description"])


def backwards(apps, schema_editor):
    ProposedItem = apps.get_model("agent_access", "ProposedItem")
    for row in ProposedItem._base_manager.exclude(tags=[]):
        row.traits = ", ".join(row.tags)
        row.save(update_fields=["traits"])


class Migration(migrations.Migration):
    dependencies = [
        ("agent_access", "0010_proposedline_enchantment_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="proposeditem",
            name="tags",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.RunPython(forwards, backwards),
        migrations.RemoveField(model_name="proposeditem", name="traits"),
    ]
