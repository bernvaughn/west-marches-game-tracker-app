"""Test settings optimized for speed."""

import os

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

# Ensure SECRET_KEY is set for tests
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "test-secret-key-for-testing-only")

# Root URL configuration
ROOT_URLCONF = "config.urls"

# Rate limit settings for tests
RATELIMIT_LOGIN_ATTEMPTS = int(os.environ.get("RATELIMIT_LOGIN_ATTEMPTS", "5"))
RATELIMIT_LOGIN_WINDOW = int(os.environ.get("RATELIMIT_LOGIN_WINDOW", "60"))
RATELIMIT_LOGIN_ACCOUNT_ATTEMPTS = int(os.environ.get("RATELIMIT_LOGIN_ACCOUNT_ATTEMPTS", "10"))
RATELIMIT_LOGIN_ACCOUNT_WINDOW = int(os.environ.get("RATELIMIT_LOGIN_ACCOUNT_WINDOW", "900"))
RATELIMIT_PASSWORD_ATTEMPTS = int(os.environ.get("RATELIMIT_PASSWORD_ATTEMPTS", "3"))
RATELIMIT_PASSWORD_WINDOW = int(os.environ.get("RATELIMIT_PASSWORD_WINDOW", "3600"))
RATELIMIT_EMAIL_CHANGE_ATTEMPTS = int(os.environ.get("RATELIMIT_EMAIL_CHANGE_ATTEMPTS", "3"))
RATELIMIT_EMAIL_CHANGE_WINDOW = int(os.environ.get("RATELIMIT_EMAIL_CHANGE_WINDOW", "3600"))
RATELIMIT_OAUTH_TOKEN_ATTEMPTS = int(os.environ.get("RATELIMIT_OAUTH_TOKEN_ATTEMPTS", "10"))
RATELIMIT_OAUTH_TOKEN_WINDOW = int(os.environ.get("RATELIMIT_OAUTH_TOKEN_WINDOW", "60"))
RATELIMIT_MCP_ATTEMPTS = int(os.environ.get("RATELIMIT_MCP_ATTEMPTS", "60"))
RATELIMIT_MCP_WINDOW = int(os.environ.get("RATELIMIT_MCP_WINDOW", "60"))
RATELIMIT_HEALTHZ_ATTEMPTS = int(os.environ.get("RATELIMIT_HEALTHZ_ATTEMPTS", "30"))
RATELIMIT_HEALTHZ_WINDOW = int(os.environ.get("RATELIMIT_HEALTHZ_WINDOW", "60"))
RATELIMIT_SHOP_BUY_ATTEMPTS = int(os.environ.get("RATELIMIT_SHOP_BUY_ATTEMPTS", "20"))
RATELIMIT_SHOP_BUY_WINDOW = int(os.environ.get("RATELIMIT_SHOP_BUY_WINDOW", "60"))
RATELIMIT_SHOP_SELL_ATTEMPTS = int(os.environ.get("RATELIMIT_SHOP_SELL_ATTEMPTS", "20"))
RATELIMIT_SHOP_SELL_WINDOW = int(os.environ.get("RATELIMIT_SHOP_SELL_WINDOW", "60"))
RATELIMIT_TRUST_XFF = os.environ.get("RATELIMIT_TRUST_XFF", "0") not in ("0", "false", "False", "")

# Middleware for tests (copied from main settings)
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.middleware.SecurityHeadersMiddleware",
    "csp.middleware.CSPMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "accounts.middleware.ClubMiddleware",
    "accounts.middleware.FeatureMiddleware",
]

# Override security settings for test environment
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False

# No CSP override here: browser tests use the real CONTENT_SECURITY_POLICY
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
    }
}

# Faster template loading
TEMPLATE_LOADERS = [
    (
        "django.template.loaders.cached.Loader",
        [
            "django.template.loaders.filesystem.Loader",
            "django.template.loaders.app_directories.Loader",
        ],
    ),
]

# Disable debug toolbar if present
INSTALLED_APPS = [app for app in INSTALLED_APPS if app != "debug_toolbar"]  # noqa: F405
# MIDDLEWARE is defined above; filter out debug_toolbar if present
MIDDLEWARE = [m for m in MIDDLEWARE if "debug_toolbar" not in m]

# Mailers (Django 6.1): locmem backend for tests, replaces EMAIL_BACKEND.
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.locmem.EmailBackend",
        "OPTIONS": {},
    }
}
