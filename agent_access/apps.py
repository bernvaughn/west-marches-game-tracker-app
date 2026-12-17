from django.apps import AppConfig


class AgentAccessConfig(AppConfig):
    name = "agent_access"

    def ready(self):
        from accounts import approvals

        from .approvals import pending_batches, pending_changes, pending_proposed_items

        approvals.register(pending_batches)
        approvals.register(pending_changes)
        approvals.register(pending_proposed_items)

        from accounts import review_inbox

        from .hooks_inbox import BATCHES, CHANGES, ITEMS

        review_inbox.register(BATCHES)
        review_inbox.register(CHANGES)
        review_inbox.register(ITEMS)

        from accounts import navigation
        from accounts.apps import is_admin, is_gm, is_gm_or_admin

        reg = navigation.register
        reg("agent", "Agent access", "agent_access:index", is_gm_or_admin, 10, icon="person-gear")
        reg("agent", "Agent connections", "agent_access:connections", is_gm, 20, icon="link-45deg")
        reg("agent", "Agent batches", "agent_access:batches", is_gm, 30, icon="boxes")
        reg(
            "items",
            "Proposed items",
            "agent_access:proposed_items",
            is_admin,
            40,
            icon="lightbulb",
        )

        from accounts.signals import password_set

        from .revocation import on_password_set

        password_set.connect(on_password_set, dispatch_uid="agent_access.revoke_on_password_set")
