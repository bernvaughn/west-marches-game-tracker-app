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
        assert "Potential awards:" in content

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
