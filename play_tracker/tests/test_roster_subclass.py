"""The table roster shows the subclass (U2489)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from character_options.models import CharacterClass
from play_sessions.models import PlaySession
from player_characters.tests.test_class_subclass_pages import make, pick

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2489")]


def _get(client, club, session, chars):
    url = reverse("play_tracker:roster", args=[club.slug, session.pk])
    url += "?" + "&".join(f"characters={c.pk}" for c in chars)
    return client.get(url)


def test_roster_shows_subclass_with_flat_queries(login, game_master, player, club):
    session = PlaySession.objects.create(club=club, title="Night", starts_at=timezone.now())
    klass = CharacterClass.objects.create(club=club, name="Barbarian")
    client = login(game_master)
    first = make(club, player, "A", klass)
    pick(first, klass, "Path of the World Tree")
    _get(client, club, session, [first])
    with CaptureQueriesContext(connection) as ctx:
        resp = _get(client, club, session, [first])
    one = len(ctx)
    assert "Barbarian (Path of the World Tree)" in resp.content.decode()
    more = [first]
    for i in range(4):
        c = make(club, player, f"B{i}", klass)
        pick(c, klass, f"Path {i}")
        more.append(c)
    with CaptureQueriesContext(connection) as ctx:
        _get(client, club, session, more)
    assert len(ctx) == one
