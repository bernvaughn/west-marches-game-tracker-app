"""Stub owned by S7. It answers 404 until that slice lands."""

from django.http import Http404


def notes(request, club_slug, copy_pk):
    raise Http404
