import pytest
from django.urls import reverse

from downtime.adventure.awards import action_awards, load_entries, load_trees
from downtime.adventure.gates import gate_state, held_tag_ids
from downtime.models import DowntimeAction, DowntimeEntry, DowntimeEntryItem
from items.models import ItemTag
from ledger.services import Line, item_quantities, record
from tests.test_query_budgets import measure

pytestmark = [pytest.mark.django_db, pytest.mark.story("U984")]


def make_actions(club, make_adventure, item, tag, count):
    """Make `count` actions: adventures with every gate kind, plus plain ones."""
    actions = []
    for n in range(count):
        action = DowntimeAction.objects.create(club=club, name=f"Job {n:02d}", cost=1 + n % 3)
        if n % 2:
            entry = DowntimeEntry.objects.create(action=action, label=f"Plain {n}", weight=1)
            DowntimeEntryItem.objects.create(entry=entry, item=item)
        else:
            make_adventure(
                action,
                {
                    "text": "Start",
                    "choices": [
                        {
                            "label": "Rope way",
                            "gate": {"item_id": item.pk},
                            "goes_to": {
                                "prompt": {
                                    "text": "Deeper",
                                    "choices": [
                                        {
                                            "label": "Take",
                                            "goes_to": {
                                                "outcome": {
                                                    "entries": [
                                                        {
                                                            "label": f"Prize {n}",
                                                            "items": [{"item": item}],
                                                        },
                                                        {"label": "Hidden", "shown": False},
                                                    ]
                                                }
                                            },
                                        }
                                    ],
                                }
                            },
                        },
                        {
                            "label": "Tag way",
                            "gate": {"tag": tag},
                            "goes_to": {"outcome": {"entries": [{"label": f"Tagged {n}"}]}},
                        },
                        {
                            "label": "Strong way",
                            "gate": {"ability": "strength", "min": 10},
                            "goes_to": {"outcome": {"entries": [{"label": f"Strong {n}"}]}},
                        },
                    ],
                },
            )
        actions.append(action)
    return actions


@pytest.fixture
def tag(club):
    return ItemTag.objects.create(club=club, name="light")


@pytest.fixture
def held(character, item, tag):
    item.tags.add(tag)
    record(character, "award", [Line(item=item, quantity=1)])


def count_for(club, player, login, character):
    url = reverse("downtime:play", args=[club.slug])
    return measure(login(player), url)[0]


def test_query_count_does_not_grow_with_actions(
    club, player, character, login, item, tag, held, make_adventure
):
    character.strength = 14
    character.save()
    make_actions(club, make_adventure, item, tag, 2)
    small = count_for(club, player, login, character)
    make_actions(club, make_adventure, item, tag, 8)
    assert count_for(club, player, login, character) == small


def test_game_master_page_loads_no_choices(club, make_adventure, item, tag, game_master, login):
    make_actions(club, make_adventure, item, tag, 4)
    page = login(game_master).get(reverse("downtime:play", args=[club.slug]))
    assert page.status_code == 200
    assert len(page.context["cards"]) == 4


def test_cards_list_plain_actions_before_adventures(
    club, player, character, login, item, tag, held, make_adventure
):
    make_actions(club, make_adventure, item, tag, 4)
    page = login(player).get(reverse("downtime:play", args=[club.slug]))
    flags = [card["is_adventure"] for card in page.context["cards"]]
    assert flags == [False, False, True, True]
    names = [card["action"].name for card in page.context["cards"]]
    assert names == ["Job 01", "Job 03", "Job 00", "Job 02"]


def test_awards_with_tree_match_awards_without(club, character, item, tag, held, make_adventure):
    character.strength = 14
    character.save()
    actions = make_actions(club, make_adventure, item, tag, 4)
    adventures = actions[::2]
    holdings = item_quantities(character)
    tree = load_trees(adventures, load_entries(adventures))
    tags = held_tag_ids(holdings)
    for action in adventures:
        expected = action_awards(action, character, holdings=holdings)
        got = action_awards(action, character, holdings=holdings, tree=tree, held_tag_ids=tags)
        assert got == expected
        assert len(got.names) == 3
        assert got.secret_count == 1


def test_tag_gate_with_held_tag_ids_matches_query(character, action, item, tag, make_adventure):
    root = make_adventure(
        action,
        {
            "text": "x",
            "choices": [{"label": "Go", "gate": {"tag": tag}, "goes_to": {"outcome": {}}}],
        },
    )
    choice = root.choices.get()
    record(character, "award", [Line(item=item, quantity=1)])
    holdings = item_quantities(character)
    assert gate_state(character, choice, holdings, held_tag_ids=held_tag_ids(holdings)) == (
        gate_state(character, choice, holdings)
    )
    item.tags.add(tag)
    assert gate_state(character, choice, holdings, held_tag_ids=held_tag_ids(holdings)) == (
        gate_state(character, choice, holdings)
    )
    assert gate_state(character, choice, holdings, held_tag_ids=held_tag_ids(holdings)).state == (
        "open"
    )
