"""The dashboard card that links to the newest play copy."""

from django.urls import reverse

from accounts.dashboard_providers import BaseDashboardProvider, register_provider
from core.request_memo import memo

from .models import PlayCopy


def newest_copy(character):
    """The newest live copy of the character. One query for each request."""
    return memo(
        ("_newest_play_copy", character.pk),
        lambda: (
            PlayCopy.objects.live()
            .filter(character=character)
            .order_by("-started_at", "-id")
            .first()
        ),
    )


class PlayCopyDashboardProvider(BaseDashboardProvider):
    key = "play_copy"
    order = 3
    template = "play_tracker/_dashboard_play.html"

    def should_show(self, request, club, character, membership) -> bool:
        return character is not None and newest_copy(character) is not None

    def get_context(self, request, club, character, membership) -> dict:
        copy = newest_copy(character)
        return {
            "copy": copy,
            "url": reverse("play_tracker:play_copy", args=[club.slug, copy.pk]),
        }


def register():
    register_provider(PlayCopyDashboardProvider())
