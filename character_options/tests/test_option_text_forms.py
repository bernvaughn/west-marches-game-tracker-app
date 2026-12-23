"""Admin forms for the plain line, the rule in short and Good first pick (U944)."""

import pytest
from django.urls import reverse

from character_build.deck import build_deck
from character_build.option_cards import card_options
from character_options.forms_features import FeatureOptionForm
from character_options.models import CharacterClass, Feat, FeatureOption, OptionFeature, Subclass
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features

pytestmark = [pytest.mark.django_db, pytest.mark.story("U944")]

TEXT = {"plain_line": "  Quick on your feet.  ", "rule_label": "  +1 AC  ", "good_first_pick": "on"}
LONG_LINE = "Keep the plain line to 160 characters or fewer."
LONG_RULE = "Keep the rule in short to 40 characters or fewer."


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


def _feat_url(club, feat):
    return reverse("character_options:feat_edit", args=[club.slug, feat.pk])


def _subclass_url(club, sub):
    return reverse(
        "character_options:subclass_edit", args=[club.slug, sub.character_class_id, sub.pk]
    )


def _feature(club, fighter, **kw):
    kw.setdefault("choice_kind", "option")
    return OptionFeature.objects.create(club=club, character_class=fighter, name="Style", **kw)


def _opt_url(name, club, fighter, feature, *args):
    return reverse(
        f"character_options:feature_{name}",
        args=[club.slug, "classes", fighter.pk, feature.pk, *args],
    )


def test_feat_saves_stripped_values(club, club_admin, login):
    feat = Feat.objects.create(club=club, name="Alert", category="origin")
    resp = login(club_admin).post(
        _feat_url(club, feat), {"name": "Alert", "category": "origin", **TEXT}
    )
    assert resp.status_code == 302
    feat.refresh_from_db()
    assert (feat.plain_line, feat.rule_label, feat.good_first_pick) == (
        "Quick on your feet.",
        "+1 AC",
        True,
    )


def test_subclass_saves_stripped_values(club, club_admin, login, fighter):
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Champion")
    resp = login(club_admin).post(_subclass_url(club, sub), {"name": "Champion", **TEXT})
    assert resp.status_code == 302
    sub.refresh_from_db()
    assert (sub.plain_line, sub.rule_label, sub.good_first_pick) == (
        "Quick on your feet.",
        "+1 AC",
        True,
    )


def test_feature_option_add_and_edit(club, club_admin, login, fighter):
    feature = _feature(club, fighter)
    c = login(club_admin)
    c.post(_opt_url("option_add", club, fighter, feature), {"name": "Duel", **TEXT})
    opt = FeatureOption.objects.get(feature=feature)
    assert (opt.plain_line, opt.rule_label, opt.good_first_pick) == (
        "Quick on your feet.",
        "+1 AC",
        True,
    )
    c.post(
        _opt_url("option_edit", club, fighter, feature, opt.pk), {"name": "Duel", "plain_line": ""}
    )
    opt.refresh_from_db()
    assert not opt.good_first_pick
    assert opt.plain_line == ""


def test_srd_flag_ignores_the_new_fields(club, club_admin, login):
    seed_default_options(club)
    seed_srd_features(club, apply=True)
    feat = Feat.objects.for_club(club).filter(is_srd=True).first()
    sub = Subclass.objects.for_club(club).filter(is_srd=True).first()
    c = login(club_admin)
    c.post(
        _feat_url(club, feat),
        {
            "name": feat.name,
            "edition": feat.edition,
            "category": feat.category,
            "prerequisite": feat.prerequisite,
            "description": feat.description,
            **TEXT,
        },
    )
    c.post(
        _subclass_url(club, sub),
        {"name": sub.name, "edition": sub.edition, "description": sub.description, **TEXT},
    )
    feat.refresh_from_db()
    sub.refresh_from_db()
    assert feat.good_first_pick and sub.good_first_pick
    assert not feat.srd_edited and not sub.srd_edited
    c.post(
        _feat_url(club, feat),
        {
            "name": feat.name,
            "edition": feat.edition,
            "category": feat.category,
            "prerequisite": feat.prerequisite,
            "description": feat.description + " More.",
        },
    )
    feat.refresh_from_db()
    assert feat.srd_edited


def test_length_limits_give_a_clear_error(club, club_admin, login, fighter):
    feat = Feat.objects.create(club=club, name="Alert", category="origin")
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Champion")
    c = login(club_admin)
    bad = {"plain_line": "x" * 161, "rule_label": "y" * 41}
    for target, data in (
        (_feat_url(club, feat), {"name": "Alert", "category": "origin"}),
        (_subclass_url(club, sub), {"name": "Champion"}),
    ):
        html = c.post(target, {**data, **bad}).content.decode()
        assert LONG_LINE in html and LONG_RULE in html
    feat.refresh_from_db()
    assert feat.plain_line == "" and feat.rule_label == ""
    form = FeatureOptionForm({"name": "Duel", **bad}, feature=_feature(club, fighter))
    assert not form.is_valid()
    assert form.errors["plain_line"] == [LONG_LINE]
    assert form.errors["rule_label"] == [LONG_RULE]


def test_card_shows_saved_values(club, club_admin, login, fighter, character):
    character.class_option = fighter
    character.level = 3
    character.save()
    feat = Feat.objects.create(club=club, name="Alert", category="origin")
    login(club_admin).post(_feat_url(club, feat), {"name": "Alert", "category": "origin", **TEXT})
    feature = _feature(
        club, fighter, choice_kind="feat", choice_count=1, choice_from=["origin"], level=1
    )
    card = next(c for c in build_deck(character) if c.feature == feature)
    option = next(o for o in card_options(character, card) if o.name == "Alert")
    assert option.plain_line == "Quick on your feet."
    assert option.rule_label == "+1 AC"
    assert option.good_first_pick


def test_pages_have_labelled_controls(club, club_admin, login, fighter):
    feature = _feature(club, fighter)
    opt = FeatureOption.objects.create(feature=feature, name="Duel", good_first_pick=True)
    c = login(club_admin)
    html = c.get(_opt_url("edit", club, fighter, feature)).content.decode()
    assert f'<label class="form-check-label" for="opt-good-{opt.pk}">' in html
    assert f'id="opt-good-{opt.pk}"' in html and "checked" in html
    assert f'for="opt-plain-{opt.pk}"' in html and f'for="opt-rule-{opt.pk}"' in html
    feat = Feat.objects.create(club=club, name="Alert", category="origin")
    html = c.get(_feat_url(club, feat)).content.decode()
    positions = [
        html.index(label)
        for label in ("Description", "Plain line", "Rule in short", "Good first pick")
    ]
    assert positions == sorted(positions)
