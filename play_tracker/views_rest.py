"""Stub owned by S6. It answers 404 until that slice lands."""

from django.http import Http404


def rest(request, club_slug, copy_pk):
    raise Http404
