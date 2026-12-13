"""Data migration for the Town street contract (U253).

Existing shop positions never change. Existing quests and downtime actions
are appended after each club's last shop, in name order (case-insensitive,
then id); then the cartographer and graveyard fixtures are created after
them. Clubs with no shops start at 0.
"""

from django.db import migrations, models
from django.db.models import Max
from django.db.models.functions import Lower

FIXTURE_DEFAULTS = (("cartographer", "tower"), ("graveyard", "chapel"))


def assign_town_positions(apps, schema_editor):
    Club = apps.get_model("accounts", "Club")
    Shop = apps.get_model("shops", "Shop")
    Quest = apps.get_model("quests", "Quest")
    DowntimeAction = apps.get_model("downtime", "DowntimeAction")
    TownFixture = apps.get_model("shops", "TownFixture")

    for club in Club.objects.all().order_by("id"):
        last_shop = Shop.objects.filter(club=club).aggregate(max_pos=Max("street_position"))[
            "max_pos"
        ]
        position = (last_shop + 1) if last_shop is not None else 0

        quests = []
        for quest in Quest.objects.filter(club=club).order_by(Lower("name"), "id"):
            quest.street_position = position
            quests.append(quest)
            position += 1
        Quest.objects.bulk_update(quests, ["street_position"])

        actions = []
        for action in DowntimeAction.objects.filter(club=club).order_by(Lower("name"), "id"):
            action.street_position = position
            actions.append(action)
            position += 1
        DowntimeAction.objects.bulk_update(actions, ["street_position"])

        for kind, building in FIXTURE_DEFAULTS:
            TownFixture.objects.create(
                club=club, kind=kind, building=building, street_position=position
            )
            position += 1


def unassign_town_positions(apps, schema_editor):
    # Positions on quests and actions are harmless without the fixtures; the
    # reverse pass only removes the fixed places the migration created.
    TownFixture = apps.get_model("shops", "TownFixture")
    TownFixture.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ("shops", "0009_alter_shop_building_townfixture"),
        ("quests", "0003_quest_building_quest_street_position"),
        ("downtime", "0003_downtimeaction_building_and_more"),
    ]

    operations = [
        migrations.RunPython(assign_town_positions, unassign_town_positions),
    ]
