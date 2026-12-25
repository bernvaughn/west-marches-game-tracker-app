from django.apps import AppConfig


class RewardsConfig(AppConfig):
    name = "rewards"
    verbose_name = "Session rewards"

    def ready(self):
        from . import hooks_session

        hooks_session.register()

        from accounts import approvals, review_inbox

        from .approvals import pending_reward_requests
        from .hooks_inbox import SOURCE

        approvals.register(pending_reward_requests)
        review_inbox.register(SOURCE)
