from django.apps import AppConfig


class PlayTrackerConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "play_tracker"
    verbose_name = "Play tracker"

    def ready(self):
        from player_characters.sheet_sections import register_sheet_section

        from . import hooks_dashboard, hooks_session, panel_play

        register_sheet_section(
            "play",
            15,
            "play_tracker/_panel_play.html",
            panel_play.context,
            visible_fn=panel_play.visible,
        )
        hooks_session.register()
        hooks_dashboard.register()
