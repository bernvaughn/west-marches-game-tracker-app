import pytest
from django.urls import reverse

pytestmark = pytest.mark.story("U@PR@02")


def url(character, page):
    return reverse(f"characters:{page}", args=[character.club.slug, character.pk])


@pytest.mark.parametrize("page", ["edit", "setup_about"])
def test_form_labels_older_box_additional_details(login, player, character, page):
    html = login(player).get(url(character, page)).content.decode()
    assert "Additional details" in html
    assert "Put looks in Physical description." in html
    assert ">Description<" not in html


def test_overview_box_title_and_empty_state(login, player, character):
    owner = login(player)
    character.description = ""
    character.save()
    html = owner.get(url(character, "detail")).content.decode()
    assert "Additional details" in html
    assert "No additional details yet." in html
    character.description = "Raised by wolves"
    character.save()
    html = owner.get(url(character, "detail")).content.decode()
    assert "Additional details" in html
    assert "Raised by wolves" in html
    assert "No additional details yet." not in html
