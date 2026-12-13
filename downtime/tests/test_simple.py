import pytest
from django.utils import timezone

from downtime import models, services
from player_characters.models import Character
from accounts.models import Club, Membership, User


@pytest.mark.django_db
def test_simple():
    # Create a club
    club = Club.objects.create(name="Test Club")
    
    # Create a user and membership for the character
    user = User.objects.create_user(email="test@example.com", password="test", display_name="Test")
    membership = Membership.objects.create(user=user, club=club)
    
    # Create a character
    character = Character.objects.create(club=club, owner=membership, name="test")
    
    # Create an action
    action = models.DowntimeAction.objects.create(
        club=club,
        name="Test Action",
        cost=1,
    )
    # Create a root prompt to make it an adventure
    root_prompt = models.AdventurePrompt.objects.create(
        action=action, text="Start", is_root=True
    )
    # Create an outcome
    outcome = models.AdventureOutcome.objects.create(action=action)
    # Create a choice
    choice = models.AdventureChoice.objects.create(
        prompt=root_prompt,
        label="Pick",
        outcome=outcome,
        gate_kind="",
    )
    # Create an entry
    models.DowntimeEntry.objects.create(
        action=action,
        outcome=outcome,
        label="Reward",
        weight=1,
        coins=1,
    )
    
    # Fund character
    services.award(character, 5)
    
    # Start run
    run = services.start_run(character, action, user)
    
    # Check that run was created
    assert run.character == character
    assert run.action == action
    assert run.current_prompt == root_prompt
    
    # Check that spend entry was created
    spend_entry = models.DowntimePointEntry.objects.get(
        character=character, kind=models.DowntimePointEntry.Kind.SPEND
    )
    assert spend_entry.delta == -1
    assert spend_entry.note.startswith("Test Action:")
    
    # Check balance
    assert services.balance(character) == 4