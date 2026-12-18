from django.apps import AppConfig


class LedgerConfig(AppConfig):
    name = "ledger"

    def ready(self):
        from accounts import navigation
        from accounts.apps import is_gm_or_admin

        reg = navigation.register
        reg(
            "downtime",
            "Ledger",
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
