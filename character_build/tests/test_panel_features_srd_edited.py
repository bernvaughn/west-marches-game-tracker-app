"""The sheet features panel marks an edited SRD feature (U719)."""

import pytest
from django.template.loader import render_to_string

from character_build import panel_features

pytestmark = pytest.mark.story("U719")


def test_panel_template_shows_mark_and_sentence():
    view = panel_features.FeatureView(
        name="Rage", level=1, description="", is_srd=True, srd_edited=True, level_label="Level 1"
    )
    group = panel_features.Group("Fighter", "Class", [view])
    html = render_to_string(
        "character_build/_panel_features.html",
        {"groups": [group], "show_srd_credit": True, "srd_credits": [], "srd_has_edits": True},
    )
    assert "SRD, edited" in html
    assert "This club has changed some of these entries." in html
