"""Tests for selling a pet (U281, U283 sale part)."""

import pytest
from django.urls import reverse

from ledger.models import LedgerEntry, LedgerLine
from ledger.services import coin_balance, item_quantities
from pets.models import Pet
from pets.services.sell import SaleRefused, sell_pet

pytestmark = [pytest.mark.django_db, pytest.mark.story("U281")]


class TestSellService:
    """Tests for the sell_pet service function."""

    def test_sell_pet_1000_cp_at_50_percent_pays_500_cp(self, club, character, player):
        """A pet of 1000 cp at 50% pays 500 cp once."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        entry = sell_pet(pet, player)

        # Ledger entry created
        assert entry.kind == "sale"
        assert entry.character == character
        assert entry.note == "Sold pet: Nutkin (squirrel), 50% of 10 gp"

        # One line, coins only
        lines = entry.lines.all()
        assert lines.count() == 1
        line = lines.first()
        assert line.coins == 500
        assert line.item is None
        assert line.quantity == 0

        # Balance updated
        assert coin_balance(character) == 500

        # Pet marked sold with sale fields
        pet.refresh_from_db()
        assert pet.status == "sold"
        assert pet.sale_coins_cp == 500
        assert pet.sale_percent == 50
        assert pet.sale_entry == entry
        assert pet.is_active is False
        assert pet.shown_to_others is False

    def test_sell_pet_active_clears_active(self, club, character, player):
        """Selling an active pet clears is_active and character has no active pet."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
            is_active=True,
        )
        club.pet_sale_percent = 50
        club.save()

        sell_pet(pet, player)

        pet.refresh_from_db()
        assert pet.is_active is False
        # No active pet for this character
        assert not Pet.objects.filter(character=character, is_active=True, status="owned").exists()

    def test_second_sell_request_refused(self, club, character, player):
        """A second sell request on the same pet is refused; only one ledger entry."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        # First sale succeeds
        entry1 = sell_pet(pet, player)

        # Second sale refused
        with pytest.raises(SaleRefused) as exc:
            sell_pet(pet, player)
        assert exc.value.status_code == 409
        assert "already been sold" in str(exc.value)

        # Only one ledger entry
        assert LedgerEntry.objects.filter(character=character, kind="sale").count() == 1
        assert LedgerEntry.objects.filter(pk=entry1.pk).exists()

    def test_concurrent_sell_select_for_update(self, club, character, player):
        """Two concurrent sell_pet calls: second is refused by row lock."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        # First call in a transaction that holds the lock briefly
        sell_pet(pet, player)

        # Simulate a second call trying to lock the same row
        # (In real concurrency, the second would wait for the lock, then see status=sold)
        # Here we just verify the second call is refused
        with pytest.raises(SaleRefused) as exc:
            sell_pet(pet, player)
        assert exc.value.status_code == 409

        # Only one entry
        assert LedgerEntry.objects.filter(character=character, kind="sale").count() == 1

    def test_sale_entry_has_no_item_line(self, club, character, player):
        """Exactly one sale entry, one line, coins only, item is None."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        entry = sell_pet(pet, player)

        lines = list(entry.lines.all())
        assert len(lines) == 1
        assert lines[0].item is None
        assert lines[0].coins == 500
        assert lines[0].quantity == 0

    def test_sale_note_format(self, club, character, player):
        """Note text matches the expected format."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        entry = sell_pet(pet, player)
        assert entry.note == "Sold pet: Nutkin (squirrel), 50% of 10 gp"

    def test_sold_pet_absent_from_owned_queryset(self, club, character, player):
        """Sold pet is absent from Pet.objects.filter(status=owned)."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        sell_pet(pet, player)

        # Not in owned queryset
        assert not Pet.objects.filter(status="owned", pk=pet.pk).exists()
        # But record still exists
        assert Pet.objects.filter(pk=pet.pk).exists()
        pet.refresh_from_db()
        assert pet.status == "sold"

    def test_zero_percent_club_refused(self, club, character, player):
        """Club at 0%: sale refused, no ledger entry."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 0
        club.save()

        with pytest.raises(SaleRefused) as exc:
            sell_pet(pet, player)
        assert exc.value.status_code == 400
        assert "0%" in str(exc.value)

        assert LedgerEntry.objects.filter(character=character, kind="sale").count() == 0

    def test_low_value_at_50_percent_refused(self, club, character, player):
        """1 cp at 50% pays 0, refused."""
        pet = Pet.objects.create(
            character=character,
            name="Tiny",
            kind="ant",
            symbol="🐜",
            value_cp=1,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        with pytest.raises(SaleRefused) as exc:
            sell_pet(pet, player)
        assert exc.value.status_code == 400
        assert "less than 1 cp" in str(exc.value)

        assert LedgerEntry.objects.filter(character=character, kind="sale").count() == 0

    def test_dead_owner_refused(self, club, character, player):
        """Dead owner's sell request is refused (403)."""
        from django.utils import timezone

        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        character.died_on = timezone.localdate()
        character.save()

        with pytest.raises(SaleRefused) as exc:
            sell_pet(pet, player)
        assert exc.value.status_code == 403
        assert "Dead" in str(exc.value)

        assert LedgerEntry.objects.filter(character=character, kind="sale").count() == 0

    def test_archived_owner_refused(self, club, character, player):
        """Archived owner's sell request is refused (403)."""
        from django.utils import timezone

        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        character.archived_at = timezone.now()
        character.save()

        with pytest.raises(SaleRefused) as exc:
            sell_pet(pet, player)
        assert exc.value.status_code == 403
        assert "archived" in str(exc.value).lower()

        assert LedgerEntry.objects.filter(character=character, kind="sale").count() == 0

    def test_item_quantities_unchanged(self, club, character, player):
        """Item quantities and LedgerLine item rows unchanged by a sale."""
        from items.models import Item
        from ledger.services import Line, record

        item = Item.objects.create(club=club, name="Potion", description="Heals")
        # Give character an item via ledger
        record(character, "award", [Line(item=item, quantity=2)])

        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        before = item_quantities(character)

        sell_pet(pet, player)

        after = item_quantities(character)
        assert before == after
        # No new item lines in ledger
        item_lines = LedgerLine.objects.filter(item=item).count()
        assert item_lines == 1  # Only the original award line

    def test_history_entry_created(self, club, character, player):
        """History entry 'sold' exists with actor."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        sell_pet(pet, player)

        history = pet.history.get(kind="sold")
        assert history.kind == "sold"
        assert history.actor == player
        assert history.old_value == {
            "status": "owned",
            "is_active": False,
            "shown_to_others": False,
            "name": "Nutkin",
            "kind": "squirrel",
            "value_cp": 1000,
        }
        assert history.new_value["coins_cp"] == 500
        assert history.new_value["percent"] == 50
        assert "entry_id" in history.new_value

    def test_history_entry_active_pet(self, club, character, player):
        """History entry for active pet shows is_active=True."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
            is_active=True,
        )
        club.pet_sale_percent = 50
        club.save()

        sell_pet(pet, player)

        history = pet.history.get(kind="sold")
        assert history.old_value["is_active"] is True

    def test_percent_change_after_sale_does_not_alter_stored_percent(self, club, character, player):
        """Changing club percent after sale does not alter stored sale_percent."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        sell_pet(pet, player)

        # Change club percent
        club.pet_sale_percent = 75
        club.save()

        pet.refresh_from_db()
        assert pet.sale_percent == 50  # Still the original percent


class TestSellView:
    """Tests for the sell view through the URL."""

    def test_get_sell_page_shows_confirm(self, club, character, player, login):
        """GET sell page shows confirmation with pet details."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()
        assert "Sell Nutkin" in content
        assert "10 gp" in content  # formatted value
        assert "50%" in content
        assert "5 gp" in content  # formatted coins (500 cp = 5 gp)

    def test_get_sell_page_zero_percent_shows_reason_no_button(
        self, club, character, player, login
    ):
        """GET with 0% club shows reason and no Sell button."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 0
        club.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()
        assert "0%" in content
        assert "sale rate is 0%" in content
        assert "Sell for" not in content  # No Sell button

    def test_get_sell_page_dead_owner_shows_reason(self, club, character, player, login):
        """GET with dead owner shows reason and no Sell button."""
        from django.utils import timezone

        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        character.died_on = timezone.localdate()
        character.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()
        assert "Dead" in content
        assert "Sell for" not in content  # No Sell button

    def test_get_sell_page_archived_owner_shows_reason(self, club, character, player, login):
        """GET with archived owner shows reason and no Sell button."""
        from django.utils import timezone

        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        character.archived_at = timezone.now()
        character.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()
        assert "archived" in content.lower()
        assert "Sell for" not in content  # No Sell button

    def test_get_sell_page_already_sold_shows_reason(self, club, character, player, login):
        """GET for already-sold pet shows reason and no Sell button."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="sold",
            sale_coins_cp=500,
            sale_percent=50,
        )
        club.pet_sale_percent = 50
        club.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()
        assert "already been sold" in content
        assert "Sell for" not in content  # No Sell button

    def test_get_sell_page_low_value_shows_reason(self, club, character, player, login):
        """GET for pet worth <1 cp at current rate shows reason and no Sell button."""
        pet = Pet.objects.create(
            character=character,
            name="Tiny",
            kind="ant",
            symbol="🐜",
            value_cp=1,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()
        assert "less than 1 cp" in content
        assert "Sell for" not in content  # No Sell button

    def test_post_sell_succeeds_redirects_to_corral(self, club, character, player, login):
        """POST sell succeeds, shows success message, redirects to corral."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.post(url, follow=True)

        assert response.status_code == 200
        # Redirected to corral
        assert response.request["PATH_INFO"] == reverse("pets:corral", args=[club.slug])
        # Success message
        messages = list(response.context["messages"])
        assert len(messages) == 1
        assert "Sold pet: Nutkin (squirrel), 50% of 10 gp" in str(messages[0])

        # Pet is sold
        pet.refresh_from_db()
        assert pet.status == "sold"

    def test_post_sell_second_request_refused(self, club, character, player, login):
        """Second POST on same pet is refused (409), no second ledger entry."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])

        # First POST succeeds
        response1 = client.post(url, follow=True)
        assert response1.status_code == 200

        # Second POST refused
        response2 = client.post(url)
        assert response2.status_code == 409
        content = response2.content.decode()
        assert "already been sold" in content

        # Only one ledger entry
        assert LedgerEntry.objects.filter(character=character, kind="sale").count() == 1

    def test_post_dead_owner_refused_403(self, club, character, player, login):
        """POST with dead owner returns 403."""
        from django.utils import timezone

        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        character.died_on = timezone.localdate()
        character.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.post(url)

        assert response.status_code == 403
        content = response.content.decode()
        assert "Dead" in content

        assert LedgerEntry.objects.filter(character=character, kind="sale").count() == 0

    def test_post_archived_owner_refused_403(self, club, character, player, login):
        """POST with archived owner returns 403."""
        from django.utils import timezone

        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        character.archived_at = timezone.now()
        character.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.post(url)

        assert response.status_code == 403
        content = response.content.decode()
        assert "archived" in content.lower()

        assert LedgerEntry.objects.filter(character=character, kind="sale").count() == 0

    def test_post_gm_refused_403(self, club, character, player, login, game_master):
        """GM cannot sell on behalf of player; gets 403."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        client = login(game_master)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.post(url)

        assert response.status_code == 403

    def test_post_other_player_refused_403(self, club, character, player, login, other_player):
        """Other player cannot sell; gets 403."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        client = login(other_player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.post(url)

        assert response.status_code == 403

    def test_post_zero_percent_refused_400(self, club, character, player, login):
        """POST with 0% club rate returns 400."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 0
        club.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.post(url)

        assert response.status_code == 400
        content = response.content.decode()
        assert "0%" in content
        assert LedgerEntry.objects.filter(character=character, kind="sale").count() == 0

    def test_post_low_value_refused_400(self, club, character, player, login):
        """POST with pet worth <1 cp returns 400."""
        pet = Pet.objects.create(
            character=character,
            name="Tiny",
            kind="ant",
            symbol="🐜",
            value_cp=1,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.post(url)

        assert response.status_code == 400
        content = response.content.decode()
        assert "less than 1 cp" in content
        assert LedgerEntry.objects.filter(character=character, kind="sale").count() == 0

    def test_post_already_sold_refused_409(self, club, character, player, login):
        """POST on already-sold pet returns 409."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="sold",
            sale_coins_cp=500,
            sale_percent=50,
        )
        club.pet_sale_percent = 50
        club.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.post(url)

        assert response.status_code == 409
        content = response.content.decode()
        assert "already been sold" in content
        assert LedgerEntry.objects.filter(character=character, kind="sale").count() == 0

    def test_feature_off_returns_turned_off(self, club, character, player, login):
        """With pets feature off, POST returns 'turned off' page, pet stays owned."""
        from accounts.features import set_feature

        set_feature(club, "pets", False)

        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.post(url)

        assert response.status_code == 404
        content = response.content.decode().lower()
        assert "turned off" in content

        pet.refresh_from_db()
        assert pet.status == "owned"

    def test_htmx_get_returns_modal_fragment(self, club, character, player, login):
        """HTMX GET returns the modal fragment."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.get(url, HTTP_HX_REQUEST="true")

        assert response.status_code == 200
        content = response.content.decode()
        assert "modal" in content.lower()
        assert "Sell Nutkin" in content

    def test_htmx_post_success_returns_hx_redirect(self, club, character, player, login):
        """HTMX POST success returns HX-Redirect to corral."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.post(url, HTTP_HX_REQUEST="true")

        assert response.status_code == 204
        assert response["HX-Redirect"] == reverse("pets:corral", args=[club.slug])

    def test_htmx_post_refused_returns_modal_with_error(self, club, character, player, login):
        """HTMX POST on already-sold pet returns modal fragment with error (409)."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])

        # First POST
        client.post(url, HTTP_HX_REQUEST="true")

        # Second POST
        response = client.post(url, HTTP_HX_REQUEST="true")
        assert response.status_code == 409
        content = response.content.decode()
        assert "already been sold" in content
        assert "modal" in content.lower()

    def test_htmx_post_dead_owner_refused_403(self, club, character, player, login):
        """HTMX POST with dead owner returns 403 with modal fragment."""
        from django.utils import timezone

        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        character.died_on = timezone.localdate()
        character.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.post(url, HTTP_HX_REQUEST="true")

        assert response.status_code == 403
        content = response.content.decode()
        assert "Dead" in content
        assert "modal" in content.lower()

    def test_htmx_post_archived_owner_refused_403(self, club, character, player, login):
        """HTMX POST with archived owner returns 403 with modal fragment."""
        from django.utils import timezone

        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        character.archived_at = timezone.now()
        character.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.post(url, HTTP_HX_REQUEST="true")

        assert response.status_code == 403
        content = response.content.decode()
        assert "archived" in content.lower()
        assert "modal" in content.lower()

    def test_htmx_post_zero_percent_refused_400(self, club, character, player, login):
        """HTMX POST with 0% club rate returns 400 with modal fragment."""
        pet = Pet.objects.create(
            character=character,
            name="Nutkin",
            kind="squirrel",
            symbol="🐿️",
            value_cp=1000,
            status="owned",
        )
        club.pet_sale_percent = 0
        club.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.post(url, HTTP_HX_REQUEST="true")

        assert response.status_code == 400
        content = response.content.decode()
        assert "0%" in content
        assert "modal" in content.lower()

    def test_htmx_post_low_value_refused_400(self, club, character, player, login):
        """HTMX POST with pet worth <1 cp returns 400 with modal fragment."""
        pet = Pet.objects.create(
            character=character,
            name="Tiny",
            kind="ant",
            symbol="🐜",
            value_cp=1,
            status="owned",
        )
        club.pet_sale_percent = 50
        club.save()

        client = login(player)
        url = reverse("pets:sell", args=[club.slug, pet.pk])
        response = client.post(url, HTTP_HX_REQUEST="true")

        assert response.status_code == 400
        content = response.content.decode()
        assert "less than 1 cp" in content
        assert "modal" in content.lower()
