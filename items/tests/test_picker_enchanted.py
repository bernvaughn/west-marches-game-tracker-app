"""Tests for the opt-in "Enchanted item" picker flow and its JSON endpoints.

The widget gains an ``allow_enchanted`` option; three club-scoped JSON endpoints
(list enchantments, list eligible bases, resolve) back the flow. Consumer forms
opt in with ``allow_enchanted=True``; these tests cover the shared pieces.
"""

import json

import pytest
from django import forms
from django.urls import reverse

from accounts.models import Membership
from items.models import Item, RecentItemPick
from items.tests.factories import ItemTagFactory, make_enchantment, make_generated_item
from items.widgets import ItemMultiPickerWidget, ItemPickerWidget

pytestmark = [pytest.mark.django_db]


def url(name, club, *args):
    return reverse(f"items:{name}", args=[club.slug, *args])


def make_base(club, name="Longsword", **kw):
    defaults = {"value_cp": 1500}
    defaults.update(kw)
    return Item.objects.create(club=club, name=name, **defaults)


# --- Widget rendering -------------------------------------------------------


def test_widget_shows_enchanted_button_only_when_opted_in(club):
    html_on = ItemPickerWidget(club=club, allow_enchanted=True).render("item", None)
    assert "data-enchanted-open" in html_on
    assert "data-enchantments-url" in html_on

    html_off = ItemPickerWidget(club=club).render("item", None)
    assert "data-enchanted-open" not in html_off
    assert "data-enchantments-url" not in html_off

    # Without a club there are no endpoints, so the option stays off.
    html_no_club = ItemPickerWidget(allow_enchanted=True).render("item", None)
    assert "data-enchanted-open" not in html_no_club


def test_widget_emits_rarity_starting_and_pk_placeholder_urls(club):
    widget = ItemPickerWidget(
        club=club, allow_enchanted=True, enchanted_rarity="rare", enchanted_starting_only=True
    )
    html = widget.render("item", None)
    assert 'data-enchanted-rarity="rare"' in html
    assert 'data-enchanted-starting="1"' in html
    assert "__PK__" in html  # bases/resolve URL templates carry the placeholder
    assert url("picker_enchantments", club) in html


def test_multi_widget_passes_enchanted_kwargs_through(club):
    html = ItemMultiPickerWidget(
        club=club, allow_enchanted=True, enchanted_starting_only=True
    ).render("items", None)
    assert "data-enchanted-open" in html
    assert 'data-enchanted-starting="1"' in html


def test_no_js_fallback_shows_message_only(club):
    base = make_base(club)
    enchantment = make_enchantment(club)
    generated = make_generated_item(base, enchantment)
    html = ItemPickerWidget(club=club).render("item", None)
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    noscript = soup.select_one("noscript")
    assert noscript is not None
    assert "Turn on JavaScript to search for items" in noscript.get_text()
    assert noscript.select_one("select") is None
    assert noscript.select_one("option") is None
    # Generated items are not listed in the noscript block; they appear in search results only.
    assert generated.name not in noscript.get_text()


# --- Enchantments list endpoint ----------------------------------------------


def test_enchantments_list_active_only_with_filters(login, club_admin, club):
    make_enchantment(club, name_pattern="{base} +1", rarity="uncommon")
    make_enchantment(club, name_pattern="{base} +2", rarity="rare")
    make_enchantment(club, name_pattern="Old {base}", rarity="uncommon", retired=True)
    make_enchantment(
        club, name_pattern="No-start {base}", rarity="uncommon", no_starting_equipment=True
    )

    c = login(club_admin)
    r = c.get(url("picker_enchantments", club))
    assert r.status_code == 200
    data = r.json()
    patterns = {e["name_pattern"] for e in data["enchantments"]}
    # Retired is hidden; no_starting_equipment shows until starting=1 is asked for.
    assert patterns == {"{base} +1", "{base} +2", "No-start {base}"}
    by_pattern = {e["name_pattern"]: e for e in data["enchantments"]}
    assert by_pattern["{base} +1"]["rarity_label"] == "Uncommon"
    assert by_pattern["{base} +1"]["choices"] == []

    r = c.get(url("picker_enchantments", club) + "?rarity=rare")
    assert {e["name_pattern"] for e in r.json()["enchantments"]} == {"{base} +2"}

    r = c.get(url("picker_enchantments", club) + "?starting=1")
    assert {e["name_pattern"] for e in r.json()["enchantments"]} == {"{base} +1", "{base} +2"}


def test_enchantments_list_is_club_scoped(login, club_admin, club, other_club):
    make_enchantment(club, name_pattern="{base} +1")
    make_enchantment(other_club, name_pattern="Foreign {base}")

    c = login(club_admin)
    r = c.get(url("picker_enchantments", club))
    patterns = {e["name_pattern"] for e in r.json()["enchantments"]}
    assert patterns == {"{base} +1"}


def test_enchantments_endpoints_require_admin_or_gm(login, player, game_master, club_admin, club):
    make_enchantment(club)
    for name in ("picker_enchantments",):
        c = login(player)
        assert c.get(url(name, club)).status_code == 403
        c = login(game_master)
        assert c.get(url(name, club)).status_code == 200
        c = login(club_admin)
        assert c.get(url(name, club)).status_code == 200


# --- Bases endpoint -----------------------------------------------------------


def test_bases_lists_only_eligible_with_search(login, club_admin, club):
    tag = ItemTagFactory.create(club=club, name="weapon")
    ench = make_enchantment(club, require_all=[tag])
    sword = make_base(club, "Longsword")
    sword.tags.set([tag])
    make_base(club, "Club")  # missing required tag
    make_base(club, "Retired sword", retired=True).tags.set([tag])
    make_base(club, "Magic sword", rarity="rare").tags.set([tag])
    make_base(club, "Bag of holding", is_container=True).tags.set([tag])
    make_generated_item(sword, ench)  # generated items are not bases

    c = login(club_admin)
    r = c.get(url("picker_enchantment_bases", club, ench.pk))
    assert r.status_code == 200
    bases = r.json()["bases"]
    assert [b["name"] for b in bases] == ["Longsword"]
    assert bases[0]["name_preview"] == "Longsword +1"
    assert bases[0]["value"]  # formatted price of the generated item
    assert bases[0]["rarity_label"] == "Uncommon"

    r = c.get(url("picker_enchantment_bases", club, ench.pk) + "?q=club")
    assert r.json()["bases"] == []


def test_bases_starting_filter_and_retired_enchantment_404(login, club_admin, club):
    ench = make_enchantment(club)
    make_base(club, "Longsword")
    make_base(club, "No-start sword", no_starting_equipment=True)

    c = login(club_admin)
    r = c.get(url("picker_enchantment_bases", club, ench.pk) + "?starting=1")
    assert [b["name"] for b in r.json()["bases"]] == ["Longsword"]

    ench.retired = True
    ench.save()
    r = c.get(url("picker_enchantment_bases", club, ench.pk))
    assert r.status_code == 404


def test_bases_foreign_club_enchantment_404(login, club_admin, club, other_club):
    foreign = make_enchantment(other_club)
    c = login(club_admin)
    r = c.get(url("picker_enchantment_bases", club, foreign.pk))
    assert r.status_code == 404


def test_bases_require_admin_or_gm(login, player, club, club_admin):
    ench = make_enchantment(club)
    c = login(player)
    assert c.get(url("picker_enchantment_bases", club, ench.pk)).status_code == 403


# --- Resolve endpoint ---------------------------------------------------------


def test_resolve_creates_item_records_pick_and_returns_payload(login, club_admin, club):
    base = make_base(club, value_cp=1500)
    ench = make_enchantment(club, flat_cp=1000)

    c = login(club_admin)
    r = c.post(url("picker_enchantment_resolve", club, ench.pk), {"base": base.pk})
    assert r.status_code == 200
    data = r.json()
    item = Item.objects.get(pk=data["pk"])
    assert item.base_item == base
    assert item.enchantment == ench
    assert item.name == "Longsword +1"
    assert item.value_cp == 1500 + 1000 * base.value_units
    assert data["name"] == "Longsword +1"
    assert data["value"]
    assert data["rarity_label"] == "Uncommon"

    membership = Membership.objects.get(user=club_admin, club=club)
    assert RecentItemPick.objects.filter(membership=membership, item=item).exists()


def test_resolve_with_choice(login, club_admin, club):
    base = make_base(club)
    ench = make_enchantment(
        club,
        name_pattern="{base} of Warding",
        choice_label="damage type",
        choices=["Fire", "Cold"],
    )

    c = login(club_admin)
    r = c.post(
        url("picker_enchantment_resolve", club, ench.pk), {"base": base.pk, "choice": "fire"}
    )
    assert r.status_code == 200
    data = r.json()
    assert data["name"] == "Longsword of Warding (Fire)"  # canonical choice stored
    assert Item.objects.get(pk=data["pk"]).enchantment_choice == "Fire"

    # Missing choice
    count = Item.objects.count()
    r = c.post(url("picker_enchantment_resolve", club, ench.pk), {"base": base.pk})
    assert r.status_code == 422
    assert "damage type" in r.json()["error"]
    assert Item.objects.count() == count

    # Invalid choice
    r = c.post(
        url("picker_enchantment_resolve", club, ench.pk), {"base": base.pk, "choice": "Acid"}
    )
    assert r.status_code == 422
    assert "not a valid choice" in r.json()["error"]
    assert Item.objects.count() == count


def test_resolve_refusals_return_422_and_make_no_item(login, club_admin, club):
    ench = make_enchantment(club)
    magic_base = make_base(club, "Magic sword", rarity="uncommon")
    retired_base = make_base(club, "Retired sword", retired=True)
    clash_base = make_base(club, "Dagger")
    Item.objects.create(club=club, name="Dagger +1", value_cp=100)  # clashes with the pattern

    c = login(club_admin)
    count = Item.objects.count()

    r = c.post(url("picker_enchantment_resolve", club, ench.pk), {"base": magic_base.pk})
    assert r.status_code == 422
    assert "magic item" in r.json()["error"]

    r = c.post(url("picker_enchantment_resolve", club, ench.pk), {"base": retired_base.pk})
    assert r.status_code == 422
    assert "retired" in r.json()["error"]

    r = c.post(url("picker_enchantment_resolve", club, ench.pk), {"base": clash_base.pk})
    assert r.status_code == 422
    assert "already exists" in r.json()["error"]

    retired_ench = make_enchantment(club, name_pattern="Old {base}", retired=True)
    r = c.post(url("picker_enchantment_resolve", club, retired_ench.pk), {"base": clash_base.pk})
    assert r.status_code == 422
    assert "retired" in r.json()["error"]

    assert Item.objects.count() == count  # nothing was created


def test_resolve_same_triple_twice_gives_one_item(login, club_admin, club):
    base = make_base(club)
    ench = make_enchantment(club)

    c = login(club_admin)
    r1 = c.post(url("picker_enchantment_resolve", club, ench.pk), {"base": base.pk})
    r2 = c.post(url("picker_enchantment_resolve", club, ench.pk), {"base": base.pk})
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["pk"] == r2.json()["pk"]
    assert Item.objects.filter(base_item=base, enchantment=ench).count() == 1


def test_resolve_starting_only_refused_on_server(login, club_admin, club):
    base = make_base(club)
    ench = make_enchantment(club, no_starting_equipment=True)

    c = login(club_admin)
    r = c.post(url("picker_enchantment_resolve", club, ench.pk) + "?starting=1", {"base": base.pk})
    assert r.status_code == 422
    assert "starting equipment" in r.json()["error"]
    assert not Item.objects.filter(base_item=base).exists()

    # Without the starting flag the same triple resolves.
    r = c.post(url("picker_enchantment_resolve", club, ench.pk), {"base": base.pk})
    assert r.status_code == 200


def test_resolve_foreign_club_rows_404(login, club_admin, club, other_club):
    base = make_base(club)
    ench = make_enchantment(club)
    foreign_base = Item.objects.create(club=other_club, name="Foreign sword", value_cp=100)
    foreign_ench = make_enchantment(other_club)

    c = login(club_admin)
    r = c.post(url("picker_enchantment_resolve", club, ench.pk), {"base": foreign_base.pk})
    assert r.status_code == 404
    r = c.post(url("picker_enchantment_resolve", club, foreign_ench.pk), {"base": base.pk})
    assert r.status_code == 404


def test_resolve_missing_base_is_a_clear_422(login, club_admin, club):
    ench = make_enchantment(club)
    c = login(club_admin)
    r = c.post(url("picker_enchantment_resolve", club, ench.pk), {"base": "not-a-number"})
    assert r.status_code == 422
    assert r.json()["error"]


def test_resolve_requires_admin_or_gm(login, player, club):
    base = make_base(club)
    ench = make_enchantment(club)
    c = login(player)
    r = c.post(url("picker_enchantment_resolve", club, ench.pk), {"base": base.pk})
    assert r.status_code == 403
    assert not Item.objects.filter(base_item=base).exists()


# --- Form integration ---------------------------------------------------------


def test_form_field_with_widget_accepts_generated_pk(club):
    base = make_base(club)
    ench = make_enchantment(club)
    generated = make_generated_item(base, ench)

    class PickForm(forms.Form):
        item = forms.ModelChoiceField(
            queryset=Item.objects.for_club(club).filter(retired=False),
            widget=ItemPickerWidget(club=club),
        )

    form = PickForm(data={"item": str(generated.pk)})
    assert form.is_valid()
    assert form.cleaned_data["item"] == generated
    # The widget reads the same value back out of the POST data.
    assert form.fields["item"].widget.value_from_datadict(
        {"item": str(generated.pk)}, {}, "item"
    ) == str(generated.pk)


def test_resolve_response_is_json_content_type(login, club_admin, club):
    base = make_base(club)
    ench = make_enchantment(club)
    c = login(club_admin)
    r = c.post(url("picker_enchantment_resolve", club, ench.pk), {"base": base.pk})
    assert r.headers["Content-Type"].startswith("application/json")
    json.loads(r.content)  # valid JSON


@pytest.mark.story("U1392")
def test_enchantment_json_has_plain_label_and_gp_cost(login, club, club_admin):
    make_enchantment(club, name_pattern="{base} +1", flat_cp=40000)
    make_enchantment(club, name_pattern="Flame Tongue {base}", flat_cp=0)

    data = login(club_admin).get(url("picker_enchantments", club)).json()
    by_pattern = {e["name_pattern"]: e for e in data["enchantments"]}
    assert by_pattern["{base} +1"]["label"] == "… +1"
    assert by_pattern["{base} +1"]["flat_display"] == "400 gp"
    assert by_pattern["Flame Tongue {base}"]["label"] == "Flame Tongue …"
    assert by_pattern["Flame Tongue {base}"]["flat_display"] == ""
