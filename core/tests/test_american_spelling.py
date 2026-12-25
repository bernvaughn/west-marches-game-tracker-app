"""Text that people see uses American spelling.

Code names (model, field, URL and CSS names), comments, docstrings and tests are skipped.
To fix a hit, change the visible text. If a hit is an old value that code must still match,
add the exact string to ALLOWED with a reason.
"""

import ast
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

WORDS = (
    r"armour|rumour|favourite|colour|honour|neighbour|centre|grey|defence|licence|travelling|"
    r"traveller|jewellery|flavour|behaviour|humour|labour|harbour|levelling|labelled|"
    r"modelling|cancelled|cancelling|theatre|metre|burnt|"
    r"(?:organis|recognis|normalis|authoris|initialis)(?:e|es|ed|ing|ation|ations)"
)
# A word counts only when nothing code-like touches it.
BRITISH = re.compile(rf"(?<![\w\-:/.`])(?:{WORDS})s?(?![\w\-:/.`])", re.IGNORECASE)

# file path -> {exact string: reason}
ALLOWED: dict[str, dict[str, str]] = {
    "starting_equipment/management/commands/fix_american_spelling.py": {
        '"Holds the 2014 style starting kits, with weapon and armour choices and small coin "': (
            "Old saved value that the catch-up matches"
        ),
        '\'Change "armour" to "armor" in the saved 2014 template description. \'': (
            "Help text that names the old word"
        ),
    },
    "starting_equipment/management/commands/fix_srd_prices_and_2014_kits.py": {
        '"Holds the 2014 style starting kits, with weapon and armour choices and small coin "': (
            "Old saved value that the catch-up matches"
        ),
    },
}

SKIP_DIRS = {".venv", "node_modules", "tests", "migrations", "scripts", "site-packages", "docs"}
NON_VISIBLE_ATTRS = re.compile(
    r"""\s(?:id|class|for|name|href|src|action|data-[\w-]+|hx-[\w-]+|aria-labelledby|"""
    r"""aria-controls|aria-describedby)\s*=\s*(?:"[^"]*"|'[^']*')"""
)


def _hits(text: str) -> list[str]:
    return [m.group(0) for m in BRITISH.finditer(text)]


def _template_visible(source: str) -> str:
    """Return the template text a person can see, with code parts removed."""
    source = re.sub(r"\{% comment.*?\{% endcomment %\}", " ", source, flags=re.S)
    source = re.sub(r"\{% verbatim %\}.*?\{% endverbatim %\}", " ", source, flags=re.S)
    source = re.sub(r"\{#.*?#\}", " ", source, flags=re.S)
    source = re.sub(r"\{\{.*?\}\}", " ", source, flags=re.S)
    source = re.sub(r"<script\b.*?</script>", " ", source, flags=re.S | re.I)
    source = re.sub(r"<style\b.*?</style>", " ", source, flags=re.S | re.I)

    def tag_strings(match):
        if re.match(
            r"\{%-?\s*(?:if|elif|else|for|url|load|extends|block|cycle|ifchanged)\b", match.group(0)
        ):
            return " "
        return " ".join(re.findall(r"\"[^\"]*\"|'[^']*'", match.group(0)))

    source = re.sub(r"\{%.*?%\}", tag_strings, source, flags=re.S)
    return NON_VISIBLE_ATTRS.sub(" ", source)


def _python_strings(source: str) -> list[tuple[int, str]]:
    tree = ast.parse(source)
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                docstrings.add(id(body[0].value))
    found = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docstrings
        ):
            text = node.value
            if " " in text or text[:1].isupper():
                found.append((node.lineno, text))
    return found


def _python_files():
    for path in sorted(ROOT.glob("*/**/*.py")):
        rel = path.relative_to(ROOT)
        if SKIP_DIRS & set(rel.parts) or path.name.startswith("test_"):
            continue
        if path.name == "conftest.py":
            continue
        yield path


def _template_files():
    for path in sorted(ROOT.glob("**/templates/**/*.html")):
        rel = path.relative_to(ROOT)
        if SKIP_DIRS - {"tests"} & set(rel.parts):
            continue
        yield path


def _allowed(path: Path, text: str) -> bool:
    return text in ALLOWED.get(str(path.relative_to(ROOT)), {})


def scan_template(source: str) -> list[str]:
    return _hits(_template_visible(source))


def scan_python(source: str) -> list[tuple[int, str]]:
    return [(n, w) for n, text in _python_strings(source) for w in _hits(text)]


@pytest.mark.story("U1531")
def test_templates_use_american_spelling():
    found = []
    for path in _template_files():
        for word in scan_template(path.read_text()):
            found.append(f"{path.relative_to(ROOT)}: {word}")
    assert not found, _message(found)


@pytest.mark.story("U1531")
def test_python_strings_use_american_spelling():
    found = []
    for path in _python_files():
        source = path.read_text()
        lines = source.splitlines()
        for number, word in scan_python(source):
            if _allowed(path, lines[number - 1].strip()):
                continue
            found.append(f"{path.relative_to(ROOT)}:{number}: {word}")
    assert not found, _message(found)


@pytest.mark.story("U1531")
def test_changelog_summaries_use_american_spelling():
    found = []
    for path in sorted((ROOT / "changelog" / "entries").glob("*.toml")):
        summary = tomllib.loads(path.read_text()).get("summary", "")
        found += [f"{path.relative_to(ROOT)}: {word}" for word in _hits(summary)]
    assert not found, _message(found)


def _message(found: list[str]) -> str:
    return (
        "British spelling in text that people see. Use American spelling "
        "(see AGENTS.md). If the string must match old data, add it to ALLOWED.\n"
        + "\n".join(found)
    )


@pytest.mark.story("U1531")
def test_scanner_finds_template_text_and_include_arguments():
    assert scan_template("<p>Pick a rumour</p>") == ["rumour"]
    assert scan_template('{% include "x.html" with title="Rumour board" %}') == ["Rumour"]
    assert scan_template('<img alt="Armour" src="a.png">') == ["Armour"]


@pytest.mark.story("U1531")
def test_scanner_finds_python_labels():
    assert scan_python('label = "Favourite colour"') == [(1, "Favourite"), (1, "colour")]


@pytest.mark.story("U1531")
def test_scanner_skips_code_names_comments_and_variables():
    assert scan_template('<div class="rumour-card" id="rumour_1">{{ rumour.title }}</div>') == []
    assert scan_template("{# rumour #}{% comment %}armour{% endcomment %}") == []
    assert scan_template('<a href="/c/rumours/">{% url "todo:rumours" %}</a>') == []
    assert scan_python('"""Rumour docs."""\nkey = "rumour"\n# colour\n') == []
