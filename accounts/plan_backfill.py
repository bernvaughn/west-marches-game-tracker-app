"""Data step for the plans migration. Safe to run twice."""


def backfill_owners(apps, schema_editor=None):
    """Make the lowest-pk active superuser the Unlimited owner of every unowned real club."""
    User = apps.get_model("accounts", "User")
    Club = apps.get_model("accounts", "Club")
    admin = User.objects.filter(is_superuser=True, is_active=True).order_by("pk").first()
    if admin is None:
        return
    Club.objects.filter(owner__isnull=True, demo_sandbox__isnull=True).update(owner=admin)
    User.objects.filter(pk=admin.pk).update(plan="unlimited")
