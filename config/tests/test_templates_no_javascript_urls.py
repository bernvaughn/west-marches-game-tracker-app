"""Static scan of templates for javascript: URLs.

The site serves ``Content-Security-Policy: script-src 'self'`` (see
``config/settings.py``), so ``javascript:`` URLs in ``href`` or ``src``
attributes are blocked in production. This test scans all project templates
statically and fails with a ``file:line`` list when it finds any.

It walks every ``*.html`` under ``BASE_DIR/templates`` and each project
app's ``BASE_DIR/<app>/templates`` directory (third-party templates are
never scanned).
"""

import re
from pathlib import Path

import pytest
from django.conf import settings

# Match href="javascript:..." or src="javascript:..." (case-insensitive, allows whitespace)
_JAVASCRIPT_URL_RE = re.compile(r'(?:href|src)\s*=\s*["\']\s*javascript:', re.IGNORECASE)


def _strip_template_marks(source):
    """Remove Django comments and verbatim blocks so they are not scanned."""
    # Remove {% verbatim %}...{% endverbatim %}
    pattern = r"{% verbatim %}.*?{% endverbatim %}"
    source = re.sub(pattern, lambda m: "\n" * m.group(0).count("\n"), source, flags=re.DOTALL)
    # Remove {% comment %}...{% endcomment %}
    pattern = r"{% comment %}.*?{% endcomment %}"
    source = re.sub(pattern, lambda m: "\n" * m.group(0).count("\n"), source, flags=re.DOTALL)
    # Remove {# ... #}
    pattern = r"{#.*?#}"
    source = re.sub(pattern, lambda m: "\n" * m.group(0).count("\n"), source, flags=re.DOTALL)
    return source


def scan_source(source, filename):
    """Return a list of ``filename:line: problem`` strings for one template."""
    source = _strip_template_marks(source)
    lines = source.splitlines()
    problems = []
    for i, line in enumerate(lines):
        if _JAVASCRIPT_URL_RE.search(line):
            problems.append(f"{filename}:{i + 1}: javascript: URL in href or src attribute")
    return problems


def _iter_template_files():
    """Yield every project ``*.html`` template.

    Only project templates are scanned: ``BASE_DIR/templates`` plus each
    top-level ``BASE_DIR/<app>/templates`` dir. Hidden dirs (such as a
    ``.venv`` inside the repo) are skipped, so third-party templates in
    ``site-packages`` are never scanned.
    """
    base = Path(settings.BASE_DIR)
    roots = [base / "templates"]
    for child in sorted(base.iterdir()):
        if child.name.startswith(".") or child.name in {"node_modules", "templates"}:
            continue
        if child.is_dir() and (child / "templates").is_dir():
            roots.append(child / "templates")
    for root in roots:
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.html")):
            if path.is_file():
                yield path


def _all_javascript_url_problems():
    problems = []
    for path in _iter_template_files():
        rel = path.relative_to(settings.BASE_DIR)
        problems.extend(scan_source(path.read_text(encoding="utf-8"), str(rel)))
    return problems


def test_scanner_flags_javascript_url():
    """Self-test: the scanner must flag javascript: URLs and not flag
    stripped-out comments or verbatim blocks."""
    source = (
        '{# <a href="javascript:hidden()">hidden</a> #}\n'
        '{% verbatim %}<a href="javascript:also_hidden()">hidden</a>{% endverbatim %}\n'
        '<a href="javascript:alert(1)">bad</a>\n'
        '<img src="javascript:steal()">bad2\n'
        '<a href="/home">good</a>\n'
    )
    problems = scan_source(source, "fake.html")
    assert len(problems) == 2
    assert "fake.html:3: javascript: URL in href or src attribute" in problems
    assert "fake.html:4: javascript: URL in href or src attribute" in problems


def test_scanner_keeps_line_numbers_after_multiline_comment():
    """Stripped multi-line comments must not shift the reported line."""
    source = "{% comment %}\none\ntwo\n{% endcomment %}\n<a href=\"javascript:x()\">bad</a>"
    assert scan_source(source, "fake.html") == [
        "fake.html:5: javascript: URL in href or src attribute"
    ]


def test_only_project_templates_are_scanned():
    """Third-party templates (Django admin, site-packages) are out of scope."""
    base = Path(settings.BASE_DIR).resolve()
    paths = list(_iter_template_files())
    assert paths, "expected to find project templates"
    for path in paths:
        resolved = path.resolve()
        assert resolved.is_relative_to(base), resolved
        assert "site-packages" not in resolved.parts, resolved
        assert not any(part.startswith(".") for part in resolved.relative_to(base).parts), resolved


def test_templates_have_no_javascript_urls():
    """No template may contain a javascript: URL while the CSP is
    script-src 'self'."""
    problems = _all_javascript_url_problems()
    if problems:
        problems.sort()
        pytest.fail(
            "CSP (script-src 'self') blocks javascript: URLs. Found in templates:\n"
            + "\n".join(problems)
        )