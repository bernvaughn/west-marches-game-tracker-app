from django.utils import timezone
from django.utils.text import Truncator

from player_items.notices import notify_decision


def set_reply(msg, text, user):
    """Store a club admin's reply on a message and tell the player.

    Does nothing and returns False when the text is empty or the same as the
    stored reply. It does not change the message status.
    """
    text = (text or "").strip()
    if not text or text == msg.reply:
        return False
    msg.reply = text
    msg.replied_by = user
    msg.replied_at = timezone.now()
    msg.save(update_fields=["reply", "replied_by", "replied_at"])
    quoted = Truncator(msg.body).chars(40)
    notify_decision(
        msg.sender,
        msg.character,
        f'A club admin replied to your message "{quoted}": {text}',
    )
    return True
