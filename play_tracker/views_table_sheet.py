"""Stub owned by P1. It answers 404 until that slice lands."""

from django.http import Http404


def table_sheet(request, club_slug, pk):
    raise Http404
