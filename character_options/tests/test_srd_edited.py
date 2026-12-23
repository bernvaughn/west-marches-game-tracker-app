"""A club edit of a seeded field on an SRD row sets srd_edited (U719)."""

from html.parser import HTMLParser

import pytest
from django.urls import reverse

from agent_access.change_kinds.feat import _save_fields as save_feat
from agent_access.change_kinds.subclass import _save_fields as save_subclass
from character_options.models import CharacterClass, Feat, OptionFeature, Species, Subclass
from character_options.srd_edits import note_srd_edit
from character_options.srd_seed import seed_srd_features

pytestmark = [pytest.mark.django_db, pytest.mark.story("U719")]


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.fixture
def feat(club):
    return Feat.objects.create(
        club=club, name="Alert", description="Line one\nLine two", is_srd=True
    )


@pytest.fixture
def feature(club, fighter):
    return OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Rage",
        is_srd=True,
        uses_kind="fixed",
        uses_count=2,
        recharge="long",
    )


def post(club, feature, **extra):
    data = {
        "name": feature.name,
        "level": str(feature.level),
        "description": feature.description,
        "choice_count": "0",
        "uses_kind": feature.uses_kind,
        "uses_count": str(feature.uses_count),
        "uses_ability": feature.uses_ability,
        "recharge": feature.recharge,
        **extra,
    }
    return data


def edit_feature(club, club_admin, login, feature, **extra):
    url = reverse(
        "character_options:feature_edit",
        args=[club.slug, "classes", feature.character_class.pk, feature.pk],
    )
    r = login(club_admin).post(url, post(club, feature, **extra))
    assert r.status_code == 302, r.context["form"].errors
    feature.refresh_from_db()


def test_feature_edit_sets_flag(club, club_admin, login, feature):
    edit_feature(club, club_admin, login, feature, uses_count="3")
    assert feature.srd_edited


def test_feature_unchanged_save_keeps_flag_off(club, club_admin, login, feature):
    edit_feature(club, club_admin, login, feature)
    assert not feature.srd_edited


def test_feature_description_crlf_is_not_an_edit(club, club_admin, login, feature):
    feature.description = "a\nb"
    feature.save()
    edit_feature(club, club_admin, login, feature, description="a\r\nb")
    assert not feature.srd_edited


def test_feat_edit_sets_flag(club, club_admin, login, feat):
    url = reverse("character_options:feat_edit", args=[club.slug, feat.pk])
    data = {
        "name": "Alert",
        "edition": "",
        "category": "general",
        "description": "Line one\r\nLine two",
    }
    login(club_admin).post(url, data)
    feat.refresh_from_db()
    assert not feat.srd_edited
    login(club_admin).post(url, {**data, "description": "New"})
    feat.refresh_from_db()
    assert feat.srd_edited


def test_not_srd_row_stays_false(club, feat):
    feat.is_srd = False
    feat.description = "x"
    assert not note_srd_edit(feat)
    assert not feat.srd_edited


def test_sort_order_is_not_an_edit(feat):
    feat.sort_order = 99
    assert not note_srd_edit(feat)


def test_agent_save_sets_flag(club, fighter, feat):
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Champion", is_srd=True)
    save_subclass(sub, {"description": "Changed"})
    save_feat(feat, {"sort_order": 5})
    sub.refresh_from_db()
    feat.refresh_from_db()
    assert sub.srd_edited
    assert not feat.srd_edited
    save_feat(feat, {"description": "Changed"})
    feat.refresh_from_db()
    assert feat.srd_edited


def test_list_shows_edited_badge_and_sentence(club, club_admin, login, feat):
    url = reverse("character_options:feat_list", args=[club.slug])
    html = login(club_admin).get(url).content.decode()
    assert "SRD, edited" not in html
    assert "This club has changed some of these entries." not in html
    Feat.objects.filter(pk=feat.pk).update(srd_edited=True)
    html = login(club_admin).get(url).content.decode()
    assert "SRD, edited" in html
    assert "This club has changed some of these entries." in html


def test_reseed_keeps_and_lists_edited_rows(club):
    CharacterClass.objects.create(club=club, name="Fighter")
    Species.objects.create(club=club, name="Elf")
    seed_srd_features(club)
    feat = Feat.objects.filter(club=club, is_srd=True).first()
    assert feat is not None
    feat.description = "Mine"
    feat.effects = []
    note_srd_edit(feat)
    feat.save()
    report = seed_srd_features(club)
    feat.refresh_from_db()
    assert feat.description == "Mine"
    assert feat.effects == []
    assert f"Feat: {feat.name}" in report.kept_edited


class _FormReader(HTMLParser):
    """Collect the values a browser would post from the first edit form on a page."""

    def __init__(self):
        super().__init__()
        self.data = {}
        self._select = None
        self._textarea = None
        self._option = None
        self._in_form = False
        self.found = {}

    def _add(self, name, value):
        self.data.setdefault(name, []).append(value)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form":
            self._in_form = True
            self.data = {}
        if not self._in_form:
            return
        if tag == "input" and a.get("name"):
            kind = a.get("type", "text")
            if kind in ("checkbox", "radio"):
                if "checked" in a:
                    self._add(a["name"], a.get("value", "on"))
            elif kind != "submit":
                self._add(a["name"], a.get("value", ""))
        elif tag == "select":
            self._select = a.get("name")
            self._first = None
            self._chosen = "multiple" in a
        elif tag == "option" and self._select:
            value = a.get("value", "")
            if self._first is None:
                self._first = value
            if "selected" in a:
                self._add(self._select, value)
                self._chosen = True
        elif tag == "textarea":
            self._textarea = a.get("name")
            self._text = ""

    def handle_data(self, data):
        if self._textarea:
            self._text += data

    def handle_endtag(self, tag):
        if tag == "select" and self._select:
            if not self._chosen and self._first is not None:
                self._add(self._select, self._first)
            self._select = None
        elif tag == "textarea" and self._textarea:
            self._add(self._textarea, self._text.removeprefix("\n").replace("\n", "\r\n"))
            self._textarea = None
        elif tag == "form" and self._in_form:
            self._in_form = False
            if (
                not self.found
                and "name" in self.data
                and "csrfmiddlewaretoken" in self.data
                and len(self.data) > 3
            ):
                self.found = self.data


def _repost(client, url):
    reader = _FormReader()
    reader.feed(client.get(url).content.decode())
    response = client.post(url, reader.found)
    assert response.status_code == 302, (
        getattr(response, "context", None) and response.context["form"].errors
    )
    return response


def test_unchanged_post_of_seeded_rows_does_not_mark(club, club_admin, login):
    for name in ("Fighter", "Barbarian", "Monk", "Wizard"):
        CharacterClass.objects.create(club=club, name=name)
    seed_srd_features(club)
    client = login(club_admin)
    slug = club.slug
    features = list(
        OptionFeature.objects.filter(club=club, is_srd=True, character_class__isnull=False)
    )
    rich = [f for f in features if f.effects or f.level_table or f.uses_kind][:12]
    assert rich
    for f in rich:
        url = reverse(
            "character_options:feature_edit", args=[slug, "classes", f.character_class_id, f.pk]
        )
        _repost(client, url)
    for f in Feat.objects.filter(club=club, is_srd=True)[:8]:
        _repost(client, reverse("character_options:feat_edit", args=[slug, f.pk]))
    for s in Subclass.objects.filter(club=club, is_srd=True)[:4]:
        _repost(
            client,
            reverse("character_options:subclass_edit", args=[slug, s.character_class_id, s.pk]),
        )
    assert not OptionFeature.objects.filter(club=club, srd_edited=True).exists()
    assert not Feat.objects.filter(club=club, srd_edited=True).exists()
    assert not Subclass.objects.filter(club=club, srd_edited=True).exists()


def test_subclass_form_and_feature_name_edit_set_flag(club, club_admin, login, fighter, feature):
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Champion", is_srd=True)
    client = login(club_admin)
    url = reverse("character_options:subclass_edit", args=[club.slug, fighter.pk, sub.pk])
    client.post(url, {"name": "Champion", "description": ""})
    sub.refresh_from_db()
    assert not sub.srd_edited
    client.post(url, {"name": "Champion", "description": "New text"})
    sub.refresh_from_db()
    assert sub.srd_edited
    edit_feature(club, club_admin, login, feature, name="Fury")
    assert feature.srd_edited


def test_feature_effects_edit_sets_flag(club, club_admin, login, feature):
    url = reverse(
        "character_options:feature_edit",
        args=[club.slug, "classes", feature.character_class.pk, feature.pk],
    )
    reader = _FormReader()
    reader.feed(login(club_admin).get(url).content.decode())
    data = reader.found
    data.update(
        {
            "effects-0-target": ["ac"],
            "effects-0-amount": ["fixed"],
            "effects-0-value": ["1"],
            "effects-0-condition": ["always"],
        }
    )
    r = login(club_admin).post(url, data)
    feature.refresh_from_db()
    assert r.status_code == 302
    assert feature.effects
    assert feature.srd_edited


def test_reseed_command_lists_kept_rows(club, fighter, feature):
    from io import StringIO

    from django.core.management import call_command

    seed_srd_features(club)
    sub = Subclass.objects.filter(club=club, is_srd=True).first()
    seeded = OptionFeature.objects.filter(club=club, is_srd=True, character_class=fighter)
    row = seeded.exclude(pk=feature.pk).first()
    sub.description = "Mine"
    note_srd_edit(sub)
    sub.save()
    row.description = "Mine"
    note_srd_edit(row)
    row.save()
    report = seed_srd_features(club)
    assert any(label.startswith("Subclass:") and sub.name in label for label in report.kept_edited)
    assert any(label.endswith(f"/ {row.name}") for label in report.kept_edited)
    out = StringIO()
    call_command("seed_srd_features", club=club.slug, stdout=out)
    text = out.getvalue()
    assert "Kept edited SRD rows:" in text
    assert row.name in text
    row.refresh_from_db()
    assert row.description == "Mine"
