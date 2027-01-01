import pytest
from django.urls import reverse

from player_characters import setup
from player_characters.models import Character

pytestmark = pytest.mark.story("U811")


@pytest.fixture
def in_setup(character):
    character.setup_open = True
    character.save(update_fields=["setup_open"])
    return character


def _url(character):
    return reverse("characters:setup_about", args=[character.club.slug, character.pk])


def test_saves_only_the_about_fields(login, player, character):
    client = login(player)
    resp = client.post(
        _url(character),
        {
            "pronouns": "they/them",
            "alignment": "Neutral Good",
            "description": "Tall and quiet.",
            "physical_description": "Black hair.",
            "name": "Hacked",
            "level": "9",
            "strength": "20",
        },
    )
    assert resp.status_code == 302
    fresh = Character.objects.get(pk=character.pk)
    assert (fresh.pronouns, fresh.alignment, fresh.description) == (
        "they/them",
        "Neutral Good",
        "Tall and quiet.",
    )
    assert fresh.physical_description == "Black hair."
    assert fresh.name == character.name
    assert fresh.level == character.level
    assert fresh.strength == character.strength


def test_other_pronouns_use_free_text(login, player, character):
    client = login(player)
    client.post(_url(character), {"pronouns": "Other", "pronouns_freetext": "xe/xem"})
    assert Character.objects.get(pk=character.pk).pronouns == "xe/xem"


def test_unlisted_saved_alignment_is_selected(login, player, character):
    character.alignment = "Chaotic Fun"
    character.save(update_fields=["alignment"])
    client = login(player)
    html = client.get(_url(character)).content.decode()
    assert "Chaotic Fun" in html


def test_permissions(login, club, character, django_user_model):
    from accounts.models import Membership

    stranger = django_user_model.objects.create_user("stranger", password="pw")
    Membership.objects.create(user=stranger, club=club)
    client = login(stranger)
    assert client.get(_url(character)).status_code == 403
    from django.test import Client

    client = Client()
    assert client.get(_url(character)).status_code == 302


def test_setup_page_and_save_lead_to_hub(login, player, in_setup):
    client = login(player)
    html = client.get(_url(in_setup)).content.decode()
    assert 'aria-label="Setup progress"' in html
    assert "Save and continue" in html
    assert "Skip for now" in html
    hub = setup.hub_url(in_setup)
    done = client.post(_url(in_setup), {"description": "Brave."})
    assert done.status_code == 302
    assert done.url == hub
    blank = client.post(_url(in_setup), {"description": ""})
    assert blank.url == hub


def test_outside_setup_is_plain_edit(login, player, character):
    client = login(player)
    html = client.get(_url(character)).content.decode()
    assert 'aria-label="Setup progress"' not in html
    assert "Cancel" in html
    assert "Skip for now" not in html
    resp = client.post(_url(character), {"description": "Brave."})
    assert resp.url == setup.sheet_url(character)


def test_registry_marks_about_optional(login, player, in_setup):
    row = next(r for r in setup.steps(in_setup) if r.key == "about")
    assert row.url == _url(in_setup) + "#form-appearance"
    assert row.optional is True
    client = login(player)
    assert "Optional" in client.get(setup.hub_url(in_setup)).content.decode()
