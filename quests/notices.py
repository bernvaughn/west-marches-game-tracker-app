from django.db import transaction


def notify_new_quest(quest, *, exclude_user=None):
    """Tell every current club member that a quest is now live on the board.

    Rows are written after the surrounding transaction commits. The person
    who saved or approved the quest gets no notice.
    """
    club_id = quest.club_id
    text = f"New quest on the board: {quest.name}."

    def send():
        from accounts.models import Membership
        from player_items.models import PlayerNotice

        members = Membership.objects.current().filter(club_id=club_id)
        if exclude_user is not None:
            members = members.exclude(user=exclude_user)
        PlayerNotice.objects.bulk_create(
            PlayerNotice(
                membership=m,
                club_id=club_id,
                kind=PlayerNotice.Kind.GENERIC,
                text=text,
            )
            for m in members
        )

    transaction.on_commit(send)
