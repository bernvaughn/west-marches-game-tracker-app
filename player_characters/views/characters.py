from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import (
    Case,
    IntegerField,
    OuterRef,
    Prefetch,
    Q,
    Subquery,
    Sum,
    When,
    prefetch_related_objects,
)
from django.db.models.functions import Coalesce, Lower
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views import View

import character_ac.method
from accounts.features import feature_enabled
from accounts.mixins import (
    CharacterContextMixin,
    ClubContextMixin,
    ClubScopedMixin,
    PermissionMixin,
)
from accounts.permissions import (
    admin_or_gm_required,
    can_view_inventory,
    club_admin_required,
    club_member_required,
    is_club_admin,
)
from accounts.plan_limits import LimitReached, require_room
from character_build.ability_scores import assign, claim_new_roll, roll_new, rules_for
from character_options.custom_values import review_states
from core.sorting import sort_from_request
from downtime.models import DowntimePointEntry
from items.models import ClubWeightSettings, ContainerSlot
from ledger.models import LedgerEntry, LedgerLine
from play_sessions.last_session import last_played_subquery
from player_characters.classes import prefetch_classes
from player_characters.life import (
    inventory_lock_reason,
    inventory_lock_url,
)
from quests.services import needed_by_open_quests
from sandbox.conf import demo_mode
from sandbox.player_rules import existing_character, grant_starting_points
from starting_equipment.magic import MAGIC, magic_claim_done, magic_step_open
from starting_equipment.models import (
    MagicItemRequest,
    MagicStartingSlot,
    StartingEquipmentTemplate,
)
from starting_equipment.services import (
    claim_starting_equipment,
    explain_starting_equipment,
    needs_choices,
)

from .. import setup
from ..access import can_edit_character, owns_character
from ..carrying import (
    calculate_carried_weight,
    carrying_capacity,
    format_carrying_line,
    over_capacity,
)
from ..character_forms import CharacterForm, HandoverForm
from ..classes import edit_snapshot, record_edit
from ..favorites import favorite_item_ids
from ..junk import get_junk_summary
from ..life import can_act, sell_block_reason
from ..models import Character
from ..notes import item_notes
from ..player_shop import listed_quantity
from ..selection import selected_character
from ..sheet import (
    ability_groups,
    ability_rows,
    combat_numbers,
    edit_current_values,
    initiative_label,
    inventory_values,
    passive_perception_label,
    xp_progress,
)


@method_decorator(club_member_required, name="dispatch")
class MineView(ClubContextMixin, CharacterContextMixin, View):
    def get(self, request, club_slug):
        character = self.get_selected_character()
        if character:
            return redirect("characters:detail", club_slug=self.club.slug, pk=character.pk)
        return render(request, "player_characters/characters/mine_empty.html")


def _life_filter(request, is_admin):
    """Return 'living', 'dead' or 'all' from ?status=. Only a club admin may filter."""
    if not is_admin:
        return "all"
    status = request.GET.get("status", "all")
    return status if status in ("living", "dead", "all") else "all"


def _dead_last_ordering():
    """Order characters so dead ones sort after living ones, then by name."""
    return (
        Case(When(died_on__isnull=False, then=1), default=0, output_field=IntegerField()),
        Lower("name"),
    )


@method_decorator(club_member_required, name="dispatch")
class DirectoryView(ClubScopedMixin, PermissionMixin, ClubContextMixin, View):
    def get(self, request, club_slug):
        admin = self.is_club_admin(request.user, self.club)
        sees_all = admin or self.is_game_master(request.user, self.club)
        status = _life_filter(request, admin)
        characters = prefetch_classes(
            self.get_club_queryset(Character).not_archived().select_related("owner__user")
        )
        if not admin:
            characters = characters.present()
        if status == "living":
            characters = characters.living()
        elif status == "dead":
            characters = characters.dead()
        characters = characters.order_by(*_dead_last_ordering())
        if status == "dead":
            empty_text = "No dead characters."
        elif status == "living":
            empty_text = "No living characters."
        else:
            empty_text = "No characters yet."
        mine = getattr(request.membership, "pk", None)
        rows = []
        for c in characters:
            own = c.owner_id == mine
            url = (
                reverse("characters:detail", args=[self.club.slug, c.pk])
                if sees_all or own
                else None
            )
            rows.append(
                {
                    "character": c,
                    "url": url,
                    "own": own,
                }
            )
        return render(
            request,
            "player_characters/characters/directory.html",
            {
                "rows": rows,
                "status": status,
                "can_filter": admin,
                "archive_secondary": [
                    {
                        "url": reverse("characters:archived", args=[self.club.slug]),
                        "label": "Archived characters",
                    }
                ],
                "empty_text": empty_text,
            },
        )


@method_decorator(admin_or_gm_required, name="dispatch")
class IndexView(ClubScopedMixin, View):
    def get(self, request, club_slug):
        admin = is_club_admin(request.user, request.club)
        status = _life_filter(request, admin)
        characters = prefetch_classes(
            self.get_club_queryset(Character).not_archived().select_related("owner__user")
        )
        if not admin:
            characters = characters.present()
        if status == "living":
            characters = characters.living()
        elif status == "dead":
            characters = characters.dead()
        q = request.GET.get("q", "").strip()
        if q:
            characters = characters.filter(
                Q(name__icontains=q) | Q(owner__user__display_name__icontains=q)
            )
        points_on = feature_enabled(request.club, "downtime")
        characters = characters.annotate(
            coin_total=Coalesce(
                Subquery(
                    LedgerLine.objects.filter(entry__character_id=OuterRef("pk"))
                    .order_by()
                    .values("entry__character_id")
                    .annotate(t=Sum("coins"))
                    .values("t")
                ),
                0,
            ),
            last_played_at=last_played_subquery(),
        )
        fields = {
            "name": Lower("name"),
            "level": "level",
            "coins": "coin_total",
            "last_played": "last_played_at",
        }
        if points_on:
            characters = characters.annotate(
                points_total=Coalesce(
                    Subquery(
                        DowntimePointEntry.objects.filter(character_id=OuterRef("pk"))
                        .order_by()
                        .values("character_id")
                        .annotate(t=Sum("delta"))
                        .values("t")
                    ),
                    0,
                )
            )
            fields["points"] = "points_total"
        sort = sort_from_request(request, fields, "name")
        if request.GET.get("sort") in fields:
            characters = characters.order_by(*sort.order_by)
        else:
            characters = characters.order_by(*_dead_last_ordering())
        if q:
            empty_text = "No characters match your search."
        elif status == "dead":
            empty_text = "No dead characters."
        elif status == "living":
            empty_text = "No living characters."
        else:
            empty_text = "No characters yet."
        return render(
            request,
            "player_characters/characters/index.html",
            {
                "characters": characters,
                "status": status,
                "can_filter": admin,
                "archive_secondary": [
                    {
                        "url": reverse("characters:archived", args=[request.club.slug]),
                        "label": "Archived characters",
                    }
                ],
                "empty_text": empty_text,
                "q": q,
                "sort": sort,
                "points_on": points_on,
            },
        )


NEW_FORM_NOTE = "Set on the new-character form."


@method_decorator(club_member_required, name="dispatch")
class CreateView(ClubScopedMixin, PermissionMixin, ClubContextMixin, View):
    def _demo_repeat(self, request):
        """In demo mode a visitor keeps one character: send a repeat try back to it."""
        if not demo_mode():
            return None
        existing = existing_character(self.club, self.membership)
        if existing is None:
            return None
        messages.info(request, "The demo allows one character. Here is yours.")
        return redirect("characters:detail", club_slug=self.club.slug, pk=existing.pk)

    def _can_pick(self, request):
        return self.is_club_admin(request.user, self.club) or self.is_game_master(
            request.user, self.club
        )

    def _form(self, data=None, *, can_pick, ability_data=None, initial=None):
        base = {"owner": self.membership} if can_pick and self.membership else {}
        return CharacterForm(
            data,
            club=self.club,
            choose_owner=can_pick,
            initial={**base, **(initial or {})},
            ability_rules=rules_for(self.club),
            staff=can_pick,
            membership=self.membership,
            ability_data=ability_data,
        )

    def _render(self, request, form, **extra):
        return render(
            request,
            "player_characters/characters/form.html",
            {"form": form, "title": "New character", **extra},
        )

    def get(self, request, club_slug):
        if (repeat := self._demo_repeat(request)) is not None:
            return repeat
        form = self._form(can_pick=self._can_pick(request))
        return self._render(request, form)

    def post(self, request, club_slug):
        if (repeat := self._demo_repeat(request)) is not None:
            return repeat
        can_pick = self._can_pick(request)
        action = request.POST.get("action")
        if action in ("roll", "preview"):
            return self._redraw(request, can_pick, action)
        form = self._form(request.POST, can_pick=can_pick)
        if form.is_valid():
            try:
                require_room(self.club, "characters")
            except LimitReached as exc:
                return self._render(request, form, plan_notice=exc.message)
            try:
                with transaction.atomic():
                    character = self._save(form, can_pick)
            except ValidationError as exc:
                for message in exc.messages:
                    form.add_error(None, message)
                return self._render(request, form)
            return finish_new_character(request, self.club, character)
        return self._render(request, form)

    def _redraw(self, request, can_pick, action):
        """Roll or preview: show the page again with the typed details, saving nothing."""
        if action == "roll" and self.membership is not None:
            try:
                roll_new(self.membership)
            except ValidationError as exc:
                messages.error(request, " ".join(exc.messages))
        initial = request.POST.dict()
        if action == "roll":
            initial["ability_method"] = "roll"
        form = self._form(can_pick=can_pick, ability_data=request.POST, initial=initial)
        return self._render(request, form)

    def _save(self, form, can_pick):
        """Save the character, keep an open roll and store the chosen scores."""
        method, scores, final = form.ability_choice()
        character = form.save(commit=False)
        if not can_pick:
            character.owner = self.membership
        hand_base = method == "free" and final
        if hand_base:
            for key, value in scores.items():
                setattr(character, key, value)
        character.setup_open = True
        character.save()
        claimed = claim_new_roll(character, self.membership)
        if method and not hand_base:
            note = "" if character.owner_id == self.membership.pk else NEW_FORM_NOTE
            assign(
                character,
                method,
                scores,
                by=self.membership,
                roll=claimed if method == "roll" else None,
                note=note,
            )
        return character


def finish_new_character(request, club, character):
    """Grant demo points, apply starting equipment and end at the next setup step.

    Exactly what the tail of ``CreateView.post`` used to do, so the guided
    steps and the full form finish identically.
    """
    if character.armor_class is None:
        character_ac.method.switch(character, "worked", getattr(request, "membership", None))
    if demo_mode():
        grant_starting_points(character, request.user)
    template = StartingEquipmentTemplate.objects.filter(club=club, is_active=True).first()
    if needs_choices(character, template):
        # Something to decide: send the player to pick before granting gear.
        messages.success(request, f"Created {character.name}.")
        return redirect(
            "starting_equipment:choices",
            club_slug=club.slug,
            character_pk=character.pk,
        )
    result = claim_starting_equipment(character, template, request.user)
    messages.success(request, f"Created {character.name}.")
    for reason in result.reasons:
        messages.warning(request, reason.message)
    if result.entry is not None:
        return redirect(
            "characters:starting_reveal",
            club_slug=club.slug,
            pk=character.pk,
        )
    return redirect("characters:setup_next", club_slug=club.slug, pk=character.pk)


@method_decorator(club_member_required, name="dispatch")
class DetailView(ClubScopedMixin, PermissionMixin, CharacterContextMixin, ClubContextMixin, View):
    def get(self, request, club_slug, pk):
        return self._render_detail(request, club_slug, pk)

    def _render_detail(self, request, club_slug, pk):
        character = self.get_club_object_or_404(
            Character,
            queryset=Character.objects.for_club(self.club).select_related("species_option"),
            pk=pk,
        )
        can_view = self.can_view_inventory(request.user, character)
        is_owner = owns_character(request.user, character)
        selected = selected_character(request)
        admin = self.is_club_admin(request.user, self.club)
        gm = self.is_game_master(request.user, self.club)
        template = (
            StartingEquipmentTemplate.objects.filter(club=self.club, is_active=True)
            .order_by("name")
            .first()
        )
        can_claim_starting_equipment = bool(
            (is_owner or admin or gm)
            and not character.starting_equipment_claimed
            and template is not None
            and (character.char_class or character.background)
        )
        starting_choices_url = None
        if can_claim_starting_equipment and needs_choices(character, template):
            starting_choices_url = reverse(
                "starting_equipment:choices",
                kwargs={"club_slug": self.club.slug, "character_pk": character.pk},
            )
        # Lock context (only when can_view)
        lock_reason = ""
        lock_url = ""
        can_mark_starting_items = False
        starting_items_marked = False
        if can_view:
            from player_characters import life

            if life.can_act(character):
                lock_reason = inventory_lock_reason(character)
                if lock_reason:
                    # Use starting_choices_url if available; else sheet URL with anchor;
                    # magic step uses inventory_lock_url
                    if starting_choices_url:
                        lock_url = starting_choices_url
                    else:
                        step_url = inventory_lock_url(character)
                        if step_url:
                            lock_url = step_url
                        else:
                            lock_url = (
                                reverse(
                                    "characters:detail",
                                    args=[self.club.slug, character.pk],
                                )
                                + "#sheet-notice-starting-equipment"
                            )
            can_mark_starting_items = is_club_admin(request.user, self.club)
            starting_items_marked = character.starting_items_marked_done_at is not None

        ctx = {
            "character": character,
            "characters_url": reverse(
                "characters:index" if admin or gm else "characters:directory",
                args=[self.club.slug],
            ),
            "owner_name": character.owner.user.display_name,
            "can_view": can_view,
            "can_edit": can_view,
            "can_open_containers": bool(can_view and can_act(character) and not lock_reason),
            "can_adjust": admin or gm,
            "can_request_points": owns_character(request.user, character) and not (admin or gm),
            "is_owner": owns_character(request.user, character),
            "can_sell_junk": (
                is_owner
                and selected is not None
                and character.pk == selected.pk
                and feature_enabled(character.club, "shops")
                and not sell_block_reason(character)
            ),
            "can_handover": admin,
            "show_starting_animation": request.GET.get("starting_equipment") == "1",
            "can_request_starting_equipment": owns_character(request.user, character)
            or admin
            or gm,
            "can_claim_starting_equipment": can_claim_starting_equipment,
            "starting_choices_url": starting_choices_url,
            "has_magic_options": template is not None and template.magic_options.exists(),
            "active_template": template,
            "lock_reason": lock_reason,
            "lock_url": lock_url,
            "can_mark_starting_items": can_mark_starting_items,
            "starting_items_marked": starting_items_marked,
            "show_lock_notice": bool(lock_reason) and not starting_items_marked,
            "show_magic_notice": False,
        }
        if can_view and template is not None:
            ctx["starting_equipment_reasons"] = [
                reason
                for reason in explain_starting_equipment(character, template)
                if reason.code != "no_template"
            ]
        if can_view:
            char_ctx = self.get_character_context(character)
            junk_summary = get_junk_summary(character)
            ctx["custom_review"] = review_states(character)
            combat = combat_numbers(character)
            ctx["combat"] = combat
            ctx["initiative"] = initiative_label(combat)
            pp = combat["passive_perception"]
            ctx["passive_perception"] = passive_perception_label(None if pp is None else pp - 10)
            ctx["xp_progress"] = xp_progress(character)
            rows = char_ctx["inventory_rows"]
            row_values = inventory_values(rows)
            favorite_ids = favorite_item_ids(character)
            prefetch_related_objects([r.item for r in rows], "tags")
            containers_with_slots = set()
            if ctx["can_open_containers"]:
                container_ids = [r.item.pk for r in rows if r.item.is_container and r.available > 0]
                containers_with_slots = set(
                    ContainerSlot.objects.filter(container_id__in=container_ids)
                    .order_by()
                    .values_list("container_id", flat=True)
                    .distinct()
                )
            rows_with_fav = []
            for r, v in zip(rows, row_values, strict=False):
                row_dict = {
                    "item": r.item,
                    "owned": r.owned,
                    "held": r.held,
                    "available": r.available,
                    "value_text": v["value_text"],
                    "value_cp": v["value_cp"],
                    "value_per_unit_text": v["value_per_unit_text"],
                    "weight_text": v["weight_text"],
                    "weight_hundredths": v["weight_hundredths"],
                    "weight_rate_text": v["weight_rate_text"],
                    "is_favorite": r.item.pk in favorite_ids,
                    "is_openable": (
                        ctx["can_open_containers"]
                        and r.item.is_container
                        and r.available > 0
                        and (
                            r.item.pk in containers_with_slots
                            or (r.item.coins_min_cp is not None and r.item.coins_max_cp is not None)
                        )
                    ),
                }
                rows_with_fav.append(row_dict)
            ctx["rows"] = rows_with_fav
            ctx["favorite_rows"] = [r for r in rows_with_fav if r["is_favorite"]]
            ctx["other_rows"] = [r for r in rows_with_fav if not r["is_favorite"]]
            weight_settings, _ = ClubWeightSettings.objects.get_or_create(club=character.club)
            ctx["abilities"] = ability_rows(character)
            ctx["ability_groups"] = ability_groups(character)
            total_hundredths, unweighted_count, unweighted_names = calculate_carried_weight(
                char_ctx["inventory_rows"],
                character=character,
                club_weight_settings=weight_settings,
            )
            capacity_hundredths = carrying_capacity(character)
            ctx.update(
                {
                    "carrying_total_hundredths": total_hundredths,
                    "carrying_capacity_hundredths": capacity_hundredths,
                    "carrying_line": format_carrying_line(total_hundredths, capacity_hundredths),
                    "unweighted_count": unweighted_count,
                    "unweighted_names": unweighted_names,
                    "over_capacity": over_capacity(total_hundredths, capacity_hundredths),
                }
            )
            ctx["coins"] = char_ctx["coin_summary"]
            ctx["junk"] = {r.item.pk: r.quantity for r in junk_summary["rows"]}
            ctx["junk_value"] = junk_summary["value"]
            raw_notes = item_notes(character)
            notes = {}
            for item_pk, text in raw_notes.items():
                first = text.split("\n")[0] if text else ""
                notes[item_pk] = {
                    "text": text,
                    "first": first[:120],
                    "icon": "sticky-fill" if text else "sticky",
                    "title": first[:120] if text else "Add your own note about this item.",
                    "aria": "Edit note" if text else "Add note",
                }
            ctx["notes"] = notes

            if feature_enabled(request.club, "quests"):
                needs = needed_by_open_quests(character) if junk_summary["rows"] else {}
                ctx["quest_needs"] = {pk: needs[pk] for pk in ctx["junk"] if pk in needs}
            else:
                ctx["quest_needs"] = {}
            if feature_enabled(request.club, "shops") and character.shop_open:
                ctx["shop_listed"] = listed_quantity(character)
            else:
                ctx["shop_listed"] = 0
            ctx["recent_entries"] = (
                LedgerEntry.objects.filter(character=character)
                .select_related("created_by")
                .prefetch_related(
                    Prefetch(
                        "lines",
                        queryset=LedgerLine.objects.select_related("item").order_by("id"),
                    )
                )
                .order_by("-date", "-id")[:5]
            )
            ctx["starting_requests"] = character.starting_requests.select_related(
                "item", "decided_by"
            ).order_by("-created")
            # Magic starting item slots (no side effects on GET)
            rarity_rank = {r: i for i, r in enumerate(MAGIC)}
            magic_slots = list(character.magic_slots.select_related("item", "request").all())
            magic_slots.sort(key=lambda slot: (rarity_rank.get(slot.rarity, 99), slot.position))
            for slot in magic_slots:
                slot.state_label = {
                    MagicStartingSlot.State.OPEN: "Pick an item",
                    MagicStartingSlot.State.REQUESTED: "Waiting for an admin to decide",
                    MagicStartingSlot.State.PICKED: "Picked",
                }[slot.state]
                slot.decline_note = (
                    slot.request.decision_note
                    if slot.state == MagicStartingSlot.State.OPEN
                    and slot.request_id
                    and slot.request.status == MagicItemRequest.Status.DECLINED
                    else None
                )
            ctx["magic_slots"] = magic_slots
            ctx["can_open_magic_step"] = (
                (is_owner or admin or gm)
                and magic_step_open(character, template)
                and not magic_claim_done(character)
            )
            ctx["show_magic_notice"] = ctx["can_open_magic_step"] and not starting_items_marked
            ctx["magic_step_url"] = reverse(
                "starting_equipment:magic_step", args=[self.club.slug, character.pk]
            )
            # Player-written items for the inventory table
            ctx["player_entries"] = character.player_items.for_club(request.club).all()
            ctx["can_add_player_item"] = can_view_inventory(request.user, character)
        return render(request, "player_characters/characters/detail.html", ctx)


def _edit_setup_key(character, origin_was_done):
    """Name the setup step that an edit-page save completes."""
    if origin_was_done and character.description.strip():
        return "about"
    return "origin"


@method_decorator(club_member_required, name="dispatch")
class EditView(ClubScopedMixin, PermissionMixin, ClubContextMixin, View):
    def _form(self, request, character, data=None):
        staff = self.is_club_admin(request.user, self.club) or self.is_game_master(
            request.user, self.club
        )
        return CharacterForm(
            data,
            instance=character,
            club=self.club,
            ability_rules=rules_for(self.club),
            staff=staff,
        )

    def get(self, request, club_slug, pk):
        character = self.get_club_object_or_404(Character, pk=pk)
        if not can_edit_character(request.user, character):
            raise PermissionDenied
        form = self._form(request, character)
        return render(
            request,
            "player_characters/characters/form.html",
            {
                "form": form,
                "title": f"Edit {character.name}",
                "character": character,
                "current": edit_current_values(form),
            },
        )

    def post(self, request, club_slug, pk):
        character = self.get_club_object_or_404(Character, pk=pk)
        if not can_edit_character(request.user, character):
            raise PermissionDenied
        before = edit_snapshot(character)
        origin_was_done = all(
            v.strip() for v in (character.char_class, character.species, character.background)
        )
        form = self._form(request, character, request.POST)
        if form.is_valid():
            with transaction.atomic():
                form.save()
                record_edit(character, before, by=self.membership)
            messages.success(request, f"Saved {character.name}.")
            return setup.redirect_after_save(
                request,
                character,
                _edit_setup_key(character, origin_was_done),
                reverse(
                    "characters:detail", kwargs={"club_slug": self.club.slug, "pk": character.pk}
                ),
            )
        return render(
            request,
            "player_characters/characters/form.html",
            {
                "form": form,
                "title": f"Edit {character.name}",
                "character": character,
                "current": edit_current_values(form),
            },
        )


@method_decorator(club_admin_required, name="dispatch")
class HandoverView(ClubScopedMixin, ClubContextMixin, View):
    def get(self, request, club_slug, pk):
        character = self.get_club_object_or_404(Character, pk=pk)
        form = HandoverForm(character=character)
        return render(
            request,
            "player_characters/characters/handover.html",
            {"form": form, "character": character},
        )

    def post(self, request, club_slug, pk):
        character = self.get_club_object_or_404(Character, pk=pk)
        form = HandoverForm(request.POST, character=character)
        if form.is_valid():
            new_owner = form.cleaned_data["owner"]
            character.owner = new_owner
            character.save(update_fields=["owner"])
            messages.success(
                request, f"{character.name} now belongs to {new_owner.user.display_name}."
            )
            return redirect("characters:detail", club_slug=self.club.slug, pk=character.pk)
        return render(
            request,
            "player_characters/characters/handover.html",
            {"form": form, "character": character},
        )
