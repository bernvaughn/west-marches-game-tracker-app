"""Tests of the level-up step list and the run through it."""

import pytest
from django.urls import reverse

from character_build import hit_points
from character_build.models import HitPointLevel
from player_characters import levelup
from spells import pick_service
from spells.models import Spell, SpellSwapOffer
from spells.tests.test_swap_service import gm, owner, setup  # noqa: F401

pytestmark = pytest.mark.django_db


def _start(client, hero):
    session = client.session
    session[levelup.SESSION_KEY] = {str(hero.pk): hero.level}
    session.save()


def _fill_hit_points(hero, cls, member):
    for lv in hit_points.pending_levels(hero):
        HitPointLevel.objects.create(
            character=hero,
            character_class=cls,
            class_level=lv.class_level,
            method="average",
            die=cls.hit_die,
            value=1,
            by=member,
        )


@pytest.mark.story("U1080")
def test_steps_count_the_swap_as_optional_and_last(setup):  # noqa: F811
    hero = setup[0]
    rows = levelup.steps(hero)
    assert [r.key for r in rows] == ["hit_points", "spells", "spell_swap"]
    assert rows[-1].optional and not rows[0].optional
    assert levelup.progress(hero, "spells").position == 2
    assert levelup.progress(hero, "spells").total == 3
    assert levelup.progress(hero, "level_choices") is None


@pytest.mark.story("U1081")
def test_next_step_puts_the_optional_swap_last(setup):  # noqa: F811
    rows = levelup.steps(setup[0])
    assert levelup.next_step(rows, "hit_points").key == "spells"
    assert levelup.next_step(rows, "spells").key == "hit_points"
    done = [r.__class__(r.key, r.label, r.url, True, r.optional) for r in rows[:2]]
    assert levelup.next_step(done + rows[2:], "hit_points").key == "spell_swap"
    assert levelup.next_step(done + rows[2:], "spell_swap") is None


@pytest.mark.story("U1079")
def test_a_run_goes_to_the_next_open_step(club, player, login, setup):  # noqa: F811
    hero, offer, *_ = setup
    client = login(player)
    _start(client, hero)
    response = client.post(
        reverse("spells:swap", args=[club.slug, hero.pk, offer.pk]), {"action": "skip"}
    )
    assert response.url == reverse("character_build:hit_points", args=[club.slug, hero.pk])


@pytest.mark.story("U1082")
def test_skip_and_swap_end_the_run_on_the_sheet(club, player, login, setup, monkeypatch):  # noqa: F811
    hero, offer, old_cantrip, _s, spark, _b, cls = setup
    monkeypatch.setattr(pick_service, "missing", lambda *a, **k: [])
    _fill_hit_points(hero, cls, hero.owner)
    sheet = reverse("characters:detail", args=[club.slug, hero.pk])
    client = login(player)
    _start(client, hero)
    swap_url = reverse("spells:swap", args=[club.slug, hero.pk, offer.pk])
    page = client.get(swap_url).content.decode()
    assert "Step 3 of 3: Swap a spell (optional)" in page
    response = client.post(swap_url, {"action": "swap", "old": old_cantrip.pk, "new": spark.pk})
    assert response.url == f"{sheet}?leveled={hero.level}"
    assert levelup.SESSION_KEY in client.session
    assert client.session[levelup.SESSION_KEY] == {}


@pytest.mark.story("U1082")
def test_skip_ends_the_run_on_the_sheet(club, player, login, setup, monkeypatch):  # noqa: F811
    hero, offer, _o, _s, _sp, _b, cls = setup
    monkeypatch.setattr(pick_service, "missing", lambda *a, **k: [])
    _fill_hit_points(hero, cls, hero.owner)
    client = login(player)
    _start(client, hero)
    response = client.post(
        reverse("spells:swap", args=[club.slug, hero.pk, offer.pk]), {"action": "skip"}
    )
    assert response.url.endswith(f"?leveled={hero.level}")
    assert SpellSwapOffer.objects.get(pk=offer.pk).state == "skipped"


@pytest.mark.story("U1082")
def test_no_run_means_no_fanfare(club, player, login, setup, monkeypatch):  # noqa: F811
    hero, offer, _o, _s, _sp, _b, cls = setup
    monkeypatch.setattr(pick_service, "missing", lambda *a, **k: [])
    _fill_hit_points(hero, cls, hero.owner)
    response = login(player).post(
        reverse("spells:swap", args=[club.slug, hero.pk, offer.pk]), {"action": "skip"}
    )
    assert response.url == reverse("spells:choose", args=[club.slug, hero.pk])


@pytest.mark.story("U1081")
@pytest.mark.story("U1082")
def test_the_real_run_ends_with_the_optional_swap(club, player, login, setup):  # noqa: F811
    hero, offer, old_cantrip, _s, spark, bless, cls = setup
    extra = Spell.objects.create(club=club, name="Extra", level=0, edition="2024")
    extra.classes.add(cls)
    for spell in (spark, bless):
        spell.classes.add(cls)
    key = f"class-{cls.pk}"
    client = login(player)
    _start(client, hero)
    sheet = reverse("characters:detail", args=[club.slug, hero.pk])
    hp_data = {"action": "choose"} | {f"choose-lv_{cls.pk}_{n}": "fixed" for n in (2, 3, 4)}
    response = client.post(
        reverse("character_build:hit_points", args=[club.slug, hero.pk]), hp_data
    )
    spells_url = reverse("spells:choose", args=[club.slug, hero.pk])
    assert response.url == spells_url
    data = {f"pick-{key}-cantrip": [str(extra.pk)], f"pick-{key}-spell": [str(bless.pk)]}
    response = client.post(spells_url, data | {"action": "confirm"})
    swap_url = reverse("spells:swap", args=[club.slug, hero.pk, offer.pk])
    assert response.url == swap_url
    assert "Step 3 of 3: Swap a spell (optional)" in client.get(swap_url).content.decode()
    response = client.post(swap_url, {"action": "swap", "old": old_cantrip.pk, "new": spark.pk})
    assert response.url == f"{sheet}?leveled={hero.level}"
