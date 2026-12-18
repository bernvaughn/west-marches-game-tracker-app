from django.apps import AppConfig


class CharacterOptionsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "character_options"
    verbose_name = "Character Options"

    def ready(self):
        from accounts.apps import is_admin
        from accounts.navigation import register

        register(
            "items",
            "Character options",
            "character_options:index",
            is_admin,
            56,
            icon="sliders",
        )
        self._register_custom_values(is_admin, register)

    @staticmethod
    def _register_custom_values(is_admin, register):
        from accounts import approvals, review_inbox
        from character_options.hooks_inbox import SOURCE
        from character_options.views_custom import approvals_provider

        def label(request):
            from character_options.custom_values import pending_total

            count = pending_total(request.club) if getattr(request, "club", None) else 0
            return f"Custom values ({count})" if count else "Custom values"

        register("items", label, "character_options:custom_values", is_admin, 57, icon="sliders")
        approvals.register(approvals_provider)
        review_inbox.register(SOURCE)
