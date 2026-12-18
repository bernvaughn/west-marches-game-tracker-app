def _client(user):
    """Helper to create a logged-in Django test client."""
    c = Client()
    c.force_login(user)
    return c


from django.test import Client
from django.urls import reverse

CLUB_SETTINGS = "accounts:club_settings"

def _client(user):
    """Helper to create a logged-in Django test client."""
    c = Client()
    c.force_login(user)
    return c


def test_pets_input_group_number_class(club_admin, club):
    """The pets input-group carries the wm-input-group-number class when the feature is on."""
    c = _client(club_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    r = c.get(url)
    assert r.status_code == 200
    body = r.content.decode()
    assert '<div class="input-group mb-3 wm-input-group-number">' in body
    assert "Pets sell for" in body
    assert 'value="50"' in body
