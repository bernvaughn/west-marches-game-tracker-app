"""Stub owned by S8. It answers 404 until that slice lands."""

from django.http import Http404


def copies(request, club_slug, pk):
    raise Http404


def rename(request, club_slug, copy_pk):
    raise Http404


def delete(request, club_slug, copy_pk):
    raise Http404
