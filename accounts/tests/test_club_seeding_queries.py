"""Query budget for creating one club with all of its seed data."""

import pytest
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext

from accounts.club_seeding import seed_new_club
from accounts.models import Club
from accounts.starter_content import seed_starter_content
from character_options.models import FeatureOption, OptionFeature
from items.enchanting import _sync_paused
from items.models import Item
from map.models import XPLevel
from starting_equipment.models import (
    MagicEntitlement,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassLine,
    StartingEquipmentLevelCoins,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1390")]

# Main measured 4,741 queries for the same three calls. Half is 2,370.
QUERY_CEILING = 2360  # was 2300; the 17 SRD weapons add about 45 queries, mostly tagging

ROW_MODELS = (
    Item,
    OptionFeature,
    FeatureOption,
    XPLevel,
    StartingEquipmentClassLine,
    StartingEquipmentBackgroundLine,
    StartingEquipmentLevelCoins,
    MagicEntitlement,
)


def test_new_club_query_count():
    with CaptureQueriesContext(connection) as ctx:
        with transaction.atomic():
            club = Club.objects.create(name="Fast", slug="fast")
            seed_new_club(club)
            seed_starter_content(club)
    assert len(ctx) <= QUERY_CEILING, len(ctx)


def test_second_seed_run_changes_nothing():
    club = Club.objects.create(name="Twice", slug="twice")
    seed_new_club(club)
    before = {m: sorted(m.objects.values_list("pk", flat=True)) for m in ROW_MODELS}
    seed_new_club(club)
    after = {m: sorted(m.objects.values_list("pk", flat=True)) for m in ROW_MODELS}
    assert before == after


def test_sync_pause_ends_after_seeding():
    club = Club.objects.create(name="Pause", slug="pause")
    seed_new_club(club)
    assert _sync_paused.get() is False
