import pytest

from accounts.models import Club, Membership, User
from downtime import models, services
from player_characters.models import Character


@pytest.mark.django_db
def test_start_run_charges_points_and_creates_run():
    club = Club.objects.create(name="Test Club")
    user = User.objects.create_user(
        email="tester@example.com", password="test", display_name="Tester"
    )
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, owner=membership, name="Tester")
    services.award(character, 10)

    action = models.DowntimeAction.objects.create(
        club=club,
        name="Test Adventure",
        cost=3,
    )
    root_prompt = models.AdventurePrompt.objects.create(action=action, text="Start", is_root=True)
    outcome = models.AdventureOutcome.objects.create(action=action)
    models.AdventureChoice.objects.create(
        prompt=root_prompt,
        label="Choose",
        order=0,
        next_prompt=None,
        outcome=outcome,
        gate_kind="",
    )
    models.DowntimeEntry.objects.create(
        action=action,
        outcome=outcome,
        label="Reward",
        weight=10,
        coins=5,
    )

    run = services.start_run(character, action, user)

    assert run.character == character
    assert run.action == action
    assert run.current_prompt == root_prompt
    assert run.result is None

    spend_entry = models.DowntimePointEntry.objects.get(
        character=character, kind=models.DowntimePointEntry.Kind.SPEND
    )
    assert spend_entry.delta == -3
    assert spend_entry.note.startswith("Test Adventure:")
    assert spend_entry.source == f"downtime_adventure_run:{action.pk}"

    assert services.balance(character) == 7


@pytest.mark.django_db
def test_choose_successful_path_with_weights():
    club = Club.objects.create(name="Test Club")
    user = User.objects.create_user(
        email="tester@example.com", password="test", display_name="Tester"
    )
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, owner=membership, name="Tester")
    services.award(character, 10)

    action = models.DowntimeAction.objects.create(
        club=club,
        name="Weighted Adventure",
        cost=1,
    )
    root_prompt = models.AdventurePrompt.objects.create(action=action, text="Start", is_root=True)
    outcome = models.AdventureOutcome.objects.create(action=action)
    choice = models.AdventureChoice.objects.create(
        prompt=root_prompt,
        label="First",
        order=0,
        next_prompt=None,
        outcome=outcome,
        gate_kind="",
    )
    models.DowntimeEntry.objects.create(
        action=action,
        outcome=outcome,
        label="A",
        weight=100,
        coins=10,
    )

    run = services.start_run(character, action, user)
    result = services.choose(character, run.id, root_prompt.id, choice.id, user)

    assert result.path == [{"prompt_text": "Start", "choice_label": "First"}]
    assert result.ledger_entry is not None
    assert "Downtime: Weighted Adventure -" in result.ledger_entry.note

    assert services.balance(character) == 9

    spend_entry = models.DowntimePointEntry.objects.get(
        character=character, kind=models.DowntimePointEntry.Kind.SPEND
    )
    assert spend_entry.delta == -1
