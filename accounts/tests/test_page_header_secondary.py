import pathlib
import re

import pytest

pytestmark = pytest.mark.story("U392")

ROOT = pathlib.Path(__file__).resolve().parents[2]
SKIP = (".venv", "node_modules", "site-packages")
STRING_LIST = re.compile(r"""secondary\s*=\s*['"]\s*\[""")


def test_no_template_passes_secondary_as_text():
    """`secondary` must be a list from the view, never a quoted string like '[...]'."""
    bad = []
    for path in ROOT.rglob("*.html"):
        parts = path.relative_to(ROOT).parts
        if "templates" not in parts or any(p in SKIP for p in parts):
            continue
        for number, line in enumerate(path.read_text().splitlines(), 1):
            if STRING_LIST.search(line):
                bad.append(f"{path.relative_to(ROOT)}:{number}")
    assert not bad, f"secondary passed as text: {bad}"
