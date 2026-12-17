"""The admin queue of people who asked to join. Story U557 fills this module."""

from django.http import Http404


def requests(request, club_slug):
    raise Http404


def approve(request, club_slug, pk):
    raise Http404


def decline(request, club_slug, pk):
    raise Http404
