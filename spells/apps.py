from django.apps import AppConfig


class SpellsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "spells"
    verbose_name = "Spells"

    def ready(self):
        from . import numbers_spells

        numbers_spells.register()
