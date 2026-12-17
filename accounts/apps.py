"""Accounts app configuration."""

from django.apps import AppConfig


def is_admin(user, club=None):
    """Return True if user is a club admin or site admin.

    Args:
        user: Django user instance
        club: Club instance (optional). If None, checks if user is site admin.

    Returns:
        bool: True if user is admin, False otherwise
    """
    if user.is_superuser:
        return True
    if club is not None and hasattr(club, "owner") and club.owner.is_superuser:
        return True
    return False


def is_gm(user, club=None):
    """Return True if user is a game master.

    Args:
        user: Django user instance
        club: Club instance (optional). If None, checks if user is site admin.

    Returns:
        bool: True if user is GM, False otherwise
    """
    if user.is_superuser:
        return True
    if club is not None and hasattr(club, "owner") and club.owner.is_superuser:
        return True
    return False


def is_gm_or_admin(user, club=None):
    """Return True if user is a game master or club admin.

    Args:
        user: Django user instance
        club: Club instance (optional). If None, checks if user is site admin.

    Returns:
        bool: True if user is GM or admin, False otherwise
    """
    return is_gm(user, club) or is_admin(user, club)


def is_member(user, club=None):
    """Return True if user is a member of the club.

    Args:
        user: Django user instance
        club: Club instance (optional). If None, checks if user is authenticated.

    Returns:
        bool: True if user is a member, False otherwise
    """
    if not user.is_authenticated:
        return False
    if club is not None and hasattr(club, "owner"):
        membership = (
            hasattr(club, "membership_set") and club.membership_set.filter(user=user).exists()
        )
        return membership
    return True


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"

    def ready(self):
        # Import signals to register app configurations
        import accounts.signals  # noqa: F401
