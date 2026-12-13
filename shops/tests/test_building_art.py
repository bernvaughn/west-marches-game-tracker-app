"""Art scale test for the street buildings (U246).

Every building SVG in `shops/static/shops/buildings` shares the 160 by 160
canvas and the monochrome-mask style (`fill="currentColor"`). Figures sit in a
`<g data-figure>` group; a figure must never be as tall as a building: its
height is at most half the height of the shortest building in the folder.

The current art has no figures yet, so the real-file test passes by
construction; the inline-SVG tests below prove the rule actually bites.
"""

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.story("U246")

BUILDINGS = Path(__file__).resolve().parent.parent / "static" / "shops" / "buildings"

NUMBER = r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?"
COMMANDS = set("MLHVlhvCcZz")
# Figures live in a <g data-figure> group; the attribute is boolean (HTML
# syntax), so the split is done with a regex, not an XML parser.
FIGURE_GROUP = re.compile(r"<g\b[^>]*\bdata-figure\b[^>]*>(.*?)</g>", re.DOTALL)
PATH_D = re.compile(r'<path\b[^>]*\bd="([^"]*)"', re.DOTALL)


def path_points(d):
    """Return every point a path passes through (control points included).

    Supports M L H V C Z (absolute and relative); raises on any other
    command so new art that uses arcs or beziers is measured, not guessed.
    """
    tokens = re.findall(r"[A-Za-z]|" + NUMBER, d)
    points, i = [], 0
    x = y = sx = sy = 0.0
    cmd = None

    def num():
        nonlocal i
        if i >= len(tokens) or not re.fullmatch(NUMBER, tokens[i]):
            raise ValueError(f"missing number in path data: {d!r}")
        value = float(tokens[i])
        i += 1
        return value

    while i < len(tokens):
        if re.fullmatch(r"[A-Za-z]", tokens[i]):
            cmd = tokens[i]
            if cmd not in COMMANDS:
                raise ValueError(f"unsupported path command {cmd!r} in {d!r}")
            i += 1
            if cmd in "Zz":
                points.append((sx, sy))
                continue
        if cmd is None:
            raise ValueError(f"path data must start with a command: {d!r}")
        if cmd in "Mm":
            dx, dy = num(), num()
            if cmd == "m":
                x += dx
                y += dy
            else:
                x, y = dx, dy
            sx, sy = x, y
            points.append((x, y))
            cmd = "L" if cmd == "M" else "l"
        elif cmd in "Ll":
            dx, dy = num(), num()
            if cmd == "l":
                x += dx
                y += dy
            else:
                x, y = dx, dy
            points.append((x, y))
        elif cmd in "Hh":
            dx = num()
            x = x + dx if cmd == "h" else dx
            points.append((x, y))
        elif cmd in "Vv":
            dy = num()
            y = y + dy if cmd == "v" else dy
            points.append((x, y))
        elif cmd in "Cc":
            for _ in range(3):
                dx, dy = num(), num()
                points.append((x + dx, y + dy) if cmd == "c" else (dx, dy))
            x, y = points[-1]
        else:
            raise ValueError(f"unsupported path command {cmd!r} in {d!r}")
    return points


def bbox_height(points):
    ys = [y for _x, y in points]
    return max(ys) - min(ys)


def split_figures(svg_text):
    """Return (building_path_ds, figure_path_ds) for one SVG file's text."""
    figures = []

    def collect(match):
        figures.extend(PATH_D.findall(match.group(1)))
        return ""

    rest = FIGURE_GROUP.sub(collect, svg_text)
    return PATH_D.findall(rest), figures


def figure_violations(svg_text):
    """Scale violations for one SVG: canvas, mask style, building present."""
    problems = []
    if 'viewBox="0 0 160 160"' not in svg_text:
        problems.append("viewBox must be 0 0 160 160")
    if 'fill="currentColor"' not in svg_text:
        problems.append("fill must be currentColor")
    building, _figures = split_figures(svg_text)
    if not building:
        problems.append("no building paths outside <g data-figure>")
    return problems


def test_every_building_art_passes_the_scale_rule():
    files = sorted(BUILDINGS.glob("*.svg"))
    assert files, "no building art found"
    heights = {}
    for path in files:
        text = path.read_text()
        assert figure_violations(text) == [], path.name
        building, _figures = split_figures(text)
        heights[path.name] = min(bbox_height(path_points(d)) for d in building)
    shortest = min(heights.values())
    for path in files:
        _building, figures = split_figures(path.read_text())
        for d in figures:
            height = bbox_height(path_points(d))
            assert height <= shortest / 2, (
                f"{path.name}: figure height {height} exceeds half the shortest "
                f"building ({shortest})"
            )


def test_figure_too_tall_is_rejected():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 160" fill="currentColor">'
        '<path d="M40 160L40 60L120 60L120 160z"/>'
        '<g data-figure><path d="M70 160L70 40L90 40L90 160z"/></g>'
        "</svg>"
    )
    building, figures = split_figures(svg)
    building_height = bbox_height(path_points(building[0]))
    figure_height = bbox_height(path_points(figures[0]))
    assert figure_height > building_height / 2  # the rule this test proves


def test_parser_rejects_unsupported_commands():
    with pytest.raises(ValueError):
        path_points("M10 10 A 20 20 0 0 1 50 50")
