import pytest
from django.db import IntegrityError, transaction
from django.urls import reverse

from shops.models import Shop, ShopVisit

pytestmark = [pytest.mark.django_db, pytest.mark.story("U529")]


def lines_url(club, shop_id):
    return reverse("shops:shop_lines", kwargs={"club_slug": club.slug, "shop_id": shop_id})


class TestLinesPage:
    def test_gm_can_load_and_save(self, club, shop, game_master, login):
        client = login(game_master)
        assert client.get(lines_url(club, shop.pk)).status_code == 200
        response = client.post(
            lines_url(club, shop.pk),
            {"lines_first": "  Welcome!  \n\n Come in.\n", "lines_sale": "Thanks."},
        )
        assert response.status_code == 302
        shop.refresh_from_db()
        assert shop.lines_first == "Welcome!\nCome in."
        assert shop.lines_sale == "Thanks."
        assert shop.lines_return == ""

    def test_club_admin_can_save(self, club, shop, club_admin, login):
        client = login(club_admin)
        page = client.get(lines_url(club, shop.pk))
        assert page.status_code == 200
        client.post(lines_url(club, shop.pk), {"lines_return": "Back again?"})
        shop.refresh_from_db()
        assert shop.lines_return == "Back again?"

    def test_player_gets_403(self, club, shop, player, login):
        client = login(player)
        assert client.get(lines_url(club, shop.pk)).status_code == 403
        assert client.post(lines_url(club, shop.pk), {"lines_first": "Hi"}).status_code == 403

    def test_other_club_shop_is_404(self, club, other_shop, game_master, login):
        client = login(game_master)
        assert client.get(lines_url(club, other_shop.pk)).status_code == 404

    def test_player_stall_is_404(self, club, character, game_master, login):
        assert not Shop.objects.filter(pk=character.pk).exists()
        client = login(game_master)
        assert client.get(lines_url(club, character.pk)).status_code == 404


class TestLinesValidation:
    def test_eleven_rows_rejected(self, club, shop, game_master, login):
        text = "\n".join(f"Line {n}" for n in range(11))
        response = login(game_master).post(lines_url(club, shop.pk), {"lines_first": text})
        assert response.status_code == 200
        assert "Write up to 10 lines." in response.content.decode()
        shop.refresh_from_db()
        assert shop.lines_first == ""

    def test_long_row_rejected(self, club, shop, game_master, login):
        response = login(game_master).post(lines_url(club, shop.pk), {"lines_sale": "x" * 121})
        assert response.status_code == 200
        assert "longer than 120 characters" in response.content.decode()

    def test_limits_are_accepted(self, club, shop, game_master, login):
        text = "\n".join("x" * 120 for _ in range(10))
        login(game_master).post(lines_url(club, shop.pk), {"lines_low_stock": text})
        shop.refresh_from_db()
        assert shop.lines_low_stock == text


class TestModelsAndAdmin:
    def test_new_shop_has_empty_lines(self, club):
        shop = Shop.objects.create(club=club, name="New")
        assert (shop.lines_first, shop.lines_return) == ("", "")
        assert (shop.lines_sale, shop.lines_low_stock) == ("", "")

    def test_visit_is_unique_and_club_scoped(self, club, other_club, shop, character):
        visit = ShopVisit.objects.create(character=character, shop=shop)
        with pytest.raises(IntegrityError), transaction.atomic():
            ShopVisit.objects.create(character=character, shop=shop)
        assert list(ShopVisit.objects.for_club(club)) == [visit]
        assert not ShopVisit.objects.for_club(other_club).exists()

    def test_edit_page_links_to_lines(self, club, shop, club_admin, login):
        response = login(club_admin).get(
            reverse("shops:manage_edit", kwargs={"club_slug": club.slug, "shop_id": shop.pk})
        )
        assert lines_url(club, shop.pk) in response.content.decode()

    def test_gm_cannot_open_full_shop_form(self, club, shop, game_master, login):
        url = reverse("shops:manage_edit", kwargs={"club_slug": club.slug, "shop_id": shop.pk})
        assert login(game_master).get(url).status_code == 403

    def test_admin_pages_load(self, shop, site_admin, login):
        client = login(site_admin)
        change = reverse("admin:shops_shop_change", args=[shop.pk])
        assert client.get(change).status_code == 200
        assert client.get(reverse("admin:shops_shopvisit_changelist")).status_code == 200
