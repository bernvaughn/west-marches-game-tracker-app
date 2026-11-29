# Remove the game master from play sessions.

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("play_sessions", "0005_delete_sessionrsvp"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="playsession",
            name="game_master",
        ),
    ]
