import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership
from downtime import models, services
from player_characters.models import Character, SelectedCharacter

pytestmark = [pytest.mark.django_db, pytest.mark.story("A64")]


@pytest.fixture
def club():
    return Club.objects.create(name="Test Club", slug="test-club")


@pytest.fixture
def user():
    return get_user_model().objects.create_user(
        "testuser@example.com", password="testpass", display_name="Test User"
    )


@pytest.fixture
def membership(club, user):
    return Membership.objects.create(user=user, club=club)


@pytest.fixture
def character(club, membership):
    return Character.objects.create(name="Test Character", club=club, owner=membership)


@pytest.fixture
def selected_character(club, membership, character):
    """Select the character for the membership."""
    SelectedCharacter.objects.create(membership=membership, character=character)
    return character


@pytest.fixture
def action(club):
    return models.DowntimeAction.objects.create(
        club=club,
        name="Test Adventure",
        cost=1,
    )


@pytest.fixture
def root_prompt(action):
    return models.AdventurePrompt.objects.create(
        action=action,
        text="Enter the woods",
        order=0,
        is_root=True,
    )


@pytest.fixture
def choice(root_prompt, action):
    outcome = models.AdventureOutcome.objects.create(action=action)
    return models.AdventureChoice.objects.create(
        prompt=root_prompt,
        label="Choose",
        order=0,
        next_prompt=None,
        outcome=outcome,
        gate_kind="",
    )


@pytest.fixture
def entry(action, choice):
    return models.DowntimeEntry.objects.create(
        action=action,
        outcome=choice.outcome,
        label="Reward",
        weight=10,
        coins=5,
    )


@pytest.fixture
def client_logged_in(client, user):
    client.login(username="testuser@example.com", password="testpass")
    return client


def start_url(club_slug, action_pk):
    return reverse("downtime:adventure_start", args=[club_slug, action_pk])


def continue_url(club_slug, run_pk):
    return reverse("downtime:adventure_continue", args=[club_slug, run_pk])


def play_url(club_slug, run_pk=None):
    if run_pk:
        return reverse("downtime:adventure_continue", args=[club_slug, run_pk])
    return reverse("downtime:play", args=[club_slug])


class TestStartAdventureView:
    def test_get_confirmation_page(
        self,
        client_logged_in,
        club,
        character,
        selected_character,
        action,
        root_prompt,
        choice,
        entry,
    ):
        response = client_logged_in.get(start_url(club.slug, action.pk))
        assert response.status_code == 200
        content = response.content.decode()
        assert "Confirm point cost" in content
        assert str(action.cost) in content
        assert "Possible rewards" in content

    def test_get_unauthenticated(self, client, club, action):
        response = client.get(start_url(club.slug, action.pk))
        assert response.status_code == 302  # redirect to login

    def test_get_no_character(self, client, club, action, user):
        # Log in as user without character
        Membership.objects.create(user=user, club=club)
        client.force_login(user)
        response = client.get(start_url(club.slug, action.pk))
        assert response.status_code == 302  # redirect to play with error message

    def test_get_not_live(self, client_logged_in, club, character, selected_character, action):
        from unittest.mock import patch

        from django.utils import timezone as tz

        # Make action ended before the patched date
        action.end_date = tz.localdate() - timezone.timedelta(days=1)
        action.save()
        with patch(
            "django.utils.timezone.localdate",
            return_value=tz.localdate() + timezone.timedelta(days=1),
        ):
            response = client_logged_in.get(start_url(club.slug, action.pk))
            assert response.status_code == 302  # redirect with error message

    def test_get_insufficient_points(
        self,
        client_logged_in,
        club,
        character,
        selected_character,
        action,
        root_prompt,
        choice,
        entry,
    ):
        # Character has 0 points, action costs 1
        response = client_logged_in.get(start_url(club.slug, action.pk))
        # Should still show confirmation page (balance check happens on POST)
        assert response.status_code == 200

    def test_post_start_run(
        self,
        client_logged_in,
        club,
        character,
        selected_character,
        action,
        root_prompt,
        choice,
        entry,
    ):
        # Award points first
        services.award(character, 1)

        response = client_logged_in.post(start_url(club.slug, action.pk), data={}, follow=True)
        assert response.status_code == 200
        # Should redirect to the play page with the run
        run = models.AdventureRun.objects.filter(character=character, action=action).first()
        assert run is not None
        assert run.current_prompt is not None
        assert run.current_prompt.pk == root_prompt.pk

    def test_post_duplicate_run(
        self,
        client_logged_in,
        club,
        character,
        selected_character,
        action,
        root_prompt,
        choice,
        entry,
    ):
        services.award(character, 1)
        # Start first run
        client_logged_in.post(start_url(club.slug, action.pk), data={}, follow=True)
        # Try to start again - should redirect to existing run
        response = client_logged_in.get(start_url(club.slug, action.pk))
        assert response.status_code == 302
        run = models.AdventureRun.objects.filter(
            character=character, action=action, result_id=None
        ).first()
        assert response.url == play_url(club.slug, run.pk)


class TestContinueAdventureView:
    def test_get_shows_prompt_and_choices(
        self,
        client_logged_in,
        club,
        character,
        selected_character,
        action,
        root_prompt,
        choice,
        entry,
    ):
        services.award(character, 1)
        # Start a run
        client_logged_in.post(start_url(club.slug, action.pk), data={}, follow=True)
        run = models.AdventureRun.objects.filter(character=character, action=action).first()

        response = client_logged_in.get(continue_url(club.slug, run.pk))
        assert response.status_code == 200
        content = response.content.decode()
        assert "Current Prompt" in content
        assert "Choose" in content

    def test_post_valid_choice(
        self,
        client_logged_in,
        club,
        character,
        selected_character,
        action,
        root_prompt,
        choice,
        entry,
    ):
        services.award(character, 1)
        client_logged_in.post(start_url(club.slug, action.pk), data={}, follow=True)
        run = models.AdventureRun.objects.filter(character=character, action=action).first()

        response = client_logged_in.post(
            continue_url(club.slug, run.pk),
            data={"choice_id": choice.pk},
            follow=True,
        )
        assert response.status_code == 200
        # Run should be completed (choice leads to outcome, not next prompt)
        run.refresh_from_db()
        assert run.result_id is not None

    @pytest.mark.story("U990")
    def test_post_non_number_choice_id(
        self,
        client_logged_in,
        club,
        character,
        selected_character,
        action,
        root_prompt,
        choice,
        entry,
    ):
        services.award(character, 1)
        client_logged_in.post(start_url(club.slug, action.pk), data={}, follow=True)
        run = models.AdventureRun.objects.filter(character=character, action=action).first()

        response = client_logged_in.post(
            continue_url(club.slug, run.pk), data={"choice_id": "abc"}, follow=True
        )
        assert "That choice did not go through. Pick one of the choices again." in (
            response.content.decode()
        )

    def test_post_invalid_choice(
        self,
        client_logged_in,
        club,
        character,
        selected_character,
        action,
        root_prompt,
        choice,
        entry,
    ):
        services.award(character, 1)
        client_logged_in.post(start_url(club.slug, action.pk), data={}, follow=True)
        run = models.AdventureRun.objects.filter(character=character, action=action).first()

        response = client_logged_in.post(
            continue_url(club.slug, run.pk),
            data={"choice_id": 99999},
            follow=True,
        )
        assert response.status_code == 200
        assert "Choice not found" in response.content.decode()


class TestPlayViewNoCharacter:
    """Test the Downtime job board for members without a character."""

    @pytest.fixture
    def adventure_action(self, club):
        """Create an adventure action with a Strength-gated choice and visible award."""
        action = models.DowntimeAction.objects.create(
            club=club,
            name="Strength Test Adventure",
            cost=1,
        )
        root_prompt = models.AdventurePrompt.objects.create(
            action=action,
            text="Test your might",
            order=0,
            is_root=True,
        )
        # Create a Strength-gated choice (gate_min=10)
        outcome = models.AdventureOutcome.objects.create(action=action)
        models.AdventureChoice.objects.create(
            prompt=root_prompt,
            label="Force the door",
            order=0,
            next_prompt=None,
            outcome=outcome,
            gate_kind="ability",
            gate_ability="strength",
            gate_min=10,
        )
        # Visible award entry
        models.DowntimeEntry.objects.create(
            action=action,
            outcome=outcome,
            label="Ancient Sword",
            weight=10,
            coins=0,
        )
        return action

    @pytest.fixture
    def client_no_character(self, client, club, user):
        """Client logged in as a member without a character."""
        Membership.objects.create(user=user, club=club)
        client.force_login(user)
        return client

    @pytest.fixture
    def client_with_character(
        self, client_logged_in, club, character, selected_character, adventure_action
    ):
        """Client logged in as a member with a character that has high Strength."""
        # Give character enough Strength to pass the gate
        character.strength = 14
        character.save()
        # Award downtime points
        services.award(character, 1)
        return client_logged_in

    def test_play_full_page_no_character(self, client_no_character, club, adventure_action):
        """Full page GET returns 200 and shows the adventure card without awards or start links."""
        response = client_no_character.get(reverse("downtime:play", args=[club.slug]))
        assert response.status_code == 200
        content = response.content.decode()
        # Full page shows the alert
        assert "You need a character to spend downtime points." in content
        # Adventure card is present
        assert "Strength Test Adventure" in content
        # No awards summary (since no character)
        assert "Ancient Sword" not in content
        # No Start Adventure text link
        assert "Start Adventure" not in content
        # Find in town link is present
        assert "Find in town" in content or "search" in content
        # Card notice for no character
        assert "You have no character." in content

    def test_play_htmx_fragment_no_character(self, client_no_character, club, adventure_action):
        """HTMX GET returns 200 and shows the adventure card without awards or start links."""
        response = client_no_character.get(
            reverse("downtime:play", args=[club.slug]),
            HTTP_HX_REQUEST="true",
        )
        assert response.status_code == 200
        content = response.content.decode()
        # Fragment does NOT have the full-page alert
        assert "You need a character to spend downtime points." not in content
        # Adventure card is present
        assert "Strength Test Adventure" in content
        # No awards summary
        assert "Ancient Sword" not in content
        # No Start Adventure text link
        assert "Start Adventure" not in content
        # No Start Adventure icon link (play icon)
        # Find in town link is present
        assert "Find in town" in content or "search" in content
        # Card notice for no character
        assert "You have no character." in content

    def test_play_full_page_with_character(
        self, client_with_character, club, adventure_action, character
    ):
        """Full page GET with a character that meets the gate shows awards and start links."""
        response = client_with_character.get(reverse("downtime:play", args=[club.slug]))
        assert response.status_code == 200
        content = response.content.decode()
        # No alert
        assert "You need a character to spend downtime points." not in content
        # Adventure card is present
        assert "Strength Test Adventure" in content
        # Awards summary shows (character has Strength 14 >= gate_min 10)
        assert "Ancient Sword" in content
        # Start Adventure text link is present
        assert "Start Adventure" in content
        # Find in town link is present
        assert "Find in town" in content or "search" in content

    def test_play_htmx_fragment_with_character(
        self, client_with_character, club, adventure_action, character
    ):
        """HTMX GET with a character that meets the gate shows awards and start links."""
        response = client_with_character.get(
            reverse("downtime:play", args=[club.slug]),
            HTTP_HX_REQUEST="true",
        )
        assert response.status_code == 200
        content = response.content.decode()
        # Adventure card is present
        assert "Strength Test Adventure" in content
        # Awards summary shows
        assert "Ancient Sword" in content
        # Start Adventure text link is present
        assert "Start Adventure" in content
        # Find in town link is present
        assert "Find in town" in content or "search" in content


@pytest.mark.story("D15")
@pytest.mark.story("D17")
class TestRunOwnerCheck:
    @pytest.fixture
    def run(self, character, action, root_prompt, choice, entry):
        services.award(character, 1)
        return services.start_run(character, action, None)

    @pytest.fixture
    def other_client(self, client, club):
        other = get_user_model().objects.create_user(
            "other@example.com", password="testpass", display_name="Other"
        )
        Membership.objects.create(user=other, club=club)
        client.force_login(other)
        return client

    @pytest.fixture
    def admin_client(self, client, club):
        admin = get_user_model().objects.create_user(
            "admin@example.com", password="testpass", display_name="Admin"
        )
        Membership.objects.create(user=admin, club=club, is_club_admin=True)
        client.force_login(admin)
        return client

    def test_other_member_get_404(self, other_client, club, run):
        assert other_client.get(continue_url(club.slug, run.pk)).status_code == 404

    def test_admin_get_404(self, admin_client, club, run):
        assert admin_client.get(continue_url(club.slug, run.pk)).status_code == 404

    def test_other_member_post_changes_nothing(self, other_client, club, character, run, choice):
        before = services.balance(character) if hasattr(services, "balance") else None
        response = other_client.post(continue_url(club.slug, run.pk), data={"choice_id": choice.pk})
        assert response.status_code == 404
        run.refresh_from_db()
        assert run.steps.count() == 0
        assert run.result_id is None
        assert not models.DowntimeResult.objects.exists()
        if before is not None:
            assert services.balance(character) == before

    def test_owner_still_walks_run(self, client_logged_in, club, run, choice):
        response = client_logged_in.post(
            continue_url(club.slug, run.pk), data={"choice_id": choice.pk}
        )
        assert response.status_code == 302
        run.refresh_from_db()
        assert run.result_id is not None
