"""One look: character option pages use the shared back link, badge and empty states."""

import pytest
from django.urls import reverse

from character_options.models import CharacterClass, Feat, Species

pytestmark = pytest.mark.django_db


def _get(client, name, club, *args):
    return client.get(reverse(f"character_options:{name}", args=[club.slug, *args]))


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter", sort_order=1)


@pytest.mark.story("U639")
def test_forms_and_delete_say_back_to_plural(club, club_admin, login, fighter):
    client = login(club_admin)
    species = Species.objects.create(club=club, name="Elf", sort_order=1)
    assert "Back to classes" in _get(client, "create", club, "classes").content.decode()
    assert "Back to classes" in _get(client, "delete", club, "classes", fighter.pk).content.decode()
    assert "Back to species" in _get(client, "edit", club, "species", species.pk).content.decode()
    assert "Back to feats" in _get(client, "feat_create", club).content.decode()
    assert "Back to classes" in _get(client, "subclass_list", club, fighter.pk).content.decode()
    assert (
        "Back to classes"
        in _get(client, "feature_list", club, "classes", fighter.pk).content.decode()
    )
    assert (
        "Back to features"
        in _get(client, "feature_create", club, "classes", fighter.pk).content.decode()
    )


@pytest.mark.story("U639")
def test_side_menu_pages_have_no_back_link(club, club_admin, login):
    client = login(club_admin)
    for name in ("custom_values", "feat_list"):
        assert "wm-back-link" not in _get(client, name, club).content.decode()


@pytest.mark.story("U660")
def test_empty_lists_show_dashed_panel(club, club_admin, login, fighter):
    client = login(club_admin)
    for page in (
        _get(client, "feat_list", club),
        _get(client, "list", club, "species"),
        _get(client, "subclass_list", club, fighter.pk),
        _get(client, "feature_list", club, "classes", fighter.pk),
        _get(client, "custom_values", club),
    ):
        assert page.status_code == 200
        assert "wm-empty" in page.content.decode()


@pytest.mark.story("U660")
def test_empty_table_text_names_the_kind(club, club_admin, login, fighter):
    client = login(club_admin)
    assert (
        "No feats yet. Add one so players can pick it."
        in _get(client, "feat_list", club).content.decode()
    )
    assert (
        "No subclasses yet. Add one so players can pick it."
        in _get(client, "subclass_list", club, fighter.pk).content.decode()
    )
    assert (
        "No species yet. Add one so players can pick it."
        in _get(client, "list", club, "species").content.decode()
    )


@pytest.mark.story("U642")
def test_empty_prerequisite_shows_dash(club, club_admin, login):
    Feat.objects.create(club=club, name="Alert", sort_order=1)
    body = _get(login(club_admin), "feat_list", club).content.decode()
    assert "—" in body


@pytest.mark.story("U641")
def test_archived_row_uses_shared_badge(club, club_admin, login):
    Feat.objects.create(club=club, name="Alert", sort_order=1, is_active=False)
    body = _get(login(club_admin), "feat_list", club).content.decode()
    assert "wm-badge" in body
    assert 'class="badge' not in body
