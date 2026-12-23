"""Starting gear lookups are memoised once per GET request (U562)."""

import io
import re

import pytest
from django.core.management import call_command
from django.db import connection
from django.http import HttpResponse
from django.test import Client, RequestFactory
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from core.request_memo import RequestMemoMiddleware
from player_characters.models import Character
from starting_equipment import magic
from starting_equipment.lock import starting_items_done
from starting_equipment.models import (
    MagicEntitlement,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentLevelCoins,
)
from starting_equipment.services import (
    claim_starting_equipment,
    explain_starting_equipment,
    get_choice_groups,
    gold_options,
    would_grant,
)

pytestmark = [pytest.mark.story("U562"), pytest.mark.sheet_lazy]

GEAR_SQL = re.compile(r'(FROM|JOIN) "starting_equipment_')


def in_memo(func):
    """Run `func()` inside an open request memo and return its result."""
    result = []

    def view(request):
        result.append(func())
        return HttpResponse()

    RequestMemoMiddleware(view)(RequestFactory().get("/"))
    return result[0]


@pytest.mark.django_db
def test_sheet_reads_starting_gear_tables_at_most_ten_times():
    from accounts.models import Club, User

    call_command("seed_demo", stdout=io.StringIO())
    club = Club.objects.get()
    alice = User.objects.get(email="alice@example.com")
    sheet = Character.objects.filter(club=club, owner__user=alice).first()
    url = reverse("characters:detail", args=[club.slug, sheet.pk])
    client = Client()
    client.force_login(alice)
    client.get(url, follow=True)
    with CaptureQueriesContext(connection) as ctx:
        response = client.get(url, follow=True)
    assert response.status_code == 200
    gear = [q["sql"] for q in ctx.captured_queries if GEAR_SQL.search(q["sql"])]
    assert len(gear) <= 10, "\n".join(gear)


def test_claim_in_post_shows_on_next_get(club, player, locked_character, login):
    client = login(player)
    detail_url = reverse("characters:detail", args=[club.slug, locked_character.pk])
    first = client.get(detail_url)
    assert first.status_code == 200
    assert "Inventory locked" in first.content.decode()

    claim_url = reverse("starting_equipment:claim", args=[club.slug, locked_character.pk])
    assert client.post(claim_url, HTTP_HX_REQUEST="true").status_code == 204

    second = client.get(detail_url)
    assert second.status_code == 200
    assert "Inventory locked" not in second.content.decode()
    locked_character.refresh_from_db()
    assert locked_character.starting_equipment_claimed is True


def test_write_inside_one_get_clears_the_memo(locked_character, player):
    template = magic.active_template(locked_character.club_id)

    def run():
        before = starting_items_done(locked_character)
        claim_starting_equipment(locked_character, template, player)
        locked_character.refresh_from_db()
        return before, starting_items_done(locked_character)

    assert in_memo(run) == (False, True)


@pytest.fixture
def rich_character(locked_character, item):
    entry = StartingEquipmentClassEntry.objects.get(template__club=locked_character.club)
    entry.gold_option_cp = 500
    entry.save()
    for _ in range(2):
        StartingEquipmentClassLine.objects.create(
            class_entry=entry, item=item, quantity=1, is_choice=True, choice_group="weapon"
        )
    StartingEquipmentLevelCoins.objects.create(template=entry.template, level=3, coins_cp=900)
    MagicEntitlement.objects.create(
        template=entry.template, min_level=2, max_level=5, rarity="common", count=1
    )
    locked_character.level = 3
    locked_character.save()
    return locked_character


def test_memoised_values_are_copies(rich_character):
    template = magic.active_template(rich_character.club_id)

    def run():
        out = []
        for fn in (
            lambda: explain_starting_equipment(rich_character, template),
            lambda: get_choice_groups(rich_character, template),
            lambda: gold_options(rich_character, template),
            lambda: magic.entitlement_for_level(template, 3),
        ):
            first = fn()
            snapshot = list(first)
            if isinstance(first, list):
                first.append("junk")
            else:
                first["junk"] = 1
            second = fn()
            out.append(list(second) == snapshot)
        return out

    assert in_memo(run) == [True] * 4


def test_same_answers_with_and_without_memo(rich_character):
    template = magic.active_template(rich_character.club_id)

    def answers():
        return (
            would_grant(rich_character, template),
            explain_starting_equipment(rich_character, template),
            get_choice_groups(rich_character, template),
            gold_options(rich_character, template),
            magic.magic_claim_done(rich_character),
        )

    plain = answers()
    assert in_memo(answers) == plain
    assert plain[0] is True
    assert plain[2] and plain[3]
    assert plain[4] is False
