from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

import pytest
from django.urls import reverse

from items.models import Item
from items.replacement import ReplacementSpec, retire_with_replacement
from ledger.services import Line, recent_changes, record
from ledger.tests.test_history_groups import hist, make_action, make_path_result
from player_characters import life
from player_items.models import PlayerItem
from player_items.resolve import Target, resolve

pytestmark = pytest.mark.story("U2506")


@pytest.mark.parametrize(
    "zone, moment, expected",
    [
        ("America/New_York", datetime(2027, 1, 2, 1, tzinfo=UTC), date(2027, 1, 1)),
        ("America/New_York", datetime(2027, 1, 2, 5, 1, tzinfo=UTC), date(2027, 1, 2)),
        ("Asia/Tokyo", datetime(2027, 1, 1, 23, tzinfo=UTC), date(2027, 1, 2)),
    ],
)
def test_award_pages(club, character, login, player, club_admin_client, zone, moment, expected):
    club.timezone = zone
    club.save(update_fields=["timezone"])
    client = login(player)
    with patch("django.utils.timezone.now", return_value=moment):
        award = record(character, "award", [Line(coins=100)], note="Evening award")
        make_path_result(character, make_action(club))
        dashboard = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
        history = client.get(hist(club, character))
        export = club_admin_client.get(reverse("ledger:export_csv", args=[club.slug]))

    assert expected.isoformat() in export["Content-Disposition"]
    assert f"{award.pk},{expected},{character.name}," in b"".join(export.streaming_content).decode()
    assert dashboard.context["recent_awards"][0]["date"] == expected
    assert [(row["kind"], row["date"]) for row in history.context["entries"]] == [
        ("ledger", expected),
        ("result", expected),
    ]


def test_award_queries(
    club, character, login, player, game_master, club_admin_client, django_assert_num_queries
):
    record(character, "award", [Line(coins=100)])
    make_path_result(character, make_action(club))
    client = login(player)
    gm = login(game_master)
    for count, user, url in [
        (22, client, hist(club, character)),
        (5, club_admin_client, reverse("ledger:export_csv", args=[club.slug])),
        (19, gm, reverse("characters:consume", args=[club.slug, character.pk])),
    ]:
        with django_assert_num_queries(count):
            response = user.get(url)
            assert response.status_code == 200


def test_recent_changes_and_replacement(club, character, item, club_admin):
    club.timezone = "America/New_York"
    club.save(update_fields=["timezone"])
    evening = datetime(2027, 1, 2, 1, tzinfo=UTC)
    today = date(2027, 1, 1)
    with patch("django.utils.timezone.now", return_value=evening):
        award = record(
            character, "award", [Line(item=item, quantity=1)], date=today - timedelta(days=30)
        )
        assert recent_changes(character) == [award]
        replacement = ReplacementSpec(
            item=Item.objects.create(club=club, name="New rope", value_cp=100)
        )
        retire_with_replacement(club, item, replacement, club_admin)
        assert character.ledger_entries.exclude(pk=award.pk).get().date == today


def test_status_changes(club, character):
    club.timezone = "America/New_York"
    club.save(update_fields=["timezone"])
    evening = datetime(2027, 1, 2, 1, tzinfo=UTC)
    today = date(2027, 1, 1)
    with patch("django.utils.timezone.now", return_value=evening):
        assert life.archive(character, by=None).date == today
        assert life.unarchive(character, by=None).date == today
        with pytest.raises(life.LifeError, match="future"):
            life.mark_dead(character, by=None, died_on=today + timedelta(days=1))
        assert life.mark_dead(character, by=None).date == today
        assert life.undo_death(character, by=None).date == today


def test_resolved_item_date(club, character, club_admin):
    club.timezone = "America/New_York"
    club.save(update_fields=["timezone"])
    PlayerItem.objects.create(club=club, character=character, name="Potion", quantity=1)
    entries = PlayerItem.objects.for_club(club)
    evening = datetime(2027, 1, 2, 1, tzinfo=UTC)
    with patch("django.utils.timezone.now", return_value=evening):
        resolve(club, entries, Target(name="Healing Potion"), club_admin)
    assert character.ledger_entries.get().date == date(2027, 1, 1)
