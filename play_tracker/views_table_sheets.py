"""Stub owned by P3. It answers 404 until that slice lands."""

from django.http import Http404


def table_sheets(request, club_slug):
    raise Http404


def table_sheets_print(request, club_slug):
    raise Http404
