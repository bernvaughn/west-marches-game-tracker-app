"""Newsletter app configuration."""

import importlib.util

from django.apps import AppConfig


class NewsletterConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "newsletter"

    def ready(self):
        from . import core

        core.load_hooks()
        if importlib.util.find_spec("newsletter.reminders") is not None:
            from . import reminders  # noqa: F401
