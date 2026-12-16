from collections import defaultdict

from django.db import migrations


def lowercase_tag_names(apps, schema_editor):
    """Lower-case every tag name. A group that would clash in a club stays as it is."""

    ItemTag = apps.get_model("items", "ItemTag")
    groups = defaultdict(list)
    for tag in ItemTag.objects.all():
        groups[(tag.club_id, tag.name.strip().lower())].append(tag)
    changed = []
    for (_club_id, lowered), tags in groups.items():
        if len(tags) != 1:
            continue
        tag = tags[0]
        if tag.name != lowered:
            tag.name = lowered
            changed.append(tag)
    ItemTag.objects.bulk_update(changed, ["name"])


class Migration(migrations.Migration):
    dependencies = [
        ("items", "0022_itemtag_color"),
    ]

    operations = [
        migrations.RunPython(lowercase_tag_names, migrations.RunPython.noop),
    ]
