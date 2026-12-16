"""Goals app configuration. Slice S1 adds the side-menu entries."""

from django.apps import AppConfig


class GoalsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "goals"
    verbose_name = "Club goals"
