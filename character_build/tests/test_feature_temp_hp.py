"""The feature row shows the worked temp HP."""

from types import SimpleNamespace

import pytest

from character_build.build import FeatureRow
from character_build.feature_numbers import for_row, temp_hp_gain
from character_build.tests.test_feature_numbers import feature, state

STORY = "U851"


def temp(**kw):
    return {"id": "t1", "target": "temp_hp", "amount": "proficiency_times", "value": 2, **kw}


def row(feat):
    return FeatureRow(
        feature=feat,
        feat=None,
        source_kind="class",
        source_name="",
        level=1,
        name="X",
        description="",
    )


@pytest.mark.story(STORY)
def test_sheet_line_at_level_5():
    f = feature(effects=[temp()])
    result = for_row(row(f), state([(1, 5)]))
    assert result.level_text == "Temp HP 6 (2 x Proficiency bonus)"
    assert result.level_values["Temp HP"] == 6


@pytest.mark.story(STORY)
def test_two_effects_add_up():
    f = feature(effects=[temp(), temp(id="t2", amount="fixed", value=3)])
    assert temp_hp_gain(f, 3) == (9, "Temp HP 9 (2 x Proficiency bonus + 3)")


@pytest.mark.story(STORY)
def test_no_temp_hp_effect():
    assert temp_hp_gain(SimpleNamespace(effects=[{"target": "max_hp"}]), 3) == (0, "")
