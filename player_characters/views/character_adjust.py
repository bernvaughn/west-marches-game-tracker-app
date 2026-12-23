from django import forms
from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.html import format_html
from django.views.decorators.http import require_safe

from accounts import activity
from accounts.permissions import admin_or_gm_required
from accounts.scoping import club_get_object_or_404
from core.once import DUPLICATE_MESSAGE, DuplicateSubmit, use_once_token
from items.containers import loot_preview
from items.models import Item
from items.unit_notes import with_unit_summary
from items.widgets import ItemPickerWidget, _pk_url_template
from ledger.coins import CoinsField
from ledger.parcels import MAX_LINES, parcel_from_query, parcel_prefill, parcels_for
from ledger.services import (
    LedgerError,
    Line,
    available_coins,
    available_items,
    recent_changes,
    record,
    record_many,
)
from play_sessions.awards import session_return_url
from player_characters.classes import prefetch_classes
from player_items.notices import award_text, notify_award

from ..forms import formset_lines, item_line_formset
from ..forms_adjust import (
    BULK_MAX_ROWS,
    AdjustForm,
    BulkAwardForm,
    ConsumeForm,
    bulk_item_line_formset,
    prefill_from_session,
)
from ..forms_consume import consume_line_formset
from ..models import Character

NO_AMOUNT = "Enter at least one coin or item amount."


class BulkCoinsForm(forms.Form):
    """Form for a single character's coins in bulk award."""

    coins = CoinsField(required=False, label="Coins")


def _handle(request, character, form, formset, sign, kind):
    """Validate and record. Return True when an entry was written."""
    if not (form.is_valid() and formset.is_valid()):
        return False
    lines = formset_lines(formset, sign)
    coins = form.cleaned_data.get("coins") or 0
    if coins:
        lines.append(Line(coins=sign * coins))
    if not lines:
        form.add_error(None, NO_AMOUNT)
        return False
    note = with_unit_summary(form.cleaned_data["note"], lines)
    try:
        record(
            character,
            kind,
            lines,
            note=note,
            date=form.cleaned_data["date"],
            actor=request.user,
        )
    except LedgerError as exc:
        form.add_error(None, str(exc))
        return False

    # Notify on give + award (not take, consume, or adjustment)
    if sign == 1 and kind == "award":
        text = award_text(request.user, character, lines, form.cleaned_data["note"])
        notify_award(request.user, character, text)

    return True


def _parcel_context(request):
    """Return the picker context and the parcel prefill (GET only).

    A POST never reads the parcel, so a parcel id cannot change what is saved.
    """
    parcel = None if request.method == "POST" else parcel_from_query(request)
    return {
        "parcels": list(parcels_for(request.club)),
        "selected_parcel": parcel,
    }, (parcel_prefill(parcel) if parcel else None)


def _adjust_rows(request, prefill):
    """Return how many item rows the adjust page needs."""
    if request.method == "POST":
        try:
            posted = int(request.POST.get("items-TOTAL_FORMS", 3))
        except (TypeError, ValueError):
            return 3
        return max(3, min(MAX_LINES, posted))
    if prefill:
        return max(3, len(prefill["lines"]))
    return 3


def _save_once(request, save):
    """Use the one-time token and run ``save`` in one block.

    A False result (invalid form or failed write) rolls the token back.
    """
    with transaction.atomic():
        use_once_token(request)
        if save():
            return True
        transaction.set_rollback(True)
        return False


@admin_or_gm_required
def adjust(request, club_slug, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    items = Item.objects.for_club(request.club).filter(retired=False)
    stacked_units = items.filter(is_stacked=True).values("name", "unit_name")
    post = request.method == "POST"
    parcel_ctx, prefill = _parcel_context(request)
    form_initial = {"coins": prefill["coins"]} if prefill else None
    line_initial = (
        [{"item": item.pk, "quantity": qty} for item, qty in prefill["lines"]] if prefill else None
    )
    form = AdjustForm(request.POST if post else None, initial=form_initial)
    formset = item_line_formset(
        items,
        request.POST if post else None,
        extra=_adjust_rows(request, prefill),
        club=request.club,
        initial=line_initial,
    )
    if post:

        def save():
            if not (form.is_valid() and formset.is_valid()):
                return False
            sign = form.cleaned_data.get("sign")
            return _handle(request, character, form, formset, sign, form.cleaned_data["kind"])

        try:
            saved = _save_once(request, save)
        except DuplicateSubmit:
            messages.info(request, DUPLICATE_MESSAGE)
            return redirect("characters:adjust", club_slug=club_slug, pk=character.pk)
        if saved:
            messages.success(request, f"Updated {character.name}.")
            return redirect("characters:detail", club_slug=club_slug, pk=character.pk)
    return render(
        request,
        "player_characters/characters/adjust.html",
        {
            "character": character,
            "form": form,
            "formset": formset,
            "recent": recent_changes(character),
            "stacked_units": stacked_units,
            **parcel_ctx,
        },
    )


@admin_or_gm_required
def consume(request, club_slug, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    avail = available_items(character)
    items = Item.objects.for_club(request.club).filter(
        pk__in=[i for i, q in avail.items() if q > 0]
    )
    post = request.method == "POST"
    form = ConsumeForm(request.POST if post else None)
    formset = consume_line_formset(items, avail, request.POST if post else None, club=request.club)
    if post:
        try:
            saved = _save_once(
                request, lambda: _handle(request, character, form, formset, -1, "consumed")
            )
        except DuplicateSubmit:
            messages.info(request, DUPLICATE_MESSAGE)
            return redirect("characters:consume", club_slug=club_slug, pk=character.pk)
        if saved:
            messages.success(request, f"Consumed from {character.name}.")
            return redirect("characters:detail", club_slug=club_slug, pk=character.pk)
    available_with_units = [
        (item, avail[item.pk], item.unit_name if item.is_stacked else "")
        for item in items.order_by("name")
    ]
    return render(
        request,
        "player_characters/characters/consume.html",
        {
            "character": character,
            "form": form,
            "formset": formset,
            "recent": recent_changes(character),
            "coins_available": available_coins(character),
            "available": available_with_units,
        },
    )


def _is_int(value):
    """Return True if value can be parsed as an int."""
    try:
        int(value)
        return True
    except (TypeError, ValueError):
        return False


def _render_bulk_award(
    request,
    form,
    club,
    items,
    prefill_pks=None,
    prefill_session=None,
    status=200,
    parcel_prefill=None,
):
    """Re-render the bulk-award form, keeping checkboxes and posted values."""
    character_data = []
    post = request.POST
    player_status = activity.club_statuses(club)
    characters = activity.rank_queryset(
        prefetch_classes(Character.objects.for_club(club).present())
        .select_related("owner__user")
        .order_by("name", "id"),
        player_status,
        "owner_id",
    )
    previews = _picked_loot_previews(club, post) if club else {}
    for character in characters:
        prefix = f"items_{character.pk}"
        # Determine how many rows to show: at least 3, or the posted TOTAL_FORMS (clamped)
        total_forms = max(3, len(parcel_prefill["lines"])) if parcel_prefill else 3
        if f"{prefix}-TOTAL_FORMS" in post:
            try:
                total_forms_raw = post.get(f"{prefix}-TOTAL_FORMS", 3) or 3
                total_forms = max(3, min(BULK_MAX_ROWS, int(total_forms_raw)))
            except (TypeError, ValueError):
                total_forms = 3

        item_rows = []
        # Create a picker widget for this character (club-scoped, allow enchanted)
        picker_widget = ItemPickerWidget(club=club, allow_enchanted=True)
        for i in range(total_forms):
            item_id = post.get(f"{prefix}-{i}-item_id", "")
            item_text = post.get(f"{prefix}-{i}-item", "")
            quantity = post.get(f"{prefix}-{i}-quantity", "")
            value_override = post.get(f"{prefix}-{i}-value_override", "")
            # Render the picker widget for this row
            name = f"{prefix}-{i}-item_id"
            if parcel_prefill and not post and i < len(parcel_prefill["lines"]):
                line_item, line_qty = parcel_prefill["lines"][i]
                item_id, quantity = str(line_item.pk), str(line_qty)
            picker_html = picker_widget.render(name, item_id)
            loot_rows = previews.get(int(item_id)) if item_id.isdigit() else None
            item_rows.append(
                {
                    "index": i,
                    "item_id": item_id,
                    "item": item_text,
                    "quantity": quantity,
                    "value_override": value_override,
                    "picker_html": picker_html,
                    "loot_rows": loot_rows,
                }
            )

        # Determine checked state: POST data takes precedence, else prefill
        if post:
            checked = str(character.pk) in post.getlist("characters")
        else:
            checked = prefill_pks is not None and character.pk in prefill_pks

        # Build coins form for this character (bound if POST, else unbound)
        coins_prefix = f"award_{character.pk}"
        coins_initial = {"coins": parcel_prefill["coins"]} if parcel_prefill else None
        coins_form = BulkCoinsForm(
            post if post else None, prefix=coins_prefix, initial=coins_initial
        )

        character_data.append(
            {
                "character": character,
                "status": player_status.get(character.owner_id),
                "checked": checked,
                "item_rows": item_rows,
                "coins_form": coins_form,
            }
        )
    # Render an empty picker widget for the JS row template.
    # Uses placeholders that JS replaces with real name/id per row.
    empty_picker_html = ""
    if club:
        empty_picker_widget = ItemPickerWidget(club=club, allow_enchanted=True)
        empty_picker_html = empty_picker_widget.render("items___CHAR__-__ROW__-item_id", "")
        empty_picker_html = (
            empty_picker_html.replace('name="items___CHAR__-__ROW__-item_id"', 'name="__NAME__"')
            .replace('id="id_items___CHAR__-__ROW__-item_id"', 'id="__ID__"')
            .replace("id_items___CHAR__-__ROW__-item_id_search", "__ID___search")
            .replace("id_items___CHAR__-__ROW__-item_id_results", "__ID___results")
            .replace("id_items___CHAR__-__ROW__-item_id_spinner", "__ID___spinner")
        )

    # Compute enchantment URLs for the picker template (used by JS when adding rows)
    enchantments_url = ""
    enchantment_bases_url = ""
    enchantment_resolve_url = ""
    loot_url = ""
    if club:
        loot_url = reverse("characters:bulk_award_loot", args=[club.slug, 0])
        enchantments_url = reverse("items:picker_enchantments", args=[club.slug])
        enchantment_bases_url = _pk_url_template("items:picker_enchantment_bases", club)
        enchantment_resolve_url = _pk_url_template("items:picker_enchantment_resolve", club)

    parcel_ctx, _ = _parcel_context(request)
    return render(
        request,
        "player_characters/characters/bulk_award.html",
        {
            **parcel_ctx,
            "form": form,
            "character_data": character_data,
            "items": items,
            "club": club,
            "loot_url": loot_url,
            "prefill_session": prefill_session,
            "empty_picker_html": empty_picker_html,
            "enchantments_url": enchantments_url,
            "enchantment_bases_url": enchantment_bases_url,
            "enchantment_resolve_url": enchantment_resolve_url,
        },
        status=status,
    )


def _picked_loot_previews(club, post):
    """Loot previews for the containers picked in a posted bulk award form."""
    pks = {
        int(value)
        for key, value in post.items()
        if key.startswith("items_") and key.endswith("-item_id") and value.isdigit()
    }
    if not pks:
        return {}
    containers = Item.objects.for_club(club).filter(pk__in=pks, is_container=True)
    return {item.pk: loot_preview(item, True) for item in containers}


@admin_or_gm_required
@require_safe
def bulk_award_loot(request, club_slug, item_pk):
    """Return one container's loot preview for a bulk award row."""
    item = get_object_or_404(Item.objects.for_club(request.club), pk=item_pk, is_container=True)
    return render(request, "components/loot_rows.html", {"rows": loot_preview(item, True)})


@admin_or_gm_required
def bulk_award(request, club_slug):
    """Award coins and items to multiple characters at once."""
    club = request.club
    items = Item.objects.for_club(club).filter(retired=False)
    post = request.method == "POST"

    # Handle prefill from session on GET only
    prefill_session = None
    prefill_pks = set()
    initial = {}
    if not post:
        session_param = request.GET.get("session")
        if session_param:
            prefill_session, initial, prefill_pks = prefill_from_session(club, session_param)

    form = BulkAwardForm(request.POST if post else None, club=club, initial=initial)

    if post and form.is_valid():
        characters = form.cleaned_data["characters"]
        shared_note = form.cleaned_data["note"]
        shared_date = form.cleaned_data["date"]

        # Build specs for record_many. Per-character input is validated before
        # use: unparseable coins or quantities return a form error and a 400
        # instead of a 500.
        specs = []
        # Fetch characters with owner to avoid N+1 in notify
        characters_with_owner = list(characters.select_related("owner"))
        for character in characters_with_owner:
            # Get per-character coins from POST via BulkCoinsForm.
            coins_prefix = f"award_{character.pk}"
            coins_form = BulkCoinsForm(request.POST, prefix=coins_prefix)
            if not coins_form.is_valid():
                form.add_error(
                    None,
                    f"The coins for {character.name} are not whole numbers. "
                    "Fix them and try again.",
                )
                return _render_bulk_award(request, form, club, items, status=400)

            coins = coins_form.cleaned_data["coins"]
            lines = []
            if coins:
                lines.append(Line(coins=coins))

            # Get per-character items from POST, validated through the
            # bulk formset (club-scoped item, quantity >= 1, each item once).
            prefix = f"items_{character.pk}"
            if f"{prefix}-TOTAL_FORMS" in request.POST:
                try:
                    total_forms = int(request.POST.get(f"{prefix}-TOTAL_FORMS", 0) or 0)
                except (TypeError, ValueError):
                    total_forms = 0
                # Clamp to avoid runaway loops on malicious input.
                total_forms = max(0, min(BULK_MAX_ROWS, total_forms))
                for i in range(total_forms):
                    qty_key = f"{prefix}-{i}-quantity"
                    qty = request.POST.get(qty_key, "")
                    if qty and not _is_int(qty):
                        form.add_error(
                            None,
                            f"A quantity for {character.name} is not a whole number. "
                            "Fix it and try again.",
                        )
                        return _render_bulk_award(request, form, club, items, status=400)

                # The template posts the chosen item as a hidden ...-item_id
                # field; map it onto the ...-item field the formset validates.
                formset_data = request.POST.copy()
                for i in range(total_forms):
                    item_id = formset_data.get(f"{prefix}-{i}-item_id", "")
                    if item_id:
                        formset_data[f"{prefix}-{i}-item"] = item_id
                item_formset = bulk_item_line_formset(
                    items, data=formset_data, prefix=prefix, club=request.club, allow_enchanted=True
                )
                if not item_formset.is_valid():
                    formset_messages = list(item_formset.non_form_errors())
                    for formset_form in item_formset.forms:
                        formset_messages.extend(
                            error
                            for field_errors in formset_form.errors.values()
                            for error in field_errors
                        )
                    form.add_error(None, f"{character.name}: " + "; ".join(formset_messages))
                    return _render_bulk_award(request, form, club, items, status=200)
                lines.extend(formset_lines(item_formset, 1))

            if lines:
                note = with_unit_summary(shared_note, lines)
                specs.append(
                    dict(
                        character=character,
                        kind="award",
                        lines=lines,
                        note=note,
                        date=shared_date,
                        actor=request.user,
                    )
                )

        if not specs:
            form.add_error(
                None, "Enter at least one coin or item amount for at least one character."
            )
            return _render_bulk_award(request, form, club, items, status=200)
        try:
            with transaction.atomic():
                use_once_token(request)
                entries = record_many(specs)
                # Notify per character with gains (only gain lines)
                for spec in specs:
                    character = spec["character"]
                    # Filter to gain lines only
                    gain_lines = [
                        ln
                        for ln in spec["lines"]
                        if (ln.coins and ln.coins > 0)
                        or (ln.item and ln.quantity and ln.quantity > 0)
                    ]
                    if gain_lines:
                        text = award_text(request.user, character, gain_lines, shared_note)
                        notify_award(request.user, character, text)
        except DuplicateSubmit:
            messages.info(request, DUPLICATE_MESSAGE)
            return redirect("characters:bulk_award", club_slug=club_slug)
        except LedgerError as exc:
            form.add_error(None, str(exc))
            return _render_bulk_award(request, form, club, items, status=200)
        count = len(entries)
        msg = f"Awarded loot to {count} character{'s' if count != 1 else ''}."
        # Add link to award downtime points to the same characters
        char_pks = ",".join(str(c.pk) for c in characters)
        points_url = reverse("downtime:points_award", args=[club_slug]) + f"?characters={char_pks}"
        messages.success(
            request,
            format_html(
                '{} <a href="{}">Award downtime points to these characters</a>', msg, points_url
            ),
        )
        # Redirect: session return URL first, then ledger
        return_url = session_return_url(request, club)
        if return_url:
            return redirect(return_url)
        # Redirect to club ledger filtered to the new entries
        ledger_url = reverse("ledger:index", args=[club_slug])
        filter_qs = f"?character={char_pks}&date_from={shared_date}"
        filter_qs += f"&date_to={shared_date}&kind=award"
        return redirect(f"{ledger_url}{filter_qs}")

    _, prefill = _parcel_context(request)
    return _render_bulk_award(
        request, form, club, items, prefill_pks, prefill_session, parcel_prefill=prefill
    )
