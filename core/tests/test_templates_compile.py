"""Every project template must compile."""

from pathlib import Path

import pytest
from django.template import engines


@pytest.mark.story("U772")
def test_every_template_compiles():
    engine = engines["django"]
    broken = []
    for folder in engine.template_dirs:
        for path in sorted(Path(folder).rglob("*.html")):
            if ".venv" in path.parts or "site-packages" in path.parts:
                continue
            try:
                engine.from_string(path.read_text())
            except Exception as exc:
                broken.append(f"{path}: {exc}")
    assert not broken, "Templates that do not compile:\n" + "\n".join(broken)


@pytest.mark.story("U772")
def test_no_multi_line_brace_hash_comments():
    """A {# #} comment must end on its own line, or the text shows on the page."""
    engine = engines["django"]
    found = []
    for folder in engine.template_dirs:
        for path in sorted(Path(folder).rglob("*.html")):
            if ".venv" in path.parts or "site-packages" in path.parts:
                continue
            for number, line in enumerate(path.read_text().splitlines(), 1):
                if "{#" in line and "#}" not in line.split("{#")[-1]:
                    found.append(f"{path}:{number}")
    assert not found, "Use {% comment %} for multi-line comments:\n" + "\n".join(found)
