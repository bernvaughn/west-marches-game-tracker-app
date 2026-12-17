from django.apps import AppConfig


class AchievementsConfig(AppConfig):
    name = "achievements"

    def ready(self):
        from . import signals

        signals.connect()

        from player_characters.sheet_sections import register_sheet_section

        from . import views

        register_sheet_section(
            "achievements", 40, "achievements/_sheet_card.html", views.sheet_context
        )
