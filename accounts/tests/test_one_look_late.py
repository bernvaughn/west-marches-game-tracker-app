import pytest
from django.urls import reverse

pytestmark = [pytest.mark.django_db]


@pytest.mark.story("U639")
def test_invites_tabs_link_back_to_people(login, club, club_admin):
    people = reverse("accounts:index", args=[club.slug])
    for name in ("accounts:whitelist", "invites:links", "invites:requests"):
        body = login(club_admin).get(reverse(name, args=[club.slug])).content.decode()
        assert body.count('class="wm-back-link') == 1
        start = body.index("Back to people")
        assert f'href="{people}"' in body[body.rindex("<a", 0, start) : start]


@pytest.mark.story("U661")
def test_landing_says_sign_in(client):
    body = client.get("/").content.decode()
    assert "Sign in" in body
    assert "Log in" not in body
