"""Invite links and QR codes. Story U555 fills this module."""

from django.http import Http404


def links(request, club_slug):
    raise Http404


def link_off(request, club_slug, pk):
    raise Http404


def link_qr(request, club_slug, pk):
    raise Http404
