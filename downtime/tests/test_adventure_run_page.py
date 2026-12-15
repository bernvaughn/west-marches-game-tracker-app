import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.models import Club, Membership
from downtime import models
from downtime.tests.factories import make_adventure
from items.models import Item, ItemTag
from player_characters.models import Character, SelectedCharacter

pytestmark = pytest.mark.django_db


@pytest.fixture
def club():
    return Club.objects.create(name="Test Club", slug="test-club")


@pytest.fixture
def character(club):
    user = get_user_model().objects.create_user("p@example.com", password="pw", display_name="P")
    membership = Membership.objects.create(user=user, club=club)
    char = Character.objects.create(name="Hero", club=club, owner=membership)
    SelectedCharacter.objects.create(membership=membership, character=char)
    return char


@pytest.fixture
def action(club):
    return models.DowntimeAction.objects.create(club=club, name="Hunt", cost=1)


@pytest.fixture
def page(client, club, character, action):
    client.login(username="p@example.com", password="pw")

    def build(tree):
        root = make_adventure(action, tree)
        run = models.AdventureRun.objects.create(
            character=character, action=action, current_prompt=root
        )
        response = client.get(reverse("downtime:adventure_continue", args=[club.slug, run.pk]))
        assert response.status_code == 200
        return run, response.content.decode()

    return build


def outcome(*entries):
    return {"outcome": {"entries": list(entries)}}


def li_for(html, choice):
    marker = f'data-choice-id="{choice.id}"'
    start = html.index(marker)
    end = html.find("</li>", start)
    return html[start:end]


@pytest.mark.story("D19")
def test_sibling_choices_show_different_awards(page):
    run, html = page(
        {
            "text": "Fork",
            "choices": [
                {"label": "Left", "goes_to": outcome({"label": "Wolf pelts", "weight": 1})},
                {"label": "Right", "goes_to": outcome({"label": "Old coin", "weight": 1})},
            ],
        }
    )
    left, right = run.current_prompt.choices.order_by("order")
    assert "Wolf pelts" in li_for(html, left)
    assert "Old coin" not in li_for(html, left)
    assert "Old coin" in li_for(html, right)
    assert "Wolf pelts" not in li_for(html, right)


@pytest.mark.story("D19")
def test_locked_choice_shows_lock_text_and_awards(page, club):
    key = Item.objects.create(club=club, name="Brass key")
    run, html = page(
        {
            "text": "Door",
            "choices": [
                {
                    "label": "Unlock it",
                    "gate": {"item_id": key.id},
                    "goes_to": outcome({"label": "Vault gold", "weight": 1}),
                },
            ],
        }
    )
    (choice,) = run.current_prompt.choices.all()
    block = li_for(html, choice)
    assert "Needs:" in block
    assert "Unlock it" in block
    assert "Vault gold" in block
    assert "choose-btn" not in block


@pytest.mark.story("D19")
def test_secret_only_choice_shows_count_and_no_label(page):
    _, html = page(
        {
            "text": "Fork",
            "choices": [
                {
                    "label": "Dig",
                    "goes_to": outcome(
                        {"label": "Secret crown", "weight": 1, "shown": False},
                        {"label": "Secret ring", "weight": 1, "shown": False},
                    ),
                },
            ],
        }
    )
    assert "+ 2 other potential items" in html
    assert "Secret crown" not in html
    assert "Secret ring" not in html


@pytest.mark.story("D16")
def test_hidden_choice_absent_from_source(page, character):
    character.strength = 5
    character.save()
    _, html = page(
        {
            "text": "Fork",
            "choices": [
                {"label": "Open way", "goes_to": outcome({"label": "Plain prize", "weight": 1})},
                {
                    "label": "Lift the gate",
                    "gate": {"ability": "strength", "min": 20},
                    "goes_to": outcome({"label": "Hidden prize", "weight": 1}),
                },
            ],
        }
    )
    assert "Open way" in html
    assert "Lift the gate" not in html
    assert "Hidden prize" not in html
    assert "Hidden" not in html


@pytest.mark.story("D17")
def test_earlier_picks_listed(client, club, character, action):
    client.login(username="p@example.com", password="pw")
    root = make_adventure(
        action,
        {
            "text": "First prompt",
            "choices": [
                {
                    "label": "Go on",
                    "goes_to": {
                        "prompt": {
                            "text": "Second prompt",
                            "choices": [
                                {"label": "End", "goes_to": outcome({"label": "x", "weight": 1})}
                            ],
                        }
                    },
                }
            ],
        },
    )
    choice = root.choices.get()
    run = models.AdventureRun.objects.create(
        character=character, action=action, current_prompt=choice.next_prompt
    )
    models.AdventureRunStep.objects.create(
        run=run,
        prompt=root,
        choice=choice,
        order=0,
        prompt_text="First prompt",
        choice_label="Go on",
    )
    html = client.get(
        reverse("downtime:adventure_continue", args=[club.slug, run.pk])
    ).content.decode()
    assert "Your choices so far" in html
    assert "First prompt" in html
    assert "Go on" in html
    assert "Second prompt" in html


@pytest.mark.story("D16")
def test_item_gate_label_has_one_needs(page, club):
    key = Item.objects.create(club=club, name="Brass key")
    run, html = page(
        {
            "text": "Door",
            "choices": [{"label": "Unlock", "gate": {"item_id": key.id}, "goes_to": outcome()}],
        }
    )
    (choice,) = run.current_prompt.choices.all()
    block = li_for(html, choice)
    assert block.count("Needs: Brass key") == 1
    assert "Needs: Needs" not in html
    assert "lock-fill" in block
    assert "<button" not in block


@pytest.mark.story("D16")
def test_tag_gate_label_has_no_double_needs(page, club):
    tag = ItemTag.objects.create(club=club, name="Climbing")
    run, html = page(
        {
            "text": "Door",
            "choices": [{"label": "Unlock", "gate": {"tag": tag}, "goes_to": outcome()}],
        }
    )
    (choice,) = run.current_prompt.choices.all()
    block = li_for(html, choice)
    assert "Needs an item tagged Climbing" in block
    assert "Needs: Needs" not in html


@pytest.mark.story("D16")
def test_open_choice_is_submit_button_with_arrow(page):
    run, html = page({"text": "Fork", "choices": [{"label": "Go left", "goes_to": outcome()}]})
    (choice,) = run.current_prompt.choices.all()
    block = li_for(html, choice)
    assert "<button" in block
    assert "arrow-right-circle-fill" in block


@pytest.mark.story("D15")
def test_prompt_then_rule_then_choices_inside_post_form(page, club):
    run, html = page(
        {"text": "Zorp the gate", "choices": [{"label": "Go left", "goes_to": outcome()}]}
    )
    assert (
        html.index("Zorp the gate")
        < html.index("wm-adventure-rule")
        < html.index("data-choice-id=")
    )
    form_start = html.index('<form method="post" action="/', html.index("wm-adventure-rule"))
    assert html.index("data-choice-id=") > form_start
    assert reverse("downtime:adventure_continue", args=[club.slug, run.pk]) in html
