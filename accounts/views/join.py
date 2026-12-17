"""The join page behind an invite link. Story U556 fills this module."""

from django.http import Http404


def join(request, token):
    raise Http404


def join_new_account(request, token):
    raise Http404
