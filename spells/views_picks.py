"""Spell pick pages. Stubs: each answers 404 until the pages are built."""

from django.http import Http404


def choose(request, club_slug, pk):
    raise Http404


def history(request, club_slug, pk):
    raise Http404


def remove(request, club_slug, pk, pick_pk):
    raise Http404
