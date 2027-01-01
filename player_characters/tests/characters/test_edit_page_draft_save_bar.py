import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

pytestmark = pytest.mark.django_db


def edit_url(club, pk):
    return reverse("characters:edit", kwargs={"club_slug": club.slug, "pk": pk})


def soup_of(response):
    return BeautifulSoup(response.content.decode(), "html.parser")


@pytest.mark.story("U248101")
def test_edit_form_has_a_draft_key_per_character_and_user(
    club, login, player, other_player, character, game_master
):
    form = soup_of(login(player).get(edit_url(club, character.pk))).select_one("form.wm-form")
    assert form["data-wm-draft-key"] == f"character-edit:{character.pk}:{player.pk}"
    assert form.has_attr("data-wm-draft-changed-only")
    assert form.has_attr("data-wm-draft-drop-after-submit")
    other = soup_of(login(game_master).get(edit_url(club, character.pk))).select_one("form.wm-form")
    assert other["data-wm-draft-key"] == f"character-edit:{character.pk}:{game_master.pk}"
    assert other["data-wm-draft-key"] != form["data-wm-draft-key"]


@pytest.mark.story("U248101")
def test_edit_page_loads_the_draft_script_and_create_page_does_not(club, login, player, character):
    page = login(player).get(edit_url(club, character.pk)).content.decode()
    assert "js/form_draft.js" in page
    create = reverse("characters:create", kwargs={"club_slug": club.slug})
    created = soup_of(login(player).get(create))
    assert "js/form_draft.js" not in created.decode()
    assert created.select_one("form.wm-form").get("data-wm-draft-key") is None


@pytest.mark.story("U248102")
def test_save_and_cancel_sit_in_the_save_bar(club, login, player, character):
    soup = soup_of(login(player).get(edit_url(club, character.pk)))
    bar = soup.select_one("form .wm-save-bar")
    assert bar is not None
    assert bar.select_one("button.btn-primary[type=submit]") is not None
    assert bar.select_one("a.btn-outline-secondary") is not None
    assert len(soup.select(".wm-save-bar")) == 1


@pytest.mark.story("U248103")
def test_current_diff_flag_is_on_get_and_off_on_an_error_page(club, login, player, character):
    client = login(player)
    form = soup_of(client.get(edit_url(club, character.pk))).select_one("form.wm-form")
    assert form.has_attr("data-wm-current-diff")
    assert form.select(".wm-field-pair .wm-field-current")
    response = client.post(edit_url(club, character.pk), {"name": ""})
    assert response.status_code == 200
    bad = soup_of(response).select_one("form.wm-form")
    assert not bad.has_attr("data-wm-current-diff")
    assert bad.select(".wm-field-current")
