import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

pytestmark = [pytest.mark.story("U998"), pytest.mark.django_db]


def assert_bar(response, form_selector="form.wm-form"):
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    forms = [f for f in soup.select(form_selector) if f.select_one(".wm-save-bar")]
    assert forms, "no form holds a save bar"
    for form in forms:
        bar = form.select_one(".wm-save-bar")
        assert bar.select_one(":scope > .wm-form-actions button[type=submit].btn-primary"), (
            "Save is not in the bar"
        )
        assert bar.select_one(":scope > .wm-form-actions a.btn"), "Cancel is not in the bar"
        assert form.find_all(True, recursive=False)[-1] is bar


def test_bulk_award_has_save_bar(login, game_master, club):
    response = login(game_master).get(reverse("characters:bulk_award", args=[club.slug]))
    assert_bar(response)


def test_points_award_has_save_bar(login, game_master, club):
    response = login(game_master).get(reverse("downtime:points_award", args=[club.slug]))
    assert_bar(response)


def test_item_create_has_save_bar(login, club_admin, club):
    response = login(club_admin).get(reverse("items:create", args=[club.slug]))
    assert_bar(response, "form#item-form")


def test_item_create_with_next_has_save_bar(login, club_admin, club):
    url = (
        reverse("items:create", args=[club.slug])
        + "?next="
        + reverse("items:index", args=[club.slug])
    )
    assert_bar(login(club_admin).get(url), "form#item-form")


def test_item_edit_has_save_bar(login, club_admin, club, item):
    response = login(club_admin).get(reverse("items:edit", args=[club.slug, item.pk]))
    assert_bar(response, "form#item-form")
