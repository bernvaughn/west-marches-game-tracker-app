import pytest
from django.urls import reverse

from play_sessions.models import SessionSettings

pytestmark = pytest.mark.story("U2419")


def test_session_settings(club, club_admin_client):
    url = reverse("play_sessions:settings", args=[club.slug])
    fields = ["appearance_bonus_points", "personality_bonus_points"]
    page = club_admin_client.get(url)
    for field in fields:
        assert page.context["form"][field].value() == 1
        assert f'name="{field}"' in page.content.decode()
        for invalid in ("-1", "6", "1.5", ""):
            response = club_admin_client.post(url, {"award_points": 0, field: invalid})
            assert field in response.context["form"].errors

    data = {"award_points": 0, "appearance_bonus_points": 0, "personality_bonus_points": 5}
    assert club_admin_client.post(url, data).status_code == 302
    assert club_admin_client.post(url, {"award_points": 3}).status_code == 302
    settings = SessionSettings.objects.get(club=club)
    assert settings.award_points == 3
    assert settings.appearance_bonus_points == 0
    assert settings.personality_bonus_points == 5
