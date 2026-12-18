"""Mail job hook: build pending club exports and expire old ones."""

from mail.jobs import register_job


def _club_exports_job():
    from core.club_export import run_pending

    run_pending()


def register():
    register_job("club_exports", _club_exports_job)
