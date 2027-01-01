import os
from datetime import UTC, datetime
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
    try:
        content = version_file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
    first_line = content.splitlines()[0].strip() if content.splitlines() else ""
    return first_line


APP_NAME = "Downtime Market"
APP_VERSION = load_app_version()
APP_TAGLINE = "Spend your loot between sessions."
SITE_COPYRIGHT_YEAR = 2026

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY")
DEBUG = os.environ.get("DJANGO_DEBUG", "0") not in ("0", "false", "False", "")

# Public demo instance. Off on the live site. See the sandbox app.
DEMO_MODE = os.environ.get("DJANGO_DEMO_MODE", "0") not in ("0", "false", "False", "")
DEMO_SITE_URL = os.environ.get("DEMO_SITE_URL", "https://demo.downtimemarket.com")
DEMO_MAX_SANDBOXES = int(os.environ.get("DEMO_MAX_SANDBOXES", "10"))
DEMO_SPARE_SANDBOXES = int(os.environ.get("DEMO_SPARE_SANDBOXES", "2"))
DEMO_IDLE_MINUTES = int(os.environ.get("DEMO_IDLE_MINUTES", "60"))
DEMO_MAX_HOURS = int(os.environ.get("DEMO_MAX_HOURS", "24"))
DEMO_CLAIMS_PER_IP_PER_DAY = int(os.environ.get("DEMO_CLAIMS_PER_IP_PER_DAY", "3"))
DEMO_REQUESTS_PER_MINUTE = int(os.environ.get("DEMO_REQUESTS_PER_MINUTE", "60"))
DEMO_POSTS_PER_MINUTE = int(os.environ.get("DEMO_POSTS_PER_MINUTE", "15"))
DEMO_WRITES_PER_SANDBOX = int(os.environ.get("DEMO_WRITES_PER_SANDBOX", "300"))
DEMO_MAX_BODY_BYTES = int(os.environ.get("DEMO_MAX_BODY_BYTES", "32768"))
DEMO_DAILY_BYTES = int(os.environ.get("DEMO_DAILY_BYTES", "1000000000"))
DEMO_MAX_DB_MB = int(os.environ.get("DEMO_MAX_DB_MB", "200"))

if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-key-change-me"
    else:
        raise RuntimeError(
            "DJANGO_SECRET_KEY environment variable is required in production (non-DEBUG mode)"
        )

# Validate that the dev default secret key is not used in production
if not DEBUG and SECRET_KEY == "dev-only-insecure-key-change-me":
    raise RuntimeError(
        "The default insecure SECRET_KEY cannot be used in production. Set DJANGO_SECRET_KEY."
    )
ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",")
    if h.strip()
]

CORS_ALLOWED_ORIGINS = [
    o.strip() for o in os.environ.get("CORS_ALLOWED_ORIGINS", "").split(",") if o.strip()
]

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
    "django_otp",
    "django_otp.plugins.otp_totp",
    "django_otp.plugins.otp_static",
    "accounts",
    "character_options",
    "player_characters",
    "character_build",
    "character_ac",
    "spells",
    "play_tracker",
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
    "goals",
    "sandbox",
    "achievements",
    "rewards",
]

MIDDLEWARE = [
    "config.middleware.SlowRequestLogMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "config.middleware.SecurityHeadersMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "core.request_memo.RequestMemoMiddleware",
    "config.middleware.HtmxLoginRedirectMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "sandbox.middleware_limits.DemoLimitsMiddleware",
    "sandbox.middleware_session.DemoSessionMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "accounts.middleware.ClubMiddleware",
    "accounts.two_factor.TwoFactorMiddleware",
    "accounts.middleware.FeatureMiddleware",
    "sandbox.middleware_access.DemoAccessMiddleware",
    "accounts.recent_links.RecentLinksMiddleware",
]

# Site admins (superusers) must enter an authenticator code once per session.
TWO_FACTOR_REQUIRED = True
OTP_TOTP_ISSUER = APP_NAME

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.csp",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "accounts.context_processors.app_name",
                "accounts.context_processors.clubs",
                "player_characters.context_processors.selection",
                "sandbox.context_processors.demo",
                "accounts.approvals.context_processor",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.environ.get("DATABASE_PATH", str(BASE_DIR / "db.sqlite3")),
        "OPTIONS": {
            "transaction_mode": "IMMEDIATE",
            "init_command": (
                "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA busy_timeout=5000;"
            ),
        },
    }
}

AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "accounts.passwords.SiteAdminMinimumLengthValidator",
        "OPTIONS": {"min_length": 8, "site_admin_min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    {"NAME": "accounts.passwords.ComplexityValidator"},
    {
        "NAME": "accounts.passwords.PasswordHistoryValidator",
        "OPTIONS": {"history_count": 5},
    },
]

LANGUAGE_CODE = "en-us"
FORMAT_MODULE_PATH = ["config.formats"]  # the one date format (config/formats/en/formats.py)
# Sessions that start earlier never get a rewards to-do row.
SESSION_REWARDS_START = datetime(2026, 12, 18, tzinfo=UTC)

TIME_ZONE = os.environ.get("TIME_ZONE", "UTC")
USE_I18N = True
USE_TZ = True

FORM_RENDERER = "config.form_renderer.BootstrapFormRenderer"

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
# Static URLs carry ?v=<content hash>: no stale CSS/JS, no collectstatic needed.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "config.static_storage.VersionedStaticFilesStorage"},
}

# Mail settings
RESEND_API_KEY = os.environ.get("RESEND_API_KEY")
RESEND_WEBHOOK_SECRET = os.environ.get("RESEND_WEBHOOK_SECRET")
EMAIL_FROM = os.environ.get("EMAIL_FROM", f"{APP_NAME} <noreply@localhost>")

# SITE_URL for email links and base_context
_allowed = ALLOWED_HOSTS[0] if ALLOWED_HOSTS else "localhost"
SITE_URL = os.environ.get("SITE_URL", f"https://{_allowed}")

# Mail enabled: true when key is set or DEBUG
MAIL_ENABLED = bool(RESEND_API_KEY) or DEBUG

# Mailers (Django 6.1): replaces the deprecated EMAIL_BACKEND setting.
# Same three-way choice as before: Resend when a key is set, the console
# backend in DEBUG, and the disabled backend otherwise.
if RESEND_API_KEY:
    default_mail_backend = "mail.backends.ResendBackend"
elif DEBUG:
    default_mail_backend = "django.core.mail.backends.console.EmailBackend"
else:
    default_mail_backend = "mail.backends.DisabledBackend"

MAILERS = {"default": {"BACKEND": default_mail_backend, "OPTIONS": {}}}

# Run committed email tasks in the background.
TASKS = {"default": {"BACKEND": "mail.task_backends.ThreadBackend"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Cache configuration
# Development: LocMemCache. Production: FileBasedCache, so every gunicorn worker
# shares the rate limit counters. Tests: see test_settings.py.
_cache_backend = os.environ.get("DJANGO_CACHE_BACKEND")
if _cache_backend:
    _cache_location = os.environ.get("DJANGO_CACHE_LOCATION", "default")
elif DEBUG:
    _cache_backend = "django.core.cache.backends.locmem.LocMemCache"
    _cache_location = os.environ.get("DJANGO_CACHE_LOCATION", "default")
else:
    _cache_backend = "django.core.cache.backends.filebased.FileBasedCache"
    _cache_location = os.environ.get("DJANGO_CACHE_LOCATION", "/var/lib/downtime/cache")
_lockout_location = os.environ.get("DJANGO_LOCKOUT_CACHE_LOCATION")
if not _lockout_location:
    if _cache_backend.endswith("filebased.FileBasedCache"):
        _lockout_location = str(Path(_cache_location).parent / "lockouts")
    else:
        _lockout_location = "lockouts"
CACHES = {
    "default": {
        "BACKEND": _cache_backend,
        "LOCATION": _cache_location,
        "OPTIONS": {
            "MAX_ENTRIES": 10000,
        },
    },
    # Lockout counters (login account, login device, two-factor) have their own
    # cache, so a flood of cheap entries in "default" cannot cull them.
    "lockouts": {
        "BACKEND": _cache_backend,
        "LOCATION": _lockout_location,
        "OPTIONS": {
            "MAX_ENTRIES": 100000,
        },
    },
}

# Rate limiting configuration (configurable via environment variables)
RATELIMIT_LOGIN_ATTEMPTS = int(os.environ.get("RATELIMIT_LOGIN_ATTEMPTS", "5"))
RATELIMIT_LOGIN_WINDOW = int(os.environ.get("RATELIMIT_LOGIN_WINDOW", "60"))  # seconds
# Per-account cap on FAILED logins, keyed on lower-cased email whatever the IP.
# A guesser who spreads attempts across many IPs against one email still hits it.
RATELIMIT_LOGIN_ACCOUNT_ATTEMPTS = int(os.environ.get("RATELIMIT_LOGIN_ACCOUNT_ATTEMPTS", "10"))
RATELIMIT_LOGIN_ACCOUNT_WINDOW = int(
    os.environ.get("RATELIMIT_LOGIN_ACCOUNT_WINDOW", "900")
)  # seconds
# A device that signed in before may still try while the email is blocked.
RATELIMIT_LOGIN_DEVICE_ATTEMPTS = int(os.environ.get("RATELIMIT_LOGIN_DEVICE_ATTEMPTS", "5"))
RATELIMIT_LOGIN_DEVICE_WINDOW = int(os.environ.get("RATELIMIT_LOGIN_DEVICE_WINDOW", "900"))  # s
RATELIMIT_PASSWORD_ATTEMPTS = int(os.environ.get("RATELIMIT_PASSWORD_ATTEMPTS", "3"))
RATELIMIT_PASSWORD_WINDOW = int(os.environ.get("RATELIMIT_PASSWORD_WINDOW", "3600"))  # seconds
RATELIMIT_WHITELIST_ATTEMPTS = int(os.environ.get("RATELIMIT_WHITELIST_ATTEMPTS", "30"))
RATELIMIT_WHITELIST_WINDOW = int(os.environ.get("RATELIMIT_WHITELIST_WINDOW", "3600"))  # seconds
# Invite links: asking to join a club, and signing up through a link.
RATELIMIT_JOIN_ATTEMPTS = int(os.environ.get("RATELIMIT_JOIN_ATTEMPTS", "20"))
RATELIMIT_JOIN_WINDOW = int(os.environ.get("RATELIMIT_JOIN_WINDOW", "3600"))  # seconds
RATELIMIT_SIGNUP_ATTEMPTS = int(os.environ.get("RATELIMIT_SIGNUP_ATTEMPTS", "5"))
RATELIMIT_SIGNUP_WINDOW = int(os.environ.get("RATELIMIT_SIGNUP_WINDOW", "3600"))  # seconds
RATELIMIT_JOIN_RESEND_ATTEMPTS = int(os.environ.get("RATELIMIT_JOIN_RESEND_ATTEMPTS", "3"))
RATELIMIT_JOIN_RESEND_WINDOW = int(
    os.environ.get("RATELIMIT_JOIN_RESEND_WINDOW", "3600")
)  # seconds
RATELIMIT_EMAIL_CHANGE_ATTEMPTS = int(os.environ.get("RATELIMIT_EMAIL_CHANGE_ATTEMPTS", "3"))
RATELIMIT_EMAIL_CHANGE_WINDOW = int(
    os.environ.get("RATELIMIT_EMAIL_CHANGE_WINDOW", "3600")
)  # seconds
RATELIMIT_OAUTH_TOKEN_ATTEMPTS = int(os.environ.get("RATELIMIT_OAUTH_TOKEN_ATTEMPTS", "10"))
RATELIMIT_OAUTH_TOKEN_WINDOW = int(os.environ.get("RATELIMIT_OAUTH_TOKEN_WINDOW", "60"))  # seconds
RATELIMIT_OAUTH_REVOKE_ATTEMPTS = int(os.environ.get("RATELIMIT_OAUTH_REVOKE_ATTEMPTS", "10"))
RATELIMIT_OAUTH_REVOKE_WINDOW = int(os.environ.get("RATELIMIT_OAUTH_REVOKE_WINDOW", "60"))
RATELIMIT_MCP_ATTEMPTS = int(os.environ.get("RATELIMIT_MCP_ATTEMPTS", "60"))
RATELIMIT_MCP_WINDOW = int(os.environ.get("RATELIMIT_MCP_WINDOW", "60"))  # seconds
# Per-client-IP rate limit for the public, unauthenticated healthz endpoint.
# When exceeded, the view decorator returns 429 before running SELECT 1
# (fail-closed: no database query is issued).
RATELIMIT_HEALTHZ_ATTEMPTS = int(os.environ.get("RATELIMIT_HEALTHZ_ATTEMPTS", "30"))
RATELIMIT_HEALTHZ_WINDOW = int(os.environ.get("RATELIMIT_HEALTHZ_WINDOW", "60"))  # seconds
# Shop buy/sell rate limits: sensitive money actions keyed per authenticated user.
RATELIMIT_SHOP_BUY_ATTEMPTS = int(os.environ.get("RATELIMIT_SHOP_BUY_ATTEMPTS", "20"))
RATELIMIT_SHOP_BUY_WINDOW = int(os.environ.get("RATELIMIT_SHOP_BUY_WINDOW", "60"))  # seconds
RATELIMIT_SHOP_SELL_ATTEMPTS = int(os.environ.get("RATELIMIT_SHOP_SELL_ATTEMPTS", "20"))
RATELIMIT_SHOP_SELL_WINDOW = int(os.environ.get("RATELIMIT_SHOP_SELL_WINDOW", "60"))  # seconds
# Emails to every member: at most this many per day (one UTC day window).
RATELIMIT_FEED_NOTICE_ATTEMPTS = int(os.environ.get("RATELIMIT_FEED_NOTICE_ATTEMPTS", "3"))
RATELIMIT_FEED_NOTICE_WINDOW = int(os.environ.get("RATELIMIT_FEED_NOTICE_WINDOW", "86400"))
RATELIMIT_SESSION_CHANGE_NOTICE_ATTEMPTS = int(
    os.environ.get("RATELIMIT_SESSION_CHANGE_NOTICE_ATTEMPTS", "3")
)
RATELIMIT_SESSION_CHANGE_NOTICE_WINDOW = int(
    os.environ.get("RATELIMIT_SESSION_CHANGE_NOTICE_WINDOW", "86400")
)
# Trust X-Forwarded-For for rate-limit client IPs.
# X-Forwarded-For is sent by the client and can be spoofed, so keying rate
# limits on it lets a sender evade per-IP limits. Only enable this behind a
# single trusted proxy that replaces the header with the real client IP.
RATELIMIT_TRUST_XFF = os.environ.get("RATELIMIT_TRUST_XFF", "0") not in (
    "0",
    "false",
    "False",
    "",
)
# Personal Access Token expiration (configurable via environment variable)
AGENT_TOKEN_EXPIRY_DAYS = int(os.environ.get("AGENT_TOKEN_EXPIRY_DAYS", "365"))

# HTTPS / SSL
SECURE_SSL_REDIRECT = os.environ.get("DJANGO_SECURE_SSL_REDIRECT", "1") not in (
    "0",
    "false",
    "False",
    "",
)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# HSTS
SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_SECURE_HSTS_SECONDS", "31536000"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = os.environ.get(
    "DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", "1"
) not in ("0", "false", "False", "")
SECURE_HSTS_PRELOAD = os.environ.get("DJANGO_SECURE_HSTS_PRELOAD", "1") not in (
    "0",
    "false",
    "False",
    "",
)

# Content Security
# SECURE_CONTENT_TYPE_NOSNIFF sends X-Content-Type-Options: nosniff.
# SECURE_BROWSER_XSS_FILTER was removed in Django 4.0. Do not set it.
# The deprecated X-XSS-Protection header is not sent.
SECURE_CONTENT_TYPE_NOSNIFF = True

# Secure Cookies
SESSION_COOKIE_SECURE = os.environ.get("DJANGO_SESSION_COOKIE_SECURE", "1") not in (
    "0",
    "false",
    "False",
    "",
)
CSRF_COOKIE_SECURE = os.environ.get("DJANGO_CSRF_COOKIE_SECURE", "1") not in (
    "0",
    "false",
    "False",
    "",
)
SESSION_COOKIE_DOMAIN = os.environ.get("DJANGO_SESSION_COOKIE_DOMAIN") or None
CSRF_COOKIE_DOMAIN = os.environ.get("DJANGO_CSRF_COOKIE_DOMAIN") or None
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

# Session lifetime — bounded to limit exposure if a session cookie is stolen.
# Default: 7 days (604800 seconds). Django's default is 2 weeks (1209600 seconds).
# A shorter window reduces the time an attacker can use a stolen cookie,
# while still allowing weekly sessions for user convenience.
# Override with DJANGO_SESSION_COOKIE_AGE (seconds) and
# DJANGO_SESSION_EXPIRE_AT_BROWSER_CLOSE ("1", "true", "True", "yes" -> True).
SESSION_COOKIE_AGE = int(os.environ.get("DJANGO_SESSION_COOKIE_AGE", "604800"))
SESSION_EXPIRE_AT_BROWSER_CLOSE = os.environ.get(
    "DJANGO_SESSION_EXPIRE_AT_BROWSER_CLOSE", "0"
) not in ("0", "false", "False", "")

# Clickjacking
X_FRAME_OPTIONS = "DENY"

# Content Security Policy
SECURE_CSP = {
    "default-src": (CSP.SELF,),
    "script-src": (CSP.SELF,),
    "style-src": (CSP.SELF, CSP.NONCE),
    "img-src": (CSP.SELF, "data:"),
    "font-src": (CSP.SELF,),
    "connect-src": (CSP.SELF,),
    "frame-ancestors": (CSP.NONE,),
    "form-action": (CSP.SELF,),
    "base-uri": (CSP.SELF,),
    "object-src": (CSP.NONE,),
}

OAUTH2_PROVIDER = {
    "SCOPES": {"mcp": f"Use the {APP_NAME} tools for one club"},
    "DEFAULT_SCOPES": ["mcp"],
    "PKCE_REQUIRED": True,
    "COMPLIANT_BCP_RFC9700_PKCE_METHOD": True,  # S256 only
    "REQUEST_APPROVAL_PROMPT": "force",
    "ACCESS_TOKEN_EXPIRE_SECONDS": 3600,
    "ROTATE_REFRESH_TOKEN": True,
    # RFC 9700 (U484)
    "COMPLIANT_BCP_RFC9700_IMPLICIT_GRANT": True,
    "COMPLIANT_BCP_RFC9700_PASSWORD_GRANT": True,
    "COMPLIANT_BCP_RFC9700_ACCESS_TOKEN_TRANSPORT": True,
    "COMPLIANT_BCP_RFC9700_AUTHZ_RESPONSE_ISS": True,
    "COMPLIANT_BCP_RFC9700_TOKEN_STORAGE": True,
    "REFRESH_TOKEN_REUSE_PROTECTION": True,
    "REFRESH_TOKEN_EXPIRE_SECONDS": 30 * 24 * 3600,
    "DCR_REGISTRATION_TOKEN_EXPIRE_SECONDS": 3600,
    "DCR_ENABLED": True,
    "DCR_REGISTRATION_PERMISSION_CLASSES": (
        "agent_access.oauth.permissions.ClubAdminOrGameMasterDCRPermission",
    ),
    "OAUTH2_PROTECTED_RESOURCE_NAME": f"{APP_NAME} MCP",
    # Redirect URI validation
    "ALLOW_URI_WILDCARDS": False,
    "ALLOW_LOCALHOST_LOOPBACK": DEBUG,
    "ALLOWED_REDIRECT_URI_SCHEMES": ["https"] if not DEBUG else ["http", "https"],
}
OAUTH2_PROVIDER_APPLICATION_MODEL = "oauth2_provider.Application"

if DEMO_MODE:
    # Host-only cookies: a shared parent domain would leak demo cookies to the live site.
    if SESSION_COOKIE_DOMAIN or CSRF_COOKIE_DOMAIN:
        raise RuntimeError("Demo mode needs host-only cookies. Unset the cookie domain settings.")
    MAILERS = {"default": {"BACKEND": "mail.backends.DisabledBackend", "OPTIONS": {}}}
    MAIL_ENABLED = False
    SESSION_COOKIE_NAME = "demo_sessionid"
    CSRF_COOKIE_NAME = "demo_csrftoken"
    SESSION_COOKIE_AGE = DEMO_MAX_HOURS * 3600
    DATA_UPLOAD_MAX_MEMORY_SIZE = DEMO_MAX_BODY_BYTES
    # Assumes the default SQLite page size of 4096 bytes: 256 pages per MB.
    DATABASES["default"]["OPTIONS"]["init_command"] += (
        f" PRAGMA max_page_count={DEMO_MAX_DB_MB * 256};"
    )

# Log each request slower than this many milliseconds. 0 turns the log off.
SLOW_REQUEST_MS = int(os.environ.get("SLOW_REQUEST_MS", "1000"))

# Warnings and errors from every module reach the console, so the server log shows them.
# The club transfer log also keeps its INFO lines. It does not propagate, so no line prints twice.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {
        "mail.hooks_transfer": {"handlers": ["console"], "level": "INFO", "propagate": False}
    },
}

# Optional mail heartbeat: the mail worker sends a plain GET to this URL. Empty means off.
MAIL_HEARTBEAT_URL = os.environ.get("MAIL_HEARTBEAT_URL", "").strip()
