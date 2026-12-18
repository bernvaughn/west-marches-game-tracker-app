from django.apps import AppConfig


class RewardsConfig(AppConfig):
    name = "rewards"
    verbose_name = "Session rewards"

    def ready(self):
        from . import hooks_session

        hooks_session.register()
