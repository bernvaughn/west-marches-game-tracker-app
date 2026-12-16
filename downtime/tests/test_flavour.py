"""Tests for downtime flavour lines and the stored roll."""

import pytest
from django.template.loader import render_to_string
from django.urls import reverse

from accounts.models import Club
from downtime import services
from downtime.adventure.tree import save_tree, tree_to_dict, validate_tree
from downtime.flavour import BUILT_IN_LINES, builtin_line
from downtime.models import DowntimeAction, DowntimeEntry

pytestmark = [pytest.mark.django_db, pytest.mark.story("U525")]


class PickRng:
    """Always picks the entry at a fixed index, so the spin is not random."""

    def __init__(self, index):
        self.index = index

    def choices(self, population, weights=None, k=1):
        return [population[self.index]]


def _render(result):
    return render_to_string(
        "downtime/play/_result_body.html",
        {"result": result, "entry": result.entry, "items": [], "balance": 2},
    )


def _spend(character, index):
    services.award(character, 3)
    return services.spend(character, character_action(character), None, PickRng(index))


def character_action(character):
    return DowntimeAction.objects.get(club=character.club)


def test_defaults(entries):
    assert entries[0].flavour == ""
    assert entries[0].results.count() == 0


def test_new_result_roll_is_none(character, action, entries):
    services.award(character, 3)
    assert services.spend(character, action, None, PickRng(0)).roll is None


def test_flavour_shown_after_earned_line(character, action, entries):
    entries[0].flavour = "It smells wonderful."
    entries[0].save()
    html = _render(_spend(character, 0))
    assert "<em>It smells wonderful.</em>" in html
    assert html.index("You earned:") < html.index("It smells wonderful.")


def test_earning_entry_without_flavour_has_no_builtin_line(character, action, entries):
    html = _render(_spend(character, 0))
    assert not any(line in html for line in BUILT_IN_LINES)


def test_empty_entry_gets_stable_builtin_line(login, club, player, character, action, entries):
    result = _spend(character, 1)
    assert builtin_line(7) == builtin_line(7)
    assert builtin_line(result.pk) in BUILT_IN_LINES
    assert f"<em>{builtin_line(result.pk)}</em>".replace("'", "&#x27;") in _render(result)
    client = login(player)
    url = reverse("downtime:result", args=[club.slug, result.pk])
    first = client.get(url).content
    assert builtin_line(result.pk).replace("'", "&#x27;").encode() in client.get(url).content
    assert builtin_line(result.pk).replace("'", "&#x27;").encode() in first


def test_empty_entry_with_flavour_shows_flavour_only(character, action, entries):
    entries[1].flavour = "The wind howls."
    entries[1].save()
    html = _render(_spend(character, 1))
    assert "<em>The wind howls.</em>" in html
    assert not any(line.replace("'", "&#x27;") in html for line in BUILT_IN_LINES)


def _payload(**entry):
    ending = {"label": "End", "goes_to": {"outcome": {"entries": [{"label": "Prize", **entry}]}}}
    return {"prompts": [{"key": "root", "text": "Go?", "is_root": True, "choices": [ending]}]}


def _saved_entry(action):
    return DowntimeEntry.objects.get(action=action)


def _dict_entry(action):
    tree = tree_to_dict(action)
    return tree["prompts"][0]["choices"][0]["goes_to"]["outcome"]["entries"][0]


def test_tree_round_trips_flavour():
    action = DowntimeAction.objects.create(club=Club.objects.create(name="C"), name="A", cost=1)
    save_tree(action, _payload(flavour="Nice."))
    assert _saved_entry(action).flavour == "Nice."
    assert _dict_entry(action)["flavour"] == "Nice."


def test_tree_without_flavour_has_no_key_and_resave_clears():
    action = DowntimeAction.objects.create(club=Club.objects.create(name="C"), name="A", cost=1)
    save_tree(action, _payload())
    assert _saved_entry(action).flavour == ""
    assert "flavour" not in _dict_entry(action)
    save_tree(action, _payload(flavour="Hi"))
    tree = tree_to_dict(action)
    del tree["prompts"][0]["choices"][0]["goes_to"]["outcome"]["entries"][0]["flavour"]
    save_tree(action, tree)
    assert _saved_entry(action).flavour == ""
    assert "flavour" not in _dict_entry(action)


def test_validation_of_flavour_length_and_type():
    action = DowntimeAction.objects.create(club=Club.objects.create(name="C"), name="A", cost=1)
    assert validate_tree(action, _payload(flavour="x" * 200)) == []
    assert any("flavour" in p for p in validate_tree(action, _payload(flavour="x" * 201)))
    assert any("flavour" in p for p in validate_tree(action, _payload(flavour=5)))


def test_admin_shows_and_searches_flavour(site_admin, login, entries):
    entries[0].flavour = "Zesty crumbs"
    entries[0].save()
    client = login(site_admin)
    change = client.get(reverse("admin:downtime_downtimeentry_change", args=[entries[0].pk]))
    assert 'name="flavour"' in change.content.decode()
    found = client.get(reverse("admin:downtime_downtimeentry_changelist"), {"q": "Zesty"})
    assert "Bread" in found.content.decode()
