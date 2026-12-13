import os
from pathlib import Path

from django.utils.csp import CSP

BASE_DIR = Path(__file__).resolve().parent.parent


def load_app_version(base_dir: Path = BASE_DIR, environ: dict | None = None) -> str:
    """Load the application version.

    Priority: DJANGO_APP_VERSION env var (if non-empty after stripping),
    then the first line of base_dir/VERSION (stripped), then empty string.
    Never raises.
    """
    if environ is None:
        environ = os.environ
    env_val = environ.get("DJANGO_APP_VERSION", "").strip()
    if env_val:
        return env_val

    version_file = base_dir / "VERSION"
    if version_file.is_file():
        return version_file.read_text().strip()

    return ""


INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "rest_framework",
    "oauth2_provider",
    "csp",
    "accounts",
    "character_options",
    "player_characters",
    "items",
    "core",
    "shops",
    "ledger",
    "map",
    "quests",
    "downtime",
    "wishlist",
    "agent_access",
    "starting_equipment",
    "mail",
    "play_sessions",
    "newsletter",
    "player_items",
    "pets",
]
