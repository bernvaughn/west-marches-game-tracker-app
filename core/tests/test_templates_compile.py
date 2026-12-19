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
