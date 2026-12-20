"""Club admin spell grants through the subclass feature editor."""

import pytest
from django.urls import reverse

from character_options.models import Background, CharacterClass, OptionFeature, Species, Subclass
from spells.models import FeatureSpell, Spell

pytestmark = [pytest.mark.django_db, pytest.mark.story("U779")]


@pytest.fixture
def feature(club):
    cls = CharacterClass.objects.create(club=club, name="Wizard")
    subclass = Subclass.objects.create(club=club, character_class=cls, name="Evoker")
    return OptionFeature.objects.create(
        club=club, subclass=subclass, name="Arcane Gift", level=3, edition="2014"
    )


@pytest.fixture
def spell(club):
    return Spell.objects.create(club=club, name="Fire Bolt", level=0)


def edit_url(feature, kind="subclasses", source=None):
    return reverse(
        "character_options:feature_edit",
        args=[feature.club.slug, kind, (source or feature.subclass).pk, feature.pk],
    )


def grant_url(club, feature, grant=None):
    if grant is None:
        return reverse("spell_admin:grant_add", args=[club.slug, feature.pk])
    return reverse("spell_admin:grant_remove", args=[club.slug, feature.pk, grant.pk])


@pytest.mark.parametrize("prepared", [True, False])
def test_add_and_remove_grant(club, club_admin, login, feature, spell, prepared):
    client = login(club_admin)
    edit = edit_url(feature)
    page = client.get(edit)
    assert page.status_code == 200
    html = page.content.decode()
    assert "Granted spells" in html
    assert html.index('id="feature-options-section"') < html.index('id="feature-spells-section"')
    form = page.context["grant_form"]
    assert form["level"].value() == feature.level
    assert form["level"].field.widget.attrs["min"] == feature.level
    assert form["level"].field.widget.attrs["max"] == 20
    assert form["always_prepared"].value() is True
    add = grant_url(club, feature)
    assert f'action="{add}#feature-spells-section"' in html

    data = {"spell": spell.pk, "level": 5}
    if prepared:
        data["always_prepared"] = "on"
    resp = client.post(add, data, follow=True)
    destination = edit + "#feature-spells-section"
    assert resp.redirect_chain == [(destination, 302)]
    grant = feature.spell_grants.get()
    assert (grant.spell, grant.level, grant.always_prepared) == (spell, 5, prepared)
    html = resp.content.decode()
    assert "Fire Bolt granted from class level 5." in html
    assert "Cantrip" in html
    assert "From class level 5" in html
    assert ("Always prepared" if prepared else "Added to the spell list") in html
    remove = grant_url(club, feature, grant)
    assert f'action="{remove}"' in html
    assert 'aria-label="Remove Fire Bolt"' in html

    resp = client.post(remove, follow=True)
    assert resp.redirect_chain == [(destination, 302)]
    assert "Fire Bolt removed." in resp.content.decode()
    assert "No granted spells yet. Add one below." in resp.content.decode()
    assert not feature.spell_grants.exists()


@pytest.mark.parametrize(
    ("case", "field", "error"),
    [
        ("edition", "spell", "Select a valid choice"),
        ("low level", "level", "The grant cannot start before the feature's level."),
        ("duplicate", "spell", "This feature already grants that spell."),
    ],
)
def test_invalid_grant_shows_field_error(
    club, club_admin, login, feature, spell, case, field, error
):
    level = feature.level
    if case == "edition":
        spell.edition = "2024"
        spell.save(update_fields=["edition"])
    elif case == "low level":
        level -= 1
    else:
        FeatureSpell.objects.create(feature=feature, spell=spell, level=level)
    before = list(feature.spell_grants.values_list("pk", flat=True))

    resp = login(club_admin).post(grant_url(club, feature), {"spell": spell.pk, "level": level})

    assert resp.status_code == 400
    form = resp.context["grant_form"]
    assert error in form.errors[field][0]
    html = resp.content.decode()
    assert f'action="{edit_url(feature)}"' in html
    assert html.index(f'id="id_grant_{field}"') < html.index(f'id="id_grant_{field}_error"')
    assert 'role="alert"' in html
    assert list(feature.spell_grants.values_list("pk", flat=True)) == before


def test_spell_choices_and_archived_grants(club, other_club, club_admin, login, feature, spell):
    first = Spell.objects.create(club=club, name="Acid Splash", level=0, edition="2014")
    last = Spell.objects.create(club=club, name="Alarm", level=1)
    archived = Spell.objects.create(club=club, name="Old Bolt", level=0, is_active=False)
    Spell.objects.create(club=club, name="New Bolt", level=0, edition="2024")
    Spell.objects.create(club=other_club, name="Other Bolt", level=0)
    FeatureSpell.objects.create(feature=feature, spell=archived, level=3)

    resp = login(club_admin).get(edit_url(feature))
    assert list(resp.context["grant_form"].fields["spell"].queryset) == [first, spell, last]
    assert "Old Bolt" in resp.content.decode()
    assert "· Off" in resp.content.decode()


def test_create_explains_to_save_first(club, club_admin, login, feature):
    url = reverse(
        "character_options:feature_create", args=[club.slug, "subclasses", feature.subclass_id]
    )
    resp = login(club_admin).get(url)
    assert resp.status_code == 200
    assert "Save the feature, then add its spells." in resp.content.decode()


@pytest.mark.parametrize(
    ("kind", "source_model", "field"),
    [
        ("species", Species, "species"),
        ("classes", CharacterClass, "character_class"),
        ("backgrounds", Background, "background"),
    ],
)
def test_non_subclass_features_have_no_grants(club, club_admin, login, kind, source_model, field):
    source = source_model.objects.create(club=club, name="Source")
    feature = OptionFeature.objects.create(club=club, name="Gift", **{field: source})
    client = login(club_admin)
    resp = client.get(edit_url(feature, kind, source))
    assert resp.status_code == 200
    assert "Granted spells" not in resp.content.decode()
    assert client.post(grant_url(club, feature)).status_code == 404


@pytest.mark.parametrize("role", ["player", "game_master"])
def test_non_admin_cannot_change_grants(club, login, feature, spell, role, request):
    grant = FeatureSpell.objects.create(feature=feature, spell=spell, level=3)
    client = login(request.getfixturevalue(role))
    assert client.post(grant_url(club, feature)).status_code == 404
    assert client.post(grant_url(club, feature, grant)).status_code == 404
    assert feature.spell_grants.get() == grant


def test_grant_endpoints_require_post_and_scope_to_club(
    club, other_club, club_admin, login, feature, spell
):
    grant = FeatureSpell.objects.create(feature=feature, spell=spell, level=3)
    client = login(club_admin)
    assert client.get(grant_url(club, feature)).status_code == 405
    assert client.get(grant_url(club, feature, grant)).status_code == 405

    cls = CharacterClass.objects.create(club=other_club, name="Wizard")
    subclass = Subclass.objects.create(club=other_club, character_class=cls, name="Evoker")
    foreign = OptionFeature.objects.create(club=other_club, subclass=subclass, name="Foreign Gift")
    foreign_spell = Spell.objects.create(club=other_club, name="Foreign Bolt", level=0)
    foreign_grant = FeatureSpell.objects.create(feature=foreign, spell=foreign_spell, level=1)
    assert client.post(grant_url(club, foreign)).status_code == 404
    assert client.post(grant_url(club, foreign, foreign_grant)).status_code == 404
    assert client.post(grant_url(club, feature, foreign_grant)).status_code == 404
    assert foreign.spell_grants.get() == foreign_grant
