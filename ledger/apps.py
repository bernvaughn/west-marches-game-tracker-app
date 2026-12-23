from django.apps import AppConfig


class LedgerConfig(AppConfig):
    name = "ledger"

    def ready(self):
        from accounts import navigation
        from accounts.apps import is_gm_or_admin

        reg = navigation.register

        def ledger_label(request):
            # A player sees their own history; only GMs and admins get the club page.
            return "Ledger" if is_gm_or_admin(request) else "History"

        reg(
            "downtime",
            ledger_label,
            "ledger:index",
            None,
            40,
            icon="journal-text",
        )
        reg(
            "downtime",
            "Loot parcels",
            "ledger:parcels",
            is_gm_or_admin,
            45,
            icon="box-seam",
        )
        reg(
            "downtime",
            "Economy",
            "economy:index",
            is_gm_or_admin,
            46,
            icon="graph-up",
        )
