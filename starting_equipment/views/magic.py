"""Views for the magic starting items step and pick flow."""

from django.contrib import messages as flash
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from accounts.htmx import hx_response, is_htmx
from accounts.permissions import club_member_required
from accounts.plan_limits import LimitReached
from accounts.scoping import club_get_object_or_404
from character_build.build import load_build
from items.limits import plan_notice
from items.models import Enchantment, Item
from player_characters import life, setup
from player_characters.access import can_edit_character
from player_characters.models import Character
from starting_equipment.forms import MagicItemRequestForm
from starting_equipment.magic import (
    MAGIC,
    ItemNotPickable,
    RequestPending,
    SlotNotOpen,
    ensure_slots,
    magic_claim_done,
    magic_step_open,
    pick_enchanted_for_slot,
    pick_item_for_slot,
    pickable_bases,
    pickable_enchantments,
    pickable_items,
    request_item_for_slot,
)
from starting_equipment.models import MagicStartingSlot, StartingEquipmentTemplate
from starting_equipment.views.claim import _can_claim


@club_member_required
def magic_step(request, club_slug, character_pk):
    """
    GET: Show the magic starting items step with slots.

    The step is open when:
    - starting_equipment_claimed is True, OR
    - the regular claim has nothing to grant (would_grant is False)
    - AND the character can act

    Creates slots on first open via ensure_slots (with row lock).
    """
    character = club_get_object_or_404(request, Character, pk=character_pk)

    # Permission check: owner, admin, or GM
    if not _can_claim(request, character):
        raise Http404

    # Get active template for club (may be None)
    template = StartingEquipmentTemplate.objects.filter(club=request.club, is_active=True).first()

    # Check character can act
    if not life.can_act(character):
        flash.error(request, life.act_block_reason(character))
        return redirect("characters:detail", club_slug=club_slug, pk=character.pk)

    sheet_url = reverse("characters:detail", kwargs={"club_slug": club_slug, "pk": character.pk})
    in_setup = bool(character.setup_open and can_edit_character(request.user, character))
    rows = []
    magic_row = None
    next_url = ""
    if in_setup:
        build = load_build(character)
        rows = setup.steps(character, build)
        magic_row = next((r for r in rows if r.key == "magic"), None)
        following = setup.step_after(character, "magic", build)
        next_url = following.url if following else setup.hub_url(character)

    # Check if magic step is open
    if not magic_step_open(character, template):
        if not in_setup:
            flash.warning(request, "Claim your starting equipment first.")
            return redirect("characters:detail", club_slug=club_slug, pk=character.pk)
        gear_row = next((r for r in rows if r.key == "gear"), None)
        gear_url = (
            gear_row.url
            if gear_row
            else reverse(
                "starting_equipment:choices",
                kwargs={"club_slug": club_slug, "character_pk": character.pk},
            )
        )
        return render(
            request,
            "starting_equipment/magic/step.html",
            {
                "character": character,
                "club": request.club,
                "template": template,
                "slots_by_rarity": [],
                "sheet_url": sheet_url,
                "in_setup": True,
                "locked_reason": (magic_row.locked_reason if magic_row else "")
                or "Claim your starting gear first.",
                "gear_url": gear_url,
                "next_url": next_url,
            },
        )

    # Create/get slots (this is idempotent and uses a row lock)
    slots = ensure_slots(character, template)

    # Group slots by rarity for display
    slots_by_rarity = {}
    for slot in slots:
        slots_by_rarity.setdefault(slot.rarity, []).append(slot)

    # Build ordered list of (rarity_label, slots) for template
    rarity_order = []
    for rarity in MAGIC:
        if rarity in slots_by_rarity:
            slot_list = slots_by_rarity[rarity]
            # Count total slots of this rarity for the "X of Y" label
            total = len(slot_list)
            for slot in slot_list:
                slot.display_label = f"{slot.get_rarity_display()}, {slot.position} of {total}"
            rarity_order.append((rarity, slot_list))

    return render(
        request,
        "starting_equipment/magic/step.html",
        {
            "character": character,
            "club": request.club,
            "template": template,
            "slots_by_rarity": rarity_order,
            "sheet_url": sheet_url,
            "in_setup": in_setup,
            "step_done": magic_row.done if magic_row else magic_claim_done(character),
            "next_url": next_url,
        },
    )


@club_member_required
@require_http_methods(["GET", "POST"])
def magic_pick(request, club_slug, character_pk, slot_pk):
    """
    GET: Render the pick modal (htmx) or page with search box.
    GET with ?results=1&q=: Return only the results partial for htmx search.
    POST: Pick an item for the slot.
    """
    character = club_get_object_or_404(request, Character, pk=character_pk)

    # Permission check: owner, admin, or GM
    if not _can_claim(request, character):
        raise Http404

    # Get slot - ensure it belongs to this character
    slot = club_get_object_or_404(request, MagicStartingSlot, pk=slot_pk, character_id=character.pk)

    # Check character can act
    if not life.can_act(character):
        flash.error(request, life.act_block_reason(character))
        if is_htmx(request):
            return hx_response(refresh=True)
        return redirect("characters:detail", club_slug=club_slug, pk=character.pk)

    # Check slot is open (on GET too, so the modal doesn't show for filled slots)
    if slot.state != MagicStartingSlot.State.OPEN:
        flash.error(request, "This slot is no longer available.")
        if is_htmx(request):
            return hx_response(refresh=True)
        return redirect(
            "starting_equipment:magic_step", club_slug=club_slug, character_pk=character.pk
        )

    if request.method == "POST":
        item_pk = request.POST.get("item")
        base_pk = request.POST.get("base")
        enchantment_pk = request.POST.get("enchantment")
        choice = request.POST.get("choice", "").strip()

        # Base plus enchantment pick
        if base_pk and enchantment_pk:
            try:
                base = Item.objects.for_club(request.club).get(pk=base_pk)
            except Item.DoesNotExist:
                flash.error(request, "Base item not found.")
                if is_htmx(request):
                    return hx_response(refresh=True)
                return redirect(
                    "starting_equipment:magic_step", club_slug=club_slug, character_pk=character.pk
                )
            try:
                enchantment = Enchantment.objects.for_club(request.club).get(pk=enchantment_pk)
            except Enchantment.DoesNotExist:
                flash.error(request, "Enchantment not found.")
                if is_htmx(request):
                    return hx_response(refresh=True)
                return redirect(
                    "starting_equipment:magic_step", club_slug=club_slug, character_pk=character.pk
                )

            try:
                pick_enchanted_for_slot(slot, base, enchantment, choice, request.user)
            except SlotNotOpen:
                flash.error(request, "This slot has already been filled.")
                if is_htmx(request):
                    return hx_response(refresh=True)
                return redirect(
                    "starting_equipment:magic_step", club_slug=club_slug, character_pk=character.pk
                )
            except (ItemNotPickable, LimitReached) as exc:
                flash.error(
                    request,
                    plan_notice(exc) if isinstance(exc, LimitReached) else str(exc),
                )
                if is_htmx(request):
                    return hx_response(refresh=True)
                return redirect(
                    "starting_equipment:magic_step", club_slug=club_slug, character_pk=character.pk
                )

            flash.success(request, f"Picked {base.name} + {enchantment.name_pattern}.")
            if is_htmx(request):
                return hx_response(refresh=True)
            return redirect(
                "starting_equipment:magic_step", club_slug=club_slug, character_pk=character.pk
            )

        # Regular item pick
        if not item_pk:
            flash.error(request, "No item selected.")
            if is_htmx(request):
                return hx_response(refresh=True)
            return redirect(
                "starting_equipment:magic_step", club_slug=club_slug, character_pk=character.pk
            )

        try:
            item = Item.objects.for_club(request.club).get(pk=item_pk)
        except Item.DoesNotExist:
            flash.error(request, "Item not found.")
            if is_htmx(request):
                return hx_response(refresh=True)
            return redirect(
                "starting_equipment:magic_step", club_slug=club_slug, character_pk=character.pk
            )

        try:
            pick_item_for_slot(slot, item, request.user)
        except SlotNotOpen:
            flash.error(request, "This slot has already been filled.")
            if is_htmx(request):
                return hx_response(refresh=True)
            return redirect(
                "starting_equipment:magic_step", club_slug=club_slug, character_pk=character.pk
            )
        except ItemNotPickable as exc:
            flash.error(request, str(exc))
            if is_htmx(request):
                return hx_response(refresh=True)
            return redirect(
                "starting_equipment:magic_step", club_slug=club_slug, character_pk=character.pk
            )

        flash.success(request, f"Picked {item.name}.")
        if is_htmx(request):
            return hx_response(refresh=True)
        return redirect(
            "starting_equipment:magic_step", club_slug=club_slug, character_pk=character.pk
        )

    # GET request
    query = request.GET.get("q", "").strip()
    results_only = request.GET.get("results") == "1"
    enchantment_pk = request.GET.get("enchantment")

    pick_url = reverse(
        "starting_equipment:magic_pick",
        kwargs={"club_slug": club_slug, "character_pk": character.pk, "slot_pk": slot.pk},
    )

    # Enchantment-selected partial: return eligible bases for HTMX
    if enchantment_pk:
        try:
            enchantment = Enchantment.objects.for_club(request.club).get(pk=enchantment_pk)
        except Enchantment.DoesNotExist:
            return HttpResponseBadRequest("Enchantment not found.")

        bases = pickable_bases(request.club, enchantment, query)
        from items.values import format_item_value

        for base in bases:
            base.display_value = format_item_value(base)

        context = {
            "character": character,
            "club": request.club,
            "slot": slot,
            "enchantment": enchantment,
            "bases": bases,
            "query": query,
            "pick_url": pick_url,
            "results_only": results_only,
            "sheet_url": reverse(
                "characters:detail", kwargs={"club_slug": club_slug, "pk": character.pk}
            ),
        }
        return render(request, "starting_equipment/magic/_enchanted_results.html", context)

    # Get pickable items for this slot's rarity
    items = pickable_items(request.club, request.membership, slot.rarity, query)

    # Format display values
    from items.values import format_item_value

    for item in items:
        item.display_value = format_item_value(item)

    # Get pickable enchantments for this slot's rarity (for base+enchantment section)
    enchantments = pickable_enchantments(request.club, slot.rarity)

    context = {
        "character": character,
        "club": request.club,
        "slot": slot,
        "items": items,
        "enchantments": enchantments,
        "query": query,
        "pick_url": pick_url,
        "rarity_label": slot.get_rarity_display().lower(),
        "results_only": results_only,
        "sheet_url": reverse(
            "characters:detail", kwargs={"club_slug": club_slug, "pk": character.pk}
        ),
    }

    if results_only:
        return render(request, "starting_equipment/magic/_picker_results.html", context)

    if is_htmx(request):
        return render(request, "starting_equipment/magic/_pick_modal.html", context)

    return render(request, "starting_equipment/magic/pick.html", context)


@club_member_required
@require_http_methods(["GET", "POST"])
def magic_request(request, club_slug, character_pk, slot_pk):
    """
    GET: Render the request modal (htmx) or page with name + description fields.
    POST: Request a new magic item for the slot.
    """
    character = club_get_object_or_404(request, Character, pk=character_pk)

    # Permission check: owner, admin, or GM
    if not _can_claim(request, character):
        raise Http404

    # Get slot - ensure it belongs to this character
    slot = club_get_object_or_404(request, MagicStartingSlot, pk=slot_pk, character_id=character.pk)

    # Check character can act
    if not life.can_act(character):
        flash.error(request, life.act_block_reason(character))
        if is_htmx(request):
            return hx_response(refresh=True)
        return redirect("characters:detail", club_slug=club_slug, pk=character.pk)

    # Check slot is open
    if slot.state != MagicStartingSlot.State.OPEN:
        flash.error(request, "This slot is no longer available.")
        if is_htmx(request):
            return hx_response(refresh=True)
        return redirect(
            "starting_equipment:magic_step", club_slug=club_slug, character_pk=character.pk
        )

    if request.method == "POST":
        form = MagicItemRequestForm(request.POST)
        if form.is_valid():
            name = form.cleaned_data["name"]
            description = form.cleaned_data["description"]
            try:
                request_item_for_slot(
                    slot, name, description, request.user, form.cleaned_data["magic_type"]
                )
            except RequestPending as exc:
                flash.error(request, str(exc))
                if is_htmx(request):
                    return hx_response(refresh=True)
                return redirect(
                    "starting_equipment:magic_step",
                    club_slug=club_slug,
                    character_pk=character.pk,
                )
            except SlotNotOpen:
                flash.error(request, "This slot is no longer available.")
                if is_htmx(request):
                    return hx_response(refresh=True)
                return redirect(
                    "starting_equipment:magic_step",
                    club_slug=club_slug,
                    character_pk=character.pk,
                )
            flash.success(request, f"Requested {name}. Waiting for a club admin to decide.")
            if is_htmx(request):
                return hx_response(refresh=True)
            return redirect(
                "starting_equipment:magic_step",
                club_slug=club_slug,
                character_pk=character.pk,
            )
        # Invalid form: re-render modal (htmx) or page (non-htmx) with errors
        if is_htmx(request):
            context = {
                "character": character,
                "club": request.club,
                "slot": slot,
                "form": form,
                "request_url": reverse(
                    "starting_equipment:magic_request",
                    kwargs={
                        "club_slug": club_slug,
                        "character_pk": character.pk,
                        "slot_pk": slot.pk,
                    },
                ),
                "sheet_url": reverse(
                    "characters:detail",
                    kwargs={"club_slug": club_slug, "pk": character.pk},
                ),
            }
            return render(request, "starting_equipment/magic/_request_modal.html", context)

        # Non-htmx: render full page with bound form and errors
        context = {
            "character": character,
            "club": request.club,
            "slot": slot,
            "form": form,
            "request_url": reverse(
                "starting_equipment:magic_request",
                kwargs={
                    "club_slug": club_slug,
                    "character_pk": character.pk,
                    "slot_pk": slot.pk,
                },
            ),
            "sheet_url": reverse(
                "characters:detail", kwargs={"club_slug": club_slug, "pk": character.pk}
            ),
        }
        return render(request, "starting_equipment/magic/request.html", context)

    # GET request
    form = MagicItemRequestForm()
    context = {
        "character": character,
        "club": request.club,
        "slot": slot,
        "form": form,
        "request_url": reverse(
            "starting_equipment:magic_request",
            kwargs={
                "club_slug": club_slug,
                "character_pk": character.pk,
                "slot_pk": slot.pk,
            },
        ),
        "sheet_url": reverse(
            "characters:detail", kwargs={"club_slug": club_slug, "pk": character.pk}
        ),
    }

    if is_htmx(request):
        return render(request, "starting_equipment/magic/_request_modal.html", context)

    return render(request, "starting_equipment/magic/request.html", context)
