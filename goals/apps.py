"""Goals app configuration."""

from django.apps import AppConfig


class GoalsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "goals"
    verbose_name = "Club goals"

    def ready(self):
        from accounts import navigation
        from accounts.apps import is_member

        navigation.register("club", "Club goals", "goals:index", is_member, 58, icon="hammer")

        from .providers import register

        register()
