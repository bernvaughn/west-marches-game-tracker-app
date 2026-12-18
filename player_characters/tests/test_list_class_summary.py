"""Character list pages show every class (U358)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from character_options.models import CharacterClass
from player_characters.models import Character, CharacterAddedClass

pytestmark = pytest.mark.story("U358")

PAGES = ["index", "directory", "archived", "fallen", "slips", "slips_print", "bulk_award"]


@pytest.fixture
def wizard(club):
    return CharacterClass.objects.create(club=club, name="Wizard")


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


def _make(club, owner, name, char_class, wizard=None, page=""):
    c = Character.objects.create(
        club=club,
        owner=owner,
        name=name,
        level=5 if wizard else 3,
        class_option=char_class,
        char_class="Fighter",
        archived_at=timezone.now() if page == "archived" else None,
        died_on=timezone.now().date() if page == "fallen" else None,
    )
    if wizard:
        CharacterAddedClass.objects.create(character=c, character_class=wizard, levels=2)
    return c


def _url(club, page, chars):
    url = reverse(f"characters:{page}", args=[club.slug])
    if page == "slips_print":
        url += "?" + "&".join(f"characters={c.pk}" for c in chars)
    return url


@pytest.mark.parametrize("page", PAGES)
def test_page_shows_every_class(page, club, owner, char_class, wizard, club_admin, login):
    multi = _make(club, owner, "Multi", char_class, wizard, page)
    single = _make(club, owner, "Single", char_class, page=page)
    html = login(club_admin).get(_url(club, page, [multi, single])).content.decode()
    assert "Fighter 3 / Wizard 2" in html
    assert "Fighter 3 /" not in html.replace("Fighter 3 / Wizard 2", "")
    assert "Fighter" in html


def _count(ctx):
    # The bulk award item picker queries items per row; that is not about classes.
    return len([q for q in ctx.captured_queries if 'FROM "items_item"' not in q["sql"]])


# Each slip loads its own build for the worked numbers (U634), so slips_print grows by design.
# test_u634_worked_combat_numbers pins that cost.
COUNTED_PAGES = [page for page in PAGES if page != "slips_print"]


@pytest.mark.parametrize("page", COUNTED_PAGES)
def test_query_count_does_not_grow(page, club, owner, char_class, wizard, club_admin, login):
    chars = [_make(club, owner, "M0", char_class, wizard, page)]
    client = login(club_admin)
    client.get(_url(club, page, chars))  # warm caches
    with CaptureQueriesContext(connection) as ctx:
        client.get(_url(club, page, chars))
    base = _count(ctx)
    chars += [_make(club, owner, f"M{i}", char_class, wizard, page) for i in (1, 2)]
    with CaptureQueriesContext(connection) as more:
        client.get(_url(club, page, chars))
    assert _count(more) == base
