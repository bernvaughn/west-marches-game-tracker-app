import pytest
from django.db import transaction
from django.utils import timezone

from downtime import models, services
from player_characters.models import Character
from player_characters.life import LifeError


@pytest.mark.django_db
class AdventureRunTests:
    @classmethod
    def setup_class(cls):
        # Create a character and fund them
        cls.character = Character.objects.create_user(username="tester", password="test")
        services.award(cls.character, 10)

    def test_start_run_charges_points_and_creates_run(self):
        # Create an action with cost and an adventure tree
        action = models.DowntimeAction.objects.create(
            club=cls.character.club,
            name="Test Adventure",
            cost=3,
            is_adventure=True,
        )
        # Create root prompt
        root_prompt = models.AdventurePrompt.objects.create(
            action=action, text="Start", is_root=True
        )
        # Create a choice leading to an outcome
        outcome = models.AdventureOutcome.objects.create(action=action)
        choice = models.AdventureChoice.objects.create(
            prompt=root_prompt,
            label="Choose",
            order=0,
            next_prompt=None,
            outcome=outcome,
            gate_kind="",
        )
        # Create outcome entry
        models.DowntimeEntry.objects.create(
            action=action,
            outcome=outcome,
            label="Reward",
            weight=10,
            coins=5,
        )

        # Start the run
        run = services.start_run(cls.character, action, cls.character.user)

        # Verify run was created
        assert run.character == cls.character
        assert run.action == action
        assert run.current_prompt == root_prompt
        assert run.result is None

        # Verify spend entry was created
        spend_entry = models.DowntimePointEntry.objects.get(
            character=cls.character, kind=models.DowntimePointEntry.Kind.SPEND
        )
        assert spend_entry.delta == -3
        assert spend_entry.note.startswith("Test Adventure:")

        # Verify balance decreased
        assert services.balance(cls.character) == 7

    def test_choose_successful_path_with_weights(self):
        # Setup
        action = models.DowntimeAction.objects.create(
            club=cls.character.club,
            name="Weighted Adventure",
            cost=1,
            is_adventure=True,
        )
        # Root prompt
        root_prompt = models.AdventurePrompt.objects.create(
            action=action, text="Start", is_root=True
        )
        # First choice
        outcome1 = models.AdventureOutcome.objects.create(action=action)
        choice1 = models.AdventureChoice.objects.create(
            prompt=root_prompt,
            label="First",
            order=0,
            next_prompt=None,
            outcome=outcome1,
            gate_kind="",
        )
        # Outcome entries
        models.DowntimeEntry.objects.create(
            action=action,
            outcome=outcome1,
            label="A",
            weight=70,
            coins=10,
        )
        models.DowntimeEntry.objects.create(
            action=action,
            outcome=outcome1,
            label="B",
            weight=30,
            coins=0,
        )

        # Run start
        run = services.start_run(cls.character, action, cls.character.user)

        # Choose first option
        result = services.choose(
            cls.character, run.id, root_prompt.id, choice1.id, cls.character.user
        )

        # Verify result
        assert result.entry.label == "A"
        assert result.path == [
            {"prompt_text": "Start", "choice_label": "First"}
        ]
        assert result.ledger_entry is not None
        assert "Downtime: Weighted Adventure - A" in result.ledger_entry.note

        # Verify balance decreased by cost
        assert services.balance(cls.character) == 6

        # Verify spend entry
        spend_entry = models.DowntimePointEntry.objects.get(
            character=cls.character, kind=models.DowntimePointEntry.Kind.SPEND
        )
        assert spend_entry.delta == -1