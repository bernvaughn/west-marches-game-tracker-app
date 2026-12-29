import pytest
from django.urls import reverse

from downtime import models, services
from items.models import ItemTag
from ledger.models import LedgerEntry
from ledger.services import Line, record
from player_characters.models import SelectedCharacter

pytestmark = [pytest.mark.django_db, pytest.mark.story("D15")]


@pytest.fixture
def action(club):
    return models.DowntimeAction.objects.create(club=club, name="Watchtower", cost=1)


@pytest.fixture
def client(login, player, character):
    SelectedCharacter.objects.create(membership=character.owner, character=character)
    return login(player)


def play(client, club, action, character, tree, *, gate_setup=None):
    root = tree(action)
    services.award(character, 1)
    client.post(reverse("downtime:adventure_start", args=[club.slug, action.pk]), data={})
    run = models.AdventureRun.objects.get(character=character, action=action)
    url = reverse("downtime:adventure_continue", args=[club.slug, run.pk])
    return root, run, url


def entries_tree(make_adventure, entries, gate=None):
    def build(action):
        return make_adventure(
            action,
            {
                "text": "Enter",
                "choices": [
                    {
                        "label": "Go",
                        "gate": gate,
                        "goes_to": {"outcome": {"entries": entries}},
                    }
                ],
            },
        )

    return build


def finish(client, club, action, character, make_adventure, entries, gate=None):
    root, run, url = play(
        client, club, action, character, entries_tree(make_adventure, entries, gate)
    )
    choice = root.choices.get()
    response = client.post(url, data={"choice_id": choice.pk})
    run.refresh_from_db()
    return run, choice, url, response


@pytest.mark.story("U2362")
def test_chalkboard_announces_the_reward_once(
    client, club, action, character, item, make_adventure
):
    from bs4 import BeautifulSoup

    entries = [{"label": "Supplies", "weight": 1, "items": [{"item": item, "quantity": 1}]}]
    _, _, _, response = finish(client, club, action, character, make_adventure, entries)
    page = BeautifulSoup(client.get(response["Location"]).content, "html.parser")
    result = page.select_one("#downtime-result.wm-chalkboard .wm-chalk-modal [data-wheel-result]")
    assert result["aria-live"] == "polite"
    assert result.select_one("[data-wm-live]") is None
    assert result.get_text().count("You earned:") == 1
    assert "1 x Rope" in result.get_text()
    assert "Spent: 1 downtime point" in result.get_text()
    assert "Your path" in result.get_text()
    assert "Enter – Go" in result.get_text()


def test_earned_and_used_lines(client, club, action, character, item, make_adventure):
    record(character, "award", [Line(item=item, quantity=1)])
    entries = [
        {"label": "Pelts", "weight": 1, "coins": 5, "items": [{"item": item, "quantity": 2}]}
    ]
    run, _, _, response = finish(
        client, club, action, character, make_adventure, entries, {"item_id": item.pk}
    )
    page = client.get(response["Location"]).content.decode()
    assert "You earned:" in page
    assert "2 x" in page
    assert "Used, not spent: Rope" in page
    assert "Spent: 1 downtime point. Nothing else was used up." in page


def test_nothing_earned_and_no_gate(client, club, action, character, make_adventure):
    _, _, _, response = finish(
        client, club, action, character, make_adventure, [{"label": "Dust", "weight": 1}]
    )
    page = client.get(response["Location"]).content.decode()
    assert "You earned nothing this time." in page
    assert "Used, not spent" not in page
    assert "Spent: 1 downtime point." in page


def test_tag_gate_is_listed(client, club, action, character, item, make_adventure):
    tag = ItemTag.objects.create(club=club, name="metal")
    item.tags.add(tag)
    record(character, "award", [Line(item=item, quantity=1)])
    _, _, _, response = finish(
        client,
        club,
        action,
        character,
        make_adventure,
        [{"label": "Dust", "weight": 1}],
        {"tag": tag},
    )
    page = client.get(response["Location"]).content.decode()
    assert "Used, not spent: a metal item" in page


def test_wheel_lands_on_awarded_entry(client, club, action, character, make_adventure):
    entries = [{"label": "A", "weight": 1, "coins": 1}, {"label": "B", "weight": 1, "coins": 2}]
    run, _, _, response = finish(client, club, action, character, make_adventure, entries)
    assert "spin=1" in response["Location"]
    page = client.get(response["Location"]).content.decode()
    result = run.result
    labels = list(result.entry.action.entries.order_by("order").values_list("pk", flat=True))
    assert "data-downtime-wheel" in page
    assert "downtime_wheel.js" in page
    assert f'data-chosen="{labels.index(result.entry_id)}"' in page
    assert 'data-slice-count="2"' in page


def test_reload_and_resubmit_award_once(client, club, action, character, item, make_adventure):
    entries = [{"label": "Pelts", "weight": 1, "coins": 5}]
    record(character, "award", [Line(item=item, quantity=1)])
    run, choice, url, response = finish(
        client, club, action, character, make_adventure, entries, {"item_id": item.pk}
    )
    balance = services.balance(character)
    ledger = LedgerEntry.objects.count()
    client.get(response["Location"])
    client.get(response["Location"])
    client.post(url, data={"choice_id": choice.pk})
    assert models.DowntimeResult.objects.count() == 1
    assert LedgerEntry.objects.count() == ledger
    assert services.balance(character) == balance


def test_no_js_page_shows_result_even_for_secret_entry(
    client, club, action, character, make_adventure
):
    entries = [{"label": "Hidden gem", "weight": 1, "coins": 5, "shown": False}]
    _, _, _, response = finish(client, club, action, character, make_adventure, entries)
    page = client.get(response["Location"]).content.decode()
    assert "Hidden gem" in page
    assert "You earned:" in page
    assert "See what it landed on" not in page


def test_path_recap_markup_unchanged(client, club, action, character, make_adventure):
    _, _, _, response = finish(
        client, club, action, character, make_adventure, [{"label": "Dust", "weight": 1}]
    )
    page = client.get(response["Location"]).content.decode()
    assert '<h3 class="h6">Your path</h3>\n    <ol class="wm-path">' in page
    assert "Enter – Go" in page


def test_result_without_spin_has_no_wheel(client, club, action, character, make_adventure):
    _, _, _, response = finish(
        client, club, action, character, make_adventure, [{"label": "Dust", "weight": 1}]
    )
    page = client.get(response["Location"].split("?")[0]).content.decode()
    assert "data-downtime-wheel" not in page
    assert "downtime_wheel.js" not in page
