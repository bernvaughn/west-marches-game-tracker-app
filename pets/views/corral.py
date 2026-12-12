"""Stub views for the corral slice (P1: corral, activate, rename, show).

P1 replaces these bodies and keeps the names; ``pets/urls.py`` is untouched.
"""

from django.shortcuts import render


def corral(request, club_slug):
    """Not built yet."""
    return render(request, "pets/not_built.html")


def activate(request, club_slug, pet_id):
    """Not built yet."""
    return render(request, "pets/not_built.html")


def rename(request, club_slug, pet_id):
    """Not built yet."""
    return render(request, "pets/not_built.html")


def show(request, club_slug, pet_id):
    """Not built yet."""
    return render(request, "pets/not_built.html")
