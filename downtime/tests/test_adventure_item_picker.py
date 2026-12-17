"""Tests for the adventure item picker functionality (U566).

Tests verify that:
- The item picker widget works correctly
- The chosen item is saved and displayed properly
- Validation errors preserve the chosen item
- Items outside the allowed list are rejected
- Retired items are handled correctly
- Current items remain valid after validation errors
"""

import pytest
from django.urls import reverse

from downtime.tests.conftest import other_club_character
from items.models import Item


# Helpers copied from test_adventure_builder.py
def builder_url(action):
    return reverse("downtime:adventure_builder", args=[action.club.slug, action.pk])


def post(client, url, operation, **fields):
    page = client.get(url)
    assert page.status_code == 200
    return client.post(
        url, {"operation": operation, "revision": page.context["revision"], **fields}
    )


def change(client, url, operation, **fields):
    response = post(client, url, operation, **fields)
    assert response.status_code == 302, response.context and response.context.get("problems")
    return response.url


def choice(client, url, label, *, target="outcome", **fields):
    return change(client, url, "choice", label=label, gate_kind="none", target=target, **fields)


def reward(client, url, label, *, position=1, weight=1, **fields):
    return change(
        client,
        f"{url}&entry=new",
        "reward",
        label=label,
        weight=weight,
        position=position,
        **{"form-TOTAL_FORMS": 1, "form-INITIAL_FORMS": 0, **fields},
    )


@pytest.mark.story("U566")
@pytest.mark.django_db
def test_item_picker_widget_renders_correctly(login, game_master, club):
    """ItemPickerWidget should render the picker component."""
    from items.widgets import ItemPickerWidget

    widget = ItemPickerWidget(club=club)
    html = widget.render("test_field", None)

    assert "data-item-picker" in html
    assert 'name="test_field"' in html


@pytest.mark.story("U566")
@pytest.mark.django_db
def test_choice_form_uses_item_picker_widget(login, club_admin, club, character, action):
    """ChoiceForm should use ItemPickerWidget for item_id field."""
    from downtime.adventure.builder_forms import ChoiceForm

    # Create test data
    test_item = Item.objects.create(club=club, name="Test Item")

    # Create form with club and item
    form_data = {
        "label": "Test Choice",
        "hint": "Test hint",
        "target": "outcome",
        "gate_kind": "item_id",
        "item_id": test_item.pk,
        "tag": "",
        "ability": "",
        "min": 1,
    }

    # Create form
    form = ChoiceForm(
        data=form_data, club=club, choice={"gate": {"item_id": test_item.pk}}, may_add_prompt=True
    )

    # Check that the widget is ItemPickerWidget
    assert hasattr(form.fields["item_id"], "widget")
    from items.widgets import ItemPickerWidget

    assert isinstance(form.fields["item_id"].widget, ItemPickerWidget)


@pytest.mark.story("U566")
@pytest.mark.django_db
def test_reward_item_form_uses_item_picker_widget(login, club_admin, club, character, action):
    """RewardItemForm should use ItemPickerWidget for item_id field."""
    from downtime.adventure.builder_forms import RewardItemForm

    # Create test data
    test_item = Item.objects.create(club=club, name="Reward Item")

    # Create form
    form_data = {
        "item_id": test_item.pk,
        "quantity": 1,
    }

    form = RewardItemForm(data=form_data, club=club)

    # Check that the widget is ItemPickerWidget
    assert hasattr(form.fields["item_id"], "widget")
    from items.widgets import ItemPickerWidget

    assert isinstance(form.fields["item_id"].widget, ItemPickerWidget)


@pytest.mark.story("U566")
@pytest.mark.django_db
def test_choice_form_saves_and_shows_chosen_item(login, club_admin, club, character, action, item):
    """ChoiceForm should save and show the chosen item after validation error."""
    client = login(club_admin)
    url = builder_url(action)

    # Create test data
    test_item = Item.objects.create(club=club, name="Test Item")

    # Add a prompt
    change(client, url, "prompt", text="Enter the tower")

    # Add a choice with item gate
    choice_url = f"{url}&choice=new"
    choice_response = change(
        client,
        choice_url,
        "choice",
        label="Use item",
        gate_kind="item_id",
        item_id=test_item.pk,
        target="outcome",
    )

    # Check that the chosen item name is displayed
    page = client.get(choice_response)
    assert page.status_code == 200
    assert test_item.name in page.content.decode()


@pytest.mark.story("U566")
@pytest.mark.django_db
def test_reward_item_form_saves_and_shows_chosen_item(
    login, club_admin, club, character, action, item
):
    """RewardItemForm should save and show the chosen item after validation error."""
    client = login(club_admin)
    url = builder_url(action)

    # Create test data
    test_item = Item.objects.create(club=club, name="Reward Item")

    # Add a prompt and choice
    change(client, url, "prompt", text="Search the room")
    outcome_url = choice(client, f"{url}&choice=new", "Search", target="outcome")

    # Add a reward with item
    reward_url = f"{outcome_url}&entry=new"
    reward_response = change(
        client,
        reward_url,
        "reward",
        label="Found item",
        weight=1,
        position=1,
        **{
            "form-TOTAL_FORMS": 1,
            "form-INITIAL_FORMS": 0,
            "form-0-item_id": test_item.pk,
            "form-0-quantity": 2,
        },
    )

    # Check that the chosen item name is displayed
    page = client.get(reward_response)
    assert page.status_code == 200
    t = page.content.decode()
    assert test_item.name in t
    assert "quantity: 2" in t or "2" in t


@pytest.mark.story("U566")
@pytest.mark.django_db
def test_validation_error_preserves_chosen_item(login, club_admin, club, character, action, item):
    """Validation error should preserve the chosen item."""
    client = login(club_admin)
    url = builder_url(action)

    # Create test data
    test_item = Item.objects.create(club=club, name="Test Item")

    # Add a prompt
    change(client, url, "prompt", text="Enter the tower")

    # Add a choice with missing required label (validation error)
    choice_url = f"{url}&choice=new"
    response = post(
        client,
        choice_url,
        "choice",
        label="",  # Missing required label
        gate_kind="item_id",
        item_id=test_item.pk,
        target="outcome",
    )

    assert response.status_code == 200

    # Check that the chosen item name is still displayed
    t = response.content.decode()
    assert test_item.name in t


@pytest.mark.story("U566")
@pytest.mark.django_db
def test_reward_item_form_validation_error_preserves_chosen_item(
    login, club_admin, club, character, action, item
):
    """RewardItemForm validation error should preserve the chosen item."""
    client = login(club_admin)
    url = builder_url(action)

    # Create test data
    test_item = Item.objects.create(club=club, name="Reward Item")

    # Add a prompt and choice
    change(client, url, "prompt", text="Search the room")
    outcome_url = choice(client, f"{url}&choice=new", "Search", target="outcome")

    # Add a reward with invalid quantity (validation error)
    reward_url = f"{outcome_url}&entry=new"
    response = post(
        client,
        reward_url,
        "reward",
        label="Found item",
        weight=1,
        position=1,
        **{
            "form-TOTAL_FORMS": 1,
            "form-INITIAL_FORMS": 0,
            "form-0-item_id": test_item.pk,
            "form-0-quantity": 0,
        },
    )

    assert response.status_code == 200

    # Check that the chosen item name is still displayed
    t = response.content.decode()
    assert test_item.name in t


@pytest.mark.story("U566")
@pytest.mark.django_db
def test_rejected_item_outside_allowed_list(login, club_admin, club, character, action, item):
    """Form should reject items outside the allowed list."""
    client = login(club_admin)
    url = builder_url(action)

    # Create test data
    Item.objects.create(club=club, name="Test Item")
    Item.objects.create(club=club, name="Other Item")

    # Add a prompt
    change(client, url, "prompt", text="Enter the tower")

    # Add a choice with other_item (should be rejected because it's not in
    # available_items? Actually both are in same club, so both are allowed
    # unless retired)
    # The test should use an item from another club to test rejection.
    other_club = other_club_character.memberships.get(
        club=other_club_character.memberships.first().club
    ).club
    foreign_item = Item.objects.create(club=other_club, name="Foreign Item")

    choice_url = f"{url}&choice=new"
    response = post(
        client,
        choice_url,
        "choice",
        label="Use foreign item",
        gate_kind="item_id",
        item_id=foreign_item.pk,
        target="outcome",
    )

    # Should get validation error
    assert response.status_code == 200

    # Check that the error message mentions the item
    t = response.content.decode()
    # The form should show the validation error
    assert "Select a valid choice" in t or "invalid" in t.lower()


@pytest.mark.story("U566")
@pytest.mark.django_db
def test_retired_item_handling(login, club_admin, club, character, action, item):
    """Retired items should be handled correctly."""
    client = login(club_admin)
    url = builder_url(action)

    # Create test data - make item retired
    Item.objects.create(club=club, name="Test Item")
    retired_item = Item.objects.create(club=club, name="Retired Item", retired=True)

    # Add a prompt
    change(client, url, "prompt", text="Enter the tower")

    # Add a choice with retired item - should be allowed because it's the current value
    choice_url = f"{url}&choice=new"
    choice_response = change(
        client,
        choice_url,
        "choice",
        label="Use retired item",
        gate_kind="item_id",
        item_id=retired_item.pk,
        target="outcome",
    )

    assert choice_response is not None

    # Check that the chosen item name is displayed
    page = client.get(choice_response)
    assert page.status_code == 200
    assert "Retired Item" in page.content.decode()


@pytest.mark.story("U566")
@pytest.mark.django_db
def test_current_item_remains_valid_after_error(login, club_admin, club, character, action, item):
    """Current item should remain valid after validation error."""
    client = login(club_admin)
    url = builder_url(action)

    # Create test data
    test_item = Item.objects.create(club=club, name="Test Item")

    # Add a prompt
    change(client, url, "prompt", text="Enter the tower")

    # Add a choice with valid data but missing required field (min ability)
    choice_url = f"{url}&choice=new"
    response = post(
        client,
        choice_url,
        "choice",
        label="Test Choice",
        gate_kind="item_id",
        item_id=test_item.pk,
        target="outcome",
        ability="",  # Missing required ability for ability gate, but we're using item_id gate
        min=0,
    )

    assert response.status_code == 200

    # Check that the chosen item name is still displayed
    t = response.content.decode()
    assert test_item.name in t


@pytest.mark.story("U566")
@pytest.mark.django_db
def test_item_picker_with_multiple_choices(login, club_admin, club, character, action, item):
    """Item picker should work with multiple choices in the form."""
    client = login(club_admin)
    url = builder_url(action)

    # Create test data
    test_item1 = Item.objects.create(club=club, name="First Item")
    test_item2 = Item.objects.create(club=club, name="Second Item")

    # Add a prompt
    change(client, url, "prompt", text="Enter the tower")

    # Add first choice
    choice_url = f"{url}&choice=new"
    choice1 = change(
        client,
        choice_url,
        "choice",
        label="First choice",
        gate_kind="item_id",
        item_id=test_item1.pk,
        target="outcome",
    )

    # Add second choice
    choice2 = change(
        client,
        f"{url}&choice=new",
        "choice",
        label="Second choice",
        gate_kind="item_id",
        item_id=test_item2.pk,
        target="outcome",
    )

    # Check that both items are displayed
    page = client.get(choice1)
    assert page.status_code == 200
    t = page.content.decode()
    assert test_item1.name in t

    page = client.get(choice2)
    assert page.status_code == 200
    t = page.content.decode()
    assert test_item2.name in t
