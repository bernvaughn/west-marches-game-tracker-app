"""One-time form tokens: a form that moves coins, items or points saves once.

Put ``{% load once %}{% once_token %}`` inside the form. In the view, wrap the
token and the write in one ``atomic()`` block::

    try:
        with transaction.atomic():
            use_once_token(request)
            do_the_write()
    except DuplicateSubmit:
        messages.info(request, DUPLICATE_MESSAGE)
        return redirect(form_url)

A failed write rolls back the token row, so the person can try again.
A blank token or an anonymous user records nothing.
"""

import secrets

from django.db import IntegrityError, connection, transaction

from core.models import UsedFormToken

ONCE_FIELD = "once_token"
MAX_TOKEN_LENGTH = 64
DUPLICATE_MESSAGE = "This was already saved. It was not saved again."


class DuplicateSubmit(Exception):
    """The same one-time token came in twice from the same person."""


def new_once_token() -> str:
    return secrets.token_urlsafe(24)


def use_once_token(request) -> None:
    assert connection.in_atomic_block, "use_once_token must run inside transaction.atomic()"
    token = (request.POST.get(ONCE_FIELD, "") or "").strip()
    user = getattr(request, "user", None)
    if not token or user is None or not user.is_authenticated:
        return
    if len(token) > MAX_TOKEN_LENGTH:
        raise DuplicateSubmit("Form token is too long.")
    try:
        with transaction.atomic():
            UsedFormToken.objects.create(user=user, token=token)
    except IntegrityError as exc:
        raise DuplicateSubmit("Form token already used.") from exc
