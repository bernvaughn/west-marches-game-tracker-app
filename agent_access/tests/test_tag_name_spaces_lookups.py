"""U497: previews, item search and adventure gates match tag names with underscores or spaces."""

import pytest

from agent_access.previews import _example_bases
from downtime.adventure.builder_forms import ChoiceForm
from downtime.adventure.tree import save_tree, tree_to_dict, validate_tree
from downtime.models import DowntimeAction
from items.models import Item, ItemTag, normalize_tag_name
from items.picker import search_items as picker_search

pytestmark = [pytest.mark.story("U497"), pytest.mark.django_db]

PAIRS = [("giant_slayer", "giant slayer"), ("giant slayer", "giant_slayer")]


@pytest.fixture
def sword(club):
    return Item.objects.create(club=club, name="Longsword")


def _tagged(club, sword, stored):
    tag = ItemTag.objects.create(club=club, name=stored)
    sword.tags.add(tag)
    return tag


@pytest.mark.parametrize(("stored", "asked"), PAIRS)
def test_preview_bases(club, sword, stored, asked):
    _tagged(club, sword, stored)
    for rule in ("require_all", "require_any"):
        assert list(_example_bases(club, {rule: [asked]})) == [sword]
    assert list(_example_bases(club, {"require_none": [asked]})) == []


@pytest.mark.parametrize(("stored", "asked"), PAIRS)
def test_mcp_search_items(call, gm_connection, club, sword, stored, asked):
    _tagged(club, sword, stored)
    err, res = call(gm_connection[1], "search_items", query=asked)
    assert not err
    assert [r["name"] for r in res["structuredContent"]["items"]] == ["Longsword"]


@pytest.mark.parametrize(("stored", "asked"), PAIRS)
def test_picker_search(club, sword, stored, asked):
    _tagged(club, sword, stored)
    assert [i.pk for i in picker_search(club, None, asked)] == [sword.pk]


def _payload(tag):
    return {
        "prompts": [
            {
                "key": "root",
                "text": "A door.",
                "is_root": True,
                "choices": [
                    {"label": "Leave", "goes_to": {"outcome": {"entries": [{"label": "Nothing"}]}}},
                    {
                        "label": "Open",
                        "goes_to": {"outcome": {"entries": [{"label": "Prize"}]}},
                        "gate": {"tag": tag},
                    },
                ],
            }
        ],
    }


@pytest.mark.parametrize(("stored", "asked"), PAIRS)
def test_tree_validate_and_apply(club, stored, asked):
    tag = ItemTag.objects.create(club=club, name=stored)
    assert validate_tree(club, _payload(asked)) == []
    action = DowntimeAction.objects.create(club=club, name="Adv", cost=1)
    save_tree(action, _payload(asked))
    assert ItemTag.objects.filter(club=club, pk=tag.pk).exists()
    # Saving normalises underscores to spaces, so the gate carries the spaced name.
    assert tree_to_dict(action)["prompts"][0]["choices"][1]["gate"] == {
        "tag": normalize_tag_name(stored)
    }


@pytest.mark.parametrize(("stored", "asked"), PAIRS)
def test_builder_form(club, stored, asked):
    ItemTag.objects.create(club=club, name=stored, retired=True)
    form = ChoiceForm(
        None, club=club, may_add_prompt=False, choice={"gate": {"tag": asked}, "label": "x"}
    )
    stored_norm = normalize_tag_name(stored)
    assert (stored_norm, f"{stored_norm} (retired)") in form.fields["tag"].choices
    assert form.initial["tag"] == stored_norm
