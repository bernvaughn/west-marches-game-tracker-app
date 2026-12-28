import re

import pytest
from django.urls import reverse

from items.models import ItemTag
from ledger.services import Line, record
from player_characters.junk import set_junk
from player_items.models import PlayerItem
from tests.html_utils import strip_tokens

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
    assert re.search(r'<div class="wm-inv-tags">\s*</div>', body)


def test_fully_junk_item_shows_no_count(club, login, player, owned, item):
    set_junk(owned, item, 5, player)
    body = sheet(login, player, club, owned)
    assert ">Junk</span>" in body
    assert "Junk &times;" not in body


def test_part_junk_item_shows_count_once(club, login, player, owned, item):
    set_junk(owned, item, 2, player)
    body = sheet(login, player, club, owned)
    assert body.count("Junk &times;2") == 1


@pytest.mark.story("U869")
def test_five_tags_show_five_pills_and_no_more(club, login, player, owned, item):
    for name in "abcde":
        item.tags.add(ItemTag.objects.create(club=club, name=f"tag-{name}"))
    body = sheet(login, player, club, owned)
    assert body.count('class="wm-trait wm-trait--') == 5
    assert "more" not in strip_tokens(body).split("wm-inv-tags", 1)[1].split("</tr>", 1)[0]


@pytest.mark.story("U869")
def test_one_tag_shows_one_pill_in_the_tag_row(club, login, player, owned, item):
    item.tags.add(ItemTag.objects.create(club=club, name="gear"))
    body = sheet(login, player, club, owned)
    assert body.count('class="wm-trait wm-trait--') == 1
    assert body.count('class="wm-inv-tags"') == 1


@pytest.mark.story("U869")
def test_untagged_item_still_has_an_empty_tag_row(club, login, player, owned, item):
    body = sheet(login, player, club, owned)
    assert len(re.findall(r'<div class="wm-inv-tags">\s*</div>', body)) == 1


@pytest.mark.story("U869")
def test_player_written_row_has_an_empty_tag_row(club, login, player, character):
    PlayerItem.objects.create(club=club, character=character, name="Lucky coin", quantity=1)
    body = sheet(login, player, club, character)
    assert len(re.findall(r'<div class="wm-inv-tags">\s*</div>', body)) == 1


def test_player_written_row_has_menu(club, login, player, character):
    PlayerItem.objects.create(club=club, character=character, name="Lucky coin", quantity=1)
    body = sheet(login, player, club, character)
    assert 'aria-label="Actions for Lucky coin"' in body
    assert 'aria-label="Edit Lucky coin"' in body
    assert 'aria-label="Remove Lucky coin"' in body
