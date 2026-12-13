"""Tests that every pets URL name resolves to a stub view (U278, U280)."""

import pytest
from django.test import Client
from django.urls import NoReverseMatch, reverse

from pets.urls import urlpatterns

pytestmark = [pytest.mark.django_db, pytest.mark.story("U278")]

EXPECTED_NAMES = [
    "corral",
    "activate",
    "rename",
    "show",
    "shared",
    "manage",
    "create",
    "copy",
    "detail",
    "edit",
    "remove",
    "reassign",
    "sell",
]

NAME_ARGS = {
    "corral": [],
    "activate": [1],
    "rename": [1],
    "show": [1],
    "shared": [],
    "manage": [],
    "create": [],
    "copy": [1],
    "detail": [1],
    "edit": [1],
    "remove": [1],
    "reassign": [1],
    "sell": [1],
}


def test_all_thirteen_names_registered():
    """The design table has 13 names and urlpatterns matches it exactly."""
    assert len(urlpatterns) == 13
    assert {p.name for p in urlpatterns} == set(EXPECTED_NAMES)


def test_every_name_reverses(club):
    """Every name reverses with club_slug and pet_id where applicable."""
    for name in EXPECTED_NAMES:
        args = [club.slug, *NAME_ARGS[name]]
        try:
            reverse(f"pets:{name}", args=args)
        except NoReverseMatch as exc:
            raise AssertionError(f"pets:{name} did not reverse: {exc}") from exc


# ``corral``, ``activate``, ``rename`` and ``show`` are built in this slice and
# render real pages (activate/rename/show only accept POST), so they are
# excluded from the stubbed-view GET check and covered by test_corral.py.
NOT_BUILT = [n for n in EXPECTED_NAMES if n not in ("corral", "activate", "rename", "show")]


def test_member_get_returns_not_built(club, player, login):
    """A GET by a member returns 200 with 'Not built yet' for every stubbed view.

    ``pets:corral``, ``activate``, ``rename`` and ``show`` are built in this
    slice and render real pages, so they are excluded here and covered by
    ``pets/tests/test_corral.py``. ``shared`` is built by the shared-view
    slice and is also excluded.
    """
    client = login(player)
    for name in NOT_BUILT:
        if name == "shared":
            continue  # U280: shared view is built
        url = reverse(f"pets:{name}", args=[club.slug, *NAME_ARGS[name]])
        response = client.get(url)
        assert response.status_code == 200, f"{name}: {response.status_code}"
        assert "Not built yet" in response.content.decode()


def test_anonymous_redirects_to_login(club):
    """An anonymous request redirects to login."""
    client = Client()
    login_url = reverse("login")
    for name in EXPECTED_NAMES:
        url = reverse(f"pets:{name}", args=[club.slug, *NAME_ARGS[name]])
        response = client.get(url)
        assert response.status_code == 302, f"{name}: {response.status_code}"
        assert response.url.startswith(login_url)


def test_other_club_refused(club, login):
    """A user who is not a member of the club is refused."""
    from accounts.models import User

    user = User.objects.create_user("outsider@example.com", password="pw", display_name="Outsider")
    client = login(user)
    for name in EXPECTED_NAMES:
        url = reverse(f"pets:{name}", args=[club.slug, *NAME_ARGS[name]])
        response = client.get(url)
        assert response.status_code == 404, f"{name}: {response.status_code}"
