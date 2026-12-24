from django.apps import AppConfig


class PlaySessionsConfig(AppConfig):
    name = "play_sessions"

    def ready(self):
        from accounts import approvals

        from . import core
        from .approvals import pending_table_updates

        core.load_hooks()
        approvals.register(pending_table_updates, feature="sessions")
