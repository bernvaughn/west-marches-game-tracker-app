"""Test settings optimized for speed."""

import os
from pathlib import Path

# Set test environment variables BEFORE importing base settings
os.environ.setdefault("DJANGO_DEBUG", "1")
os.environ.setdefault("DJANGO_SECRET_KEY", "test-secret-key-for-testing-only")
os.environ.setdefault("DJANGO_SECURE_SSL_REDIRECT", "0")
os.environ.setdefault("DJANGO_SECURE_HSTS_SECONDS", "0")
os.environ.setdefault("DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", "0")
os.environ.setdefault("DJANGO_SECURE_HSTS_PRELOAD", "0")
os.environ.setdefault("DJANGO_SESSION_COOKIE_SECURE", "0")
os.environ.setdefault("DJANGO_CSRF_COOKIE_SECURE", "0")

from .settings import *  # noqa: F403,F401

# Tests that cover two-factor turn this on with override_settings.
TWO_FACTOR_REQUIRED = False

# Override security settings for test environment
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False

# No CSP override here: browser tests use the real SECURE_CSP
# from config.settings (script-src 'self', style-src 'self', no unsafe-inline).
# Non-browser tests inherit the real policy too via `from .settings import *`.

# Use in-memory SQLite for faster tests
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
        "OPTIONS": {
            "transaction_mode": "IMMEDIATE",
        },
    }
}

# Use a separate static root for tests so they don't interfere with real static files.
STATIC_ROOT = Path(__file__).resolve().parent.parent / ".test-staticfiles"


# Disable migrations for faster test setup
class DisableMigrations:
    def __contains__(self, item):
        return True

    def __getitem__(self, item):
        return None


MIGRATION_MODULES = DisableMigrations()

# oauth2_provider migrations resolve these settings when building the graph,
# which `makemigrations` needs. Matches django-oauth-toolkit's defaults.
OAUTH2_PROVIDER_APPLICATION_MODEL = "oauth2_provider.Application"
OAUTH2_PROVIDER_ACCESS_TOKEN_MODEL = "oauth2_provider.AccessToken"
OAUTH2_PROVIDER_REFRESH_TOKEN_MODEL = "oauth2_provider.RefreshToken"
OAUTH2_PROVIDER_GRANT_MODEL = "oauth2_provider.Grant"
OAUTH2_PROVIDER_ID_TOKEN_MODEL = "oauth2_provider.IDToken"

# Use faster password hasher (already in conftest.py, but belt-and-suspenders)
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Disable logging during tests
LOGGING = {}

# Use dummy cache
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.dummy.DummyCache",
    },
    "lockouts": {
        "BACKEND": "django.core.cache.backends.dummy.DummyCache",
    },
}

# Disable debug toolbar if present
INSTALLED_APPS = [app for app in INSTALLED_APPS if app != "debug_toolbar"]  # noqa: F405
MIDDLEWARE = [m for m in MIDDLEWARE if "debug_toolbar" not in m]  # noqa: F405

# Mailers (Django 6.1): locmem backend for tests, replaces EMAIL_BACKEND.
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.locmem.EmailBackend",
        "OPTIONS": {},
    }
}

# Record email tasks without starting a mail thread.
TASKS = {"default": {"BACKEND": "django.tasks.backends.dummy.DummyBackend"}}
