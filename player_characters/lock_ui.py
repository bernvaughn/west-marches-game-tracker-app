"""Shared UI helpers for the inventory lock.

`flash_lock` flashes an error message with a claim link when the error is
``InventoryLocked`` with a ``.url``. Because Django's session message store
serialises messages to JSON, a ``SafeString`` does not survive, so the URL is
carried in ``extra_tags`` with the ``wm-lock-url:`` prefix and the template
renders the link alongside the escaped text.
"""

from django.contrib import messages

from player_characters.life import InventoryLocked

LOCK_URL_PREFIX = "wm-lock-url:"


def flash_lock(request, exc_or_text, character=None):
    """Flash an error message with a claim link for ``InventoryLocked`` errors.

    Args:
        request: The HttpRequest (for the message store).
        exc_or_text: An ``InventoryLocked`` exception or plain text.
        character: Unused, kept for signature compatibility with future callers.

    When the error is ``InventoryLocked`` with a ``.url``, the message text is
    stored plain and the URL is carried in ``extra_tags`` prefixed with
    ``wm-lock-url:``. The template renders the text plus a claim link. Otherwise
    the text is stored as a plain error message.
    """
    if isinstance(exc_or_text, InventoryLocked):
        text = str(exc_or_text)
        url = exc_or_text.url
        if url:
            messages.error(request, text, extra_tags=f"{LOCK_URL_PREFIX}{url}")
        else:
            messages.error(request, text)
    else:
        messages.error(request, str(exc_or_text))
