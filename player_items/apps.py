from django.apps import AppConfig

from player_characters.sheet_sections import register_sheet_section


class PlayerItemsConfig(AppConfig):
    name = "player_items"
    label = "player_items"
    verbose_name = "Player items"

    def ready(self):
        from accounts import approvals, navigation
        from accounts.apps import is_admin
        from player_items.approvals import open_review_group_count, pending_player_item_reviews
        from player_items.models import PlayerNotice

        def notices_context(request, character):
            """Return the undismissed notices for a character's owner."""
            notices = (
                PlayerNotice.objects.for_club(request.club)
                .filter(membership=character.owner, dismissed_at__isnull=True)
                .select_related("character")
            )
            return {"notices": notices}

        def notices_visible(request, character):
            return (
                PlayerNotice.objects.for_club(request.club)
                .filter(membership=character.owner, dismissed_at__isnull=True)
                .exists()
            )

        register_sheet_section(
            key="player_notices",
            order=60,
            template="player_items/_notices.html",
            context_fn=notices_context,
            visible_fn=notices_visible,
        )

        def open_review_group_label(request):
            """Label for the review nav entry, including open-group count."""
            count = open_review_group_count(request.club)
            if count:
                return f"Review player items ({count})"
            return "Review player items"

        reg = navigation.register
        reg(
            "character",
            open_review_group_label,
            "player_items:review",
            is_admin,
            70,
            icon="eye",
        )

        approvals.register(pending_player_item_reviews)

        from accounts import review_inbox

        from .hooks_inbox import SOURCE

        review_inbox.register(SOURCE)
