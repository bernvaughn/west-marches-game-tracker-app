import pytest
from django.urls import reverse

from ledger.services import Line, record
from player_characters.models import FavoriteItem

pytestmark = [pytest.mark.django_db, pytest.mark.story("U693")]


@pytest.fixture
def owned(character, item):
    record(character, "award", [Line(item=item, quantity=2), Line(coins=100)])
    return character


def sheet(login, user, club, character):
    url = reverse("characters:detail", args=[club.slug, character.pk])
    return login(user).get(url).content.decode()


def test_owner_menu_words_in_order(club, login, player, owned, item):
    body = sheet(login, player, club, owned)
    assert f'aria-label="Actions for {item.name}"' in body
    assert "Actions</button>" not in body
    assert "three-dots-vertical" in body
    words = [
        "Favorite</button>",
        "Use up or lose</a>",
        "Mark as junk</a>",
        "Add note</a>",
        "Print card: One card per item type",
        "Full page</a>",
        "Grid spot</a>",
    ]
    pos = [body.index(w) for w in words]
    assert pos == sorted(pos)
    assert "wm-favorite-btn" not in body[body.index("<main") :]


def test_non_owner_has_no_owner_actions(club, login, game_master, owned):
    body = sheet(login, game_master, club, owned)
    assert "Use up or lose" not in body
    assert "Add note</a>" not in body
    assert "Mark as junk</a>" in body


def test_favorite_shows_star_mark_and_remove_word(club, login, player, owned, item):
    FavoriteItem.objects.create(character=owned, item=item)
    body = sheet(login, player, club, owned)
    assert "Remove favorite</button>" in body
    assert 'aria-pressed="true"' in body
    assert 'class="wm-fav-mark"' in body
    assert '<span class="visually-hidden">Favorite</span>' in body


@pytest.mark.story("U1459")
def test_owner_menu_offers_sell_to_other_players(club, login, player, owned):
    body = sheet(login, player, club, owned)
    assert body.index("Mark as junk</a>") < body.index("Sell to other players</a>")


@pytest.mark.story("U1459")
def test_gm_menu_has_no_sell_to_other_players(club, login, game_master, owned):
    assert "Sell to other players" not in sheet(login, game_master, club, owned)


@pytest.mark.story("U1459")
def test_valueless_item_has_no_sell_to_other_players(club, login, player, owned, item):
    item.value_cp = 0
    item.save()
    assert "Sell to other players" not in sheet(login, player, club, owned)
