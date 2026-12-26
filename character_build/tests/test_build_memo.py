"""The character build loads once per GET request and stays fresh after a write."""

import pytest
from django.db import connection
from django.http import HttpResponse
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext

from character_build import build
from character_build.models import CharacterChoice
from character_build.tests.test_choose import _post, _sheet
from character_build.tests.test_choose import setup as setup  # noqa: F401
from character_options.models import CharacterClass
from core import request_memo
from player_characters.models import CharacterAddedClass

pytestmark = [pytest.mark.django_db, pytest.mark.story("U562")]


def _count(ctx, table):
    return sum(1 for q in ctx.captured_queries if f'FROM "{table}"' in q["sql"])


@pytest.mark.sheet_lazy
def test_sheet_loads_build_once(club, character, player, login, setup):  # noqa: F811
    client = login(player)
    client.get(_sheet(club, character))  # creates the lazy settings rows, which clear the memo
    with CaptureQueriesContext(connection) as ctx:
        assert client.get(_sheet(club, character)).status_code == 200
    assert _count(ctx, "character_build_characterchoice") == 1
    assert _count(ctx, "character_build_proficiencymark") == 1


@pytest.mark.sheet_lazy
def test_sheet_reads_added_classes_once(club, character, player, login, setup):  # noqa: F811
    wizard = CharacterClass.objects.create(club=club, name="Wizard")
    CharacterAddedClass.objects.create(character=character, character_class=wizard, levels=1)
    client = login(player)
    client.get(_sheet(club, character))  # creates the lazy settings rows, which clear the memo
    with CaptureQueriesContext(connection) as ctx:
        assert client.get(_sheet(club, character)).status_code == 200
    assert _count(ctx, "player_characters_characteraddedclass") == 1


def test_post_shows_on_next_get(club, character, player, login, setup):  # noqa: F811
    client = login(player)
    before = client.get(_sheet(club, character)).content.decode()
    n_before = before.count("Not proficient")
    _post(client, club, character, setup["skills"], 0, "athletics")
    assert CharacterChoice.objects.filter(character=character).exists()
    after = client.get(_sheet(club, character)).content.decode()
    assert (
        after.count("Not proficient") == n_before - 2
    )  # one skill row in the phone list and one in the columns


def test_write_inside_a_get_clears_the_memo(character, setup):  # noqa: F811
    def view(request):
        first = build.load_build(character)
        assert build.load_build(character) is first
        CharacterChoice.objects.create(
            character=character, feature=setup["skills"], slot=0, skill="athletics"
        )
        second = build.load_build(character)
        assert second is not first
        assert len(second.picks) == len(first.picks) + 1
        return HttpResponse("ok")

    request = RequestFactory().get("/")
    assert request_memo.RequestMemoMiddleware(view)(request).status_code == 200


def test_build_state_is_read_only(character, setup):  # noqa: F811
    state = build.load_build(character)
    with pytest.raises(TypeError):
        state.picks[("x", 0)] = None
