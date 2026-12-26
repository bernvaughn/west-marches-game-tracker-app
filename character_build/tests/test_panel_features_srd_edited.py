"""The sheet features panel marks an edited SRD feature (U719)."""

import pytest
from django.template.loader import render_to_string

from character_build import panel_features

pytestmark = pytest.mark.story("U719")


def test_panel_template_shows_mark_and_sentence():
    view = panel_features.FeatureView(
        name="Rage", level=1, description="", is_srd=True, srd_edited=True, level_label="Level 1"
    )
    html = render_to_string(
        "character_build/_panel_features.html",
        {
            "groups": [{"key": "always", "title": "Always on", "count": 1, "features": [view]}],
            "show_srd_credit": True,
            "srd_credits": [],
            "srd_has_edits": True,
        },
    )
    assert "SRD, edited" in html
    assert "This club has changed some of these entries." in html


@pytest.mark.django_db
def test_context_flags_edited_feature_and_feat(club, character, login, player):
    from django.urls import reverse

    from character_options.models import CharacterClass, OptionFeature

    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    character.class_option = fighter
    character.level = 5
    character.save()
    feature = OptionFeature.objects.create(
        club=club, character_class=fighter, name="Rage", level=1, is_srd=True
    )
    url = reverse("characters:detail", args=[club.slug, character.pk])
    html = login(player).get(url).content.decode()
    assert "SRD, edited" not in html
    OptionFeature.objects.filter(pk=feature.pk).update(srd_edited=True)
    html = login(player).get(url).content.decode()
    assert "SRD, edited" in html
    assert "This club has changed some of these entries." in html
