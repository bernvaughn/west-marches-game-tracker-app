import pytest
from django.urls import reverse

from items.models import ItemTag
from ledger.services import Line, record
from player_characters.junk import set_junk
from player_items.models import PlayerItem

pytestmark = [pytest.mark.django_db, pytest.mark.story("U771")]


@pytest.fixture
def owned(character, item):
    record(character, "award", [Line(item=item, quantity=5)])
    return character


def sheet(login, user, club, character):
    url = reverse("characters:detail", args=[club.slug, character.pk])
    return login(user).get(url).content.decode()


def test_toggle_is_icon_only_and_labelled(club, login, player, owned, item):
    body = sheet(login, player, club, owned)
    assert f'aria-label="Actions for {item.name}"' in body
    assert "wm-sheet-item-tags" not in body


def test_fully_junk_item_shows_no_count(club, login, player, owned, item):
    set_junk(owned, item, 5, player)
    body = sheet(login, player, club, owned)
    assert ">Junk</span>" in body
    assert "Junk &times;" not in body


def test_part_junk_item_shows_count_once(club, login, player, owned, item):
    set_junk(owned, item, 2, player)
    body = sheet(login, player, club, owned)
    assert body.count("Junk &times;2") == 1


def test_five_tags_show_three_pills_and_more(club, login, player, owned, item):
    for name in "abcde":
        item.tags.add(ItemTag.objects.create(club=club, name=f"tag-{name}"))
    body = sheet(login, player, club, owned)
    assert body.count('class="wm-trait wm-trait--') == 3
    assert "+2 more" in body


def test_player_written_row_has_menu(club, login, player, character):
    PlayerItem.objects.create(club=club, character=character, name="Lucky coin", quantity=1)
    body = sheet(login, player, club, character)
    assert 'aria-label="Actions for Lucky coin"' in body
    assert 'aria-label="Edit Lucky coin"' in body
    assert 'aria-label="Remove Lucky coin"' in body
