from django.db import migrations


def forwards(apps, schema_editor):
    Character = apps.get_model("player_characters", "Character")
    if not Character.objects.filter(perception_bonus__isnull=False).exists():
        return
    from character_build import perception_move

    perception_move.move_all()


class Migration(migrations.Migration):
    dependencies = [
        ("character_build", "0003_parts_and_adjustments"),
        ("player_characters", "0025_character_portrait"),
        ("character_options", "0012_srd_edited"),
        ("character_options", "0013_characterclass_hit_die"),
        ("player_characters", "0026_character_ability_method"),
        ("character_ac", "0001_initial"),
    ]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
