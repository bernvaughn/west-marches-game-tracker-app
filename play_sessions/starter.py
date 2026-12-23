"""Starter content for a new club."""

from .models import Rumour

STARTER_RUMOUR_TEXT = "Lights were seen at the old watchtower. Nobody has lived there for years."


def seed_starter_rumour(club):
    return Rumour.objects.create(club=club, text=STARTER_RUMOUR_TEXT, is_starter=True)
