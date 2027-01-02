from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from play_sessions.models import PlaySession, SessionTable
from shops.models import Shop, ShopVisit

pytestmark = [pytest.mark.django_db, pytest.mark.story("U529")]


def lines_url(club, shop_id):
    return reverse("shops:shop_lines", kwargs={"club_slug": club.slug, "shop_id": shop_id})


@pytest.fixture
def guest_gm(club, player):
    start = timezone.now() + timedelta(hours=1)
    session = PlaySession.objects.create(
        club=club, title="Night", starts_at=start, ends_at=start + timedelta(hours=3)
    )
    SessionTable.objects.create(session=session, gm=player, gm_is_guest=True)
    return player


def edit_url(club, shop_id):
    return reverse("shops:manage_edit", kwargs={"club_slug": club.slug, "shop_id": shop_id})


class TestLinesPage:
    @pytest.mark.parametrize("who", ["club_admin", "site_admin"])
    def test_admins_can_load_and_save(self, who, request, club, shop, login):
        client = login(request.getfixturevalue(who))
        page = client.get(lines_url(club, shop.pk))
        assert page.status_code == 200
        back = edit_url(club, shop.pk) + "#shopkeeper-lines"
        assert f'href="{back}"' in page.content.decode()
        response = client.post(
            lines_url(club, shop.pk),
            {"lines_first": "  Welcome!  \n\n Come in.\n", "lines_sale": "Thanks."},
        )
        assert response.status_code == 302
        assert response["Location"] == back
        shop.refresh_from_db()
        assert shop.lines_first == "Welcome!\nCome in."
        assert shop.lines_sale == "Thanks."
        assert shop.lines_return == ""

    @pytest.mark.parametrize("who", ["game_master", "player", "guest_gm"])
    def test_others_get_403(self, who, request, club, shop, login):
        client = login(request.getfixturevalue(who))
        assert client.get(lines_url(club, shop.pk)).status_code == 403
        assert client.post(lines_url(club, shop.pk), {"lines_first": "Hi"}).status_code == 403
        shop.refresh_from_db()
        assert shop.lines_first == ""

    def test_other_club_shop_is_404(self, club, other_shop, club_admin, login):
        client = login(club_admin)
        assert client.get(lines_url(club, other_shop.pk)).status_code == 404
        assert client.post(lines_url(club, other_shop.pk), {}).status_code == 404

    def test_player_stall_is_404(self, club, character, club_admin, login):
        assert not Shop.objects.filter(pk=character.pk).exists()
        client = login(club_admin)
        assert client.get(lines_url(club, character.pk)).status_code == 404

    def test_page_explains_itself(self, club, shop, club_admin, login):
        shop.keeper_name = "Marta"
        shop.lines_first = "Kept line"
        shop.save()
        body = login(club_admin).get(lines_url(club, shop.pk)).content.decode()
        assert "Up to 10 lines, one per row, up to 120 characters each." in body
        assert "after a sale, low stock, return visit, first visit" in body
        assert "1 to 3 left" in body
        assert "Write {keeper} in a line" in body
        assert "Marta thanks you." in body
        assert body.index("After a sale") < body.index("Low stock") < body.index("Return visit")
        shop.refresh_from_db()
        assert shop.lines_first == "Kept line"


class TestLinesValidation:
    def test_eleven_rows_rejected(self, club, shop, club_admin, login):
        text = "\n".join(f"Line {n}" for n in range(11))
        response = login(club_admin).post(lines_url(club, shop.pk), {"lines_first": text})
        assert response.status_code == 200
        assert "Write up to 10 lines." in response.content.decode()
        shop.refresh_from_db()
        assert shop.lines_first == ""

    def test_long_row_rejected(self, club, shop, club_admin, login):
        response = login(club_admin).post(lines_url(club, shop.pk), {"lines_sale": "x" * 121})
        assert response.status_code == 200
        assert "longer than 120 characters" in response.content.decode()

    def test_limits_are_accepted(self, club, shop, club_admin, login):
        text = "\n".join("x" * 120 for _ in range(10))
        login(club_admin).post(lines_url(club, shop.pk), {"lines_low_stock": text})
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
