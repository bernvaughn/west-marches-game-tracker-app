"""Stub owned by S5. It answers 404 until that slice lands."""

from django.http import Http404


def act(request, club_slug, copy_pk):
    raise Http404


def undo(request, club_slug, copy_pk):
    raise Http404
