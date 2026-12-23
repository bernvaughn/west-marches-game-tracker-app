"""Run axe-core rules in a Playwright page, with the vendored script."""

import functools
from pathlib import Path

import pytest

AXE_PATH = Path(__file__).parent / "vendor" / "axe-core" / "axe.min.js"

_RUN = """rules => axe.run(document, {
  runOnly: {type: 'rule', values: rules}, resultTypes: ['violations']
}).then(r => r.violations)"""


@functools.cache
def _axe_source():
    return AXE_PATH.read_text(encoding="utf-8")


def axe_violations(page, rules):
    """Return the axe violations of ``rules`` (rule ids) for the current page."""
    rules = list(rules)
    if not rules:
        raise ValueError("axe_violations needs at least one rule id")
    if page.evaluate("() => typeof window.axe") != "object":
        page.evaluate(_axe_source())
    return page.evaluate(_RUN, rules)


def assert_no_axe_violations(page, rules):
    """Fail with the rule id, target and HTML of each violating node."""
    lines = [
        f"{v['id']} {' '.join(str(t) for t in node['target'])} {node['html']}"
        for v in axe_violations(page, rules)
        for node in v["nodes"]
    ]
    if lines:
        pytest.fail("axe violations:\n" + "\n".join(lines), pytrace=False)
