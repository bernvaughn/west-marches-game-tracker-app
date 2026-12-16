"""Tests for deploy configuration files: systemd unit, Caddyfile, env example."""

import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
DEPLOY_DIR = REPO_ROOT / "deploy"


def test_systemd_unit():
    """Test that downtime.service has all required keys and correct binding."""
    service_path = DEPLOY_DIR / "downtime.service"
    assert service_path.exists(), f"Missing {service_path}"

    content = service_path.read_text()

    # Required keys from spec
    required_keys = [
        "User=deploy",
        "Group=deploy",
        "WorkingDirectory=/srv/app",
        "EnvironmentFile=/etc/downtime.env",
        "ExecStart=/srv/app/.venv/bin/gunicorn config.wsgi:application"
        " --workers 2 --bind 127.0.0.1:8000 --timeout 30 --access-logfile -",
        "Restart=always",
        "RestartSec=2",
        "After=network.target",
        "WantedBy=multi-user.target",
        "NoNewPrivileges=yes",
        "PrivateTmp=yes",
        "ProtectSystem=strict",
        "ProtectHome=yes",
        "ReadWritePaths=/var/lib/downtime",
        "ProtectKernelTunables=yes",
        "ProtectControlGroups=yes",
    ]

    for key in required_keys:
        assert key in content, f"Missing required key: {key}"

    # Must bind to 127.0.0.1:8000
    assert "127.0.0.1:8000" in content, "Must bind to 127.0.0.1:8000"

    # Must NOT have 0.0.0.0 anywhere
    assert "0.0.0.0" not in content, "Must not bind to 0.0.0.0"

    # Verify sections exist
    assert "[Unit]" in content
    assert "[Service]" in content
    assert "[Install]" in content


def test_mail_systemd_unit():
    """Test that downtime-mail.service has all required keys and correct paths."""
    service_path = DEPLOY_DIR / "downtime-mail.service"
    assert service_path.exists(), f"Missing {service_path}"

    content = service_path.read_text()

    # Required keys from spec
    required_keys = [
        "User=deploy",
        "Group=deploy",
        "WorkingDirectory=/srv/app",
        "EnvironmentFile=/etc/downtime.env",
        "ExecStart=/srv/app/.venv/bin/python manage.py mail_worker",
        "Type=simple",
        "Restart=always",
        "RestartSec=5",
        "StandardOutput=journal",
        "StandardError=journal",
        "After=network.target",
        "WantedBy=multi-user.target",
    ]

    for key in required_keys:
        assert key in content, f"Missing required key in mail unit: {key}"

    assert not (DEPLOY_DIR / "downtime-mail.timer").exists()

    # Must NOT have /opt/downtime anywhere
    assert "/opt/downtime" not in content, "Must not reference /opt/downtime"
    # Must NOT have uv in ExecStart
    assert "uv run" not in content, "Must not use uv in ExecStart"

    # Verify sections exist
    assert "[Unit]" in content
    assert "[Service]" in content
    assert "[Install]" in content


def test_caddyfile():
    """Test that Caddyfile has correct structure and no security headers."""
    caddy_path = DEPLOY_DIR / "Caddyfile"
    assert caddy_path.exists(), f"Missing {caddy_path}"

    content = caddy_path.read_text()

    # Strip comments for structural checks
    lines = content.splitlines()
    stripped = []
    for line in lines:
        line = line.strip()
        if line.startswith("#"):
            continue
        # Remove inline comments
        if "#" in line:
            line = line.split("#")[0].rstrip()
        if line:
            stripped.append(line)
    stripped_content = "\n".join(stripped)

    # Site address
    assert "app.downtimemarket.com" in stripped_content, "Missing site address"

    # encode zstd gzip
    assert "encode zstd gzip" in stripped_content, "Missing encode directive"

    # Static file handling with handle_path
    assert "handle_path /static/*" in stripped_content, "Missing handle_path /static/*"
    assert "root * /srv/app/staticfiles" in stripped_content, "Missing staticfiles root"
    assert "max-age=31536000, immutable" in stripped_content, "Missing Cache-Control header"
    assert "file_server" in stripped_content, "Missing file_server directive"

    # Reverse proxy to gunicorn
    assert "reverse_proxy 127.0.0.1:8000" in stripped_content, (
        "Missing reverse_proxy to 127.0.0.1:8000"
    )

    # Must NOT have security headers (Django sets them)
    forbidden_headers = [
        "Strict-Transport-Security",
        "X-Frame-Options",
        "Content-Security-Policy",
        "X-Content-Type-Options",
        "Referrer-Policy",
    ]
    for header in forbidden_headers:
        assert header not in content, f"Caddyfile must not set {header} (Django handles it)"

    # Required comments
    assert "read access to /srv/app/staticfiles" in content, (
        "Missing permission comment for staticfiles"
    )
    assert "execute access on /srv/app" in content, "Missing permission comment for /srv/app"
    assert "caddy validate" in content, "Missing install comment with caddy validate"
    assert "systemctl reload caddy" in content, (
        "Missing install comment with systemctl reload caddy"
    )


def test_env_example():
    """Test that downtime.env.example has the five variables and no real secrets."""
    env_path = DEPLOY_DIR / "downtime.env.example"
    assert env_path.exists(), f"Missing {env_path}"

    content = env_path.read_text()

    # Parse non-comment KEY=VALUE lines
    vars_found = {}
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            key, value = line.split("=", 1)
            vars_found[key.strip()] = value.strip()

    # Exactly eight required variables (5 original + 3 email)
    required_vars = {
        "DJANGO_SECRET_KEY",
        "DJANGO_ALLOWED_HOSTS",
        "DATABASE_PATH",
        "RATELIMIT_TRUST_XFF",
        "TIME_ZONE",
        "RESEND_API_KEY",
        "RESEND_WEBHOOK_SECRET",
        "EMAIL_FROM",
    }
    assert set(vars_found.keys()) == required_vars, (
        f"Expected {required_vars}, got {set(vars_found.keys())}"
    )

    # Each variable appears in config/settings.py
    settings_path = REPO_ROOT / "config" / "settings.py"
    settings_text = settings_path.read_text()
    for var_name in required_vars:
        assert var_name in settings_text, f"{var_name} not read in config/settings.py"

    # No real secrets - values should be placeholders
    assert vars_found["DJANGO_SECRET_KEY"] == "replace-me-with-a-long-random-value", (
        "Secret key should be placeholder"
    )
    assert vars_found["DJANGO_ALLOWED_HOSTS"] == "app.downtimemarket.com", (
        "ALLOWED_HOSTS should be placeholder"
    )
    assert vars_found["DATABASE_PATH"] == "/var/lib/downtime/db.sqlite3", (
        "DATABASE_PATH should be placeholder"
    )
    assert vars_found["RATELIMIT_TRUST_XFF"] == "1", "RATELIMIT_TRUST_XFF should be placeholder"
    assert vars_found["TIME_ZONE"] == "UTC", "TIME_ZONE should be placeholder"
    assert vars_found["RESEND_API_KEY"] == "re_abcdefghijklmnop", (
        "RESEND_API_KEY should be placeholder"
    )
    assert vars_found["RESEND_WEBHOOK_SECRET"] == "whsec_abcdefghijklmnop", (
        "RESEND_WEBHOOK_SECRET should be placeholder"
    )
    assert vars_found["EMAIL_FROM"] == '"Downtime Market <noreply@downtimemarket.com>"', (
        "EMAIL_FROM should be placeholder"
    )

    # Commented key generator line
    assert "secrets.token_urlsafe(50)" in content, "Missing commented key generator line"


def _blocking_warnings(stderr):
    """Return the check lines that must fail the test: security and OAuth warnings."""
    return [
        line for line in stderr.splitlines() if "security.W" in line or "oauth2_provider.W" in line
    ]


def test_manage_check_deploy():
    """Test that manage.py check --deploy exits 0 with env example values."""
    env_path = DEPLOY_DIR / "downtime.env.example"
    content = env_path.read_text()

    # Parse env vars (ignore comments)
    env = {}
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip()

    # Replace placeholder secret key with a random 50-char string with many unique chars
    import secrets

    env["DJANGO_SECRET_KEY"] = secrets.token_urlsafe(50)[:50]

    # Use a temporary database path
    with tempfile.TemporaryDirectory() as tmpdir:
        env["DATABASE_PATH"] = str(Path(tmpdir) / "test.db")
        env["DJANGO_CACHE_LOCATION"] = str(Path(tmpdir) / "cache")

        # Minimal clean environment
        test_env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(Path.home()),
            "DJANGO_SETTINGS_MODULE": "config.settings",
            **env,
        }

        # Run manage.py check --deploy
        result = subprocess.run(
            [sys.executable, "manage.py", "check", "--deploy"],
            cwd=REPO_ROOT,
            env=test_env,
            capture_output=True,
            text=True,
            timeout=60,
        )

    # Exit code must be 0
    assert result.returncode == 0, (
        f"check --deploy failed with code {result.returncode}:"
        f"\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )

    # No security.* warnings should appear
    security_warnings = _blocking_warnings(result.stderr)
    assert not security_warnings, "Security warnings found:\n" + "\n".join(security_warnings)

    # Print any other warnings for visibility in test output
    other_warnings = [
        line for line in result.stderr.splitlines() if "W" in line and line not in security_warnings
    ]
    if other_warnings:
        print("Non-security warnings (listed in PR):")
        for w in other_warnings:
            print(f"  {w}")


@pytest.mark.story("U484")
def test_blocking_warnings_include_oauth_lines():
    sample = "?: (oauth2_provider.W006) Tokens are stored in plain text.\n?: (urls.W001) other"
    assert _blocking_warnings(sample) == [
        "?: (oauth2_provider.W006) Tokens are stored in plain text."
    ]


if __name__ == "__main__":
    # Allow running directly with pytest or python
    import pytest

    sys.exit(pytest.main([__file__, "-v"]))


def _app_block() -> str:
    text = (DEPLOY_DIR / "Caddyfile").read_text()
    start = text.index("\napp.downtimemarket.com {")
    end = text.index("\n}\n", start)
    return text[start:end]


@pytest.mark.story("U348")
def test_app_block_refuses_non_cloudflare_peers():
    block = _app_block()
    assert "import cloudflare-ips.caddy" in block
    route = block.index("route {")
    assert route < block.index("respond @not_cloudflare 403") < block.index("handle")


@pytest.mark.story("U348")
def test_app_block_uses_cloudflare_visitor_ip():
    block = _app_block()
    assert "header_up X-Forwarded-For {http.request.header.CF-Connecting-IP}" in block
    assert "reverse_proxy 127.0.0.1:8000" in block


@pytest.mark.story("U348")
def test_static_cache_headers_split_versioned_and_unversioned():
    block = _app_block()
    assert "@versioned query v=*" in block
    assert "@unversioned not query v=*" in block
    assert 'header @versioned Cache-Control "public, max-age=31536000, immutable"' in block
    assert 'header @unversioned Cache-Control "public, max-age=86400"' in block


@pytest.mark.story("U348")
def test_no_template_hard_codes_static_url():
    bad = []
    for path in REPO_ROOT.rglob("*.html"):
        if any(part in {".venv", "node_modules", "staticfiles", ".git"} for part in path.parts):
            continue
        text = path.read_text()
        if 'src="/static/' in text or 'href="/static/' in text:
            bad.append(str(path.relative_to(REPO_ROOT)))
    assert not bad, f"Use {{% static %}} so URLs carry ?v=: {bad}"
