from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

import pytest
from django.urls import reverse

from player_characters.character_death_forms import DeathForm


@pytest.mark.story("U2507")
@pytest.mark.parametrize(
    "zone, moment, today",
    [
        ("America/New_York", datetime(2027, 1, 2, 1, tzinfo=UTC), date(2027, 1, 1)),
        ("America/New_York", datetime(2027, 1, 2, 5, 1, tzinfo=UTC), date(2027, 1, 2)),
        ("Asia/Tokyo", datetime(2027, 1, 1, 23, tzinfo=UTC), date(2027, 1, 2)),
    ],
)
def test_club_dates(
    club, character, game_master, login, zone, moment, today, django_assert_num_queries
):
    club.timezone = zone
    club.save(update_fields=["timezone"])
    with patch("django.utils.timezone.now", return_value=moment):
        client = login(game_master)
        client.defaults["HTTP_HX_REQUEST"] = "true"
        args = [club.slug, character.pk]
        with django_assert_num_queries(20):
            response = client.get(reverse("characters:death", args=args))
        form = response.context["form"]
        assert form["died_on"].value() == today
        assert form.fields["died_on"].widget.attrs["max"] == today.isoformat()
        assert DeathForm({"died_on": today}, club=club).is_valid()
        tomorrow = today + timedelta(days=1)
        assert "died_on" in DeathForm({"died_on": tomorrow}, club=club).errors

        for page, params, count in [
            ("characters:adjust", args, 17),
            ("characters:consume", args, 17),
            ("characters:bulk_award", [club.slug], 26),
            ("downtime:points_award", [club.slug], 25),
        ]:
            with django_assert_num_queries(count):
                response = client.get(reverse(page, args=params))
            assert response.context["form"]["date"].value() == today

        with django_assert_num_queries(24):
            economy = client.get(reverse("economy:index", args=[club.slug]))
        assert economy.context["wealth"].dates[-1] == today

        with django_assert_num_queries(19):
            calendar = client.get(reverse("play_sessions:calendar", args=[club.slug]))
        assert calendar.context["today"] == today
