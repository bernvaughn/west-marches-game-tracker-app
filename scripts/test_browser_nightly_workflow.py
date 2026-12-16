"""Checks for the nightly browser workflow. Reads the YAML as text (no PyYAML)."""

import re
from pathlib import Path

import pytest

WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "browser-nightly.yml"


def _text():
    return WORKFLOW.read_text()


def _block(name):
    """Return the lines indented under a top-level `name:` key."""
    lines = _text().splitlines()
    start = lines.index(f"{name}:")
    block = []
    for line in lines[start + 1 :]:
        if line and not line.startswith(" "):
            break
        block.append(line)
    return block


def _child_keys(block):
    keys = set()
    for line in block:
        match = re.match(r"^ {2}([A-Za-z_-]+):", line)
        if match:
            keys.add(match.group(1))
    return keys


@pytest.mark.story("U502")
def test_triggers_are_schedule_and_dispatch_only():
    block = _block("on")
    assert _child_keys(block) == {"schedule", "workflow_dispatch"}
    assert any(line.strip() == '- cron: "0 4 * * *"' for line in block)


@pytest.mark.story("U502")
def test_run_step_selects_browser_marker():
    runs = [line for line in _text().splitlines() if "uv run pytest" in line and line.strip() != ""]
    assert len(runs) == 1
    assert "-m browser" in runs[0]


@pytest.mark.story("U502")
def test_job_installs_chromium_with_limits():
    text = _text()
    assert "playwright install --with-deps chromium" in text
    assert "timeout-minutes:" in text
    assert _child_keys(_block("permissions")) == {"contents"}
    assert [line.strip() for line in _block("permissions") if line.strip()] == ["contents: read"]
    assert re.search(r"if: failure\(\)\s*\n\s*uses: actions/upload-artifact@", text)
