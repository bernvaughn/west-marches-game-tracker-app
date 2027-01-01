from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import (
    Case,
    IntegerField,
    OuterRef,
    Q,
    Subquery,
    Sum,
    When,
)
from django.db.models.functions import Coalesce, Lower
from django.http import Http404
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
    club_admin_required,
    club_member_required,
    is_club_admin,
)
from accounts.plan_limits import LimitReached, require_room
from character_build.ability_scores import assign, claim_new_roll, roll_new, rules_for
from core.sorting import sort_from_request
from downtime.models import DowntimePointEntry
from ledger.models import LedgerLine
from play_sessions.last_session import last_played_subquery
from play_sessions.new_character_points import grant_new_character_points
from player_characters.classes import prefetch_classes
from sandbox.conf import demo_mode
from sandbox.player_rules import existing_character, grant_starting_points
from starting_equipment.models import (
    StartingEquipmentTemplate,
)
from starting_equipment.services import (
    claim_starting_equipment,
    needs_choices,
)

from .. import describe_bonus, setup, sheet_context, sheet_tabs
from ..access import can_edit_character
from ..character_forms import CharacterForm, HandoverForm
from ..classes import edit_snapshot, record_edit
from ..models import Character
from ..sheet import (
    edit_current_values,
)
from ..sheet_sections import get_sheet_sections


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
            club_admin=self.is_club_admin(self.request.user, self.club),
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
    """Grant starting points, apply starting equipment and end at the next setup step.

    Exactly what the tail of ``CreateView.post`` used to do, so the guided
    steps and the full form finish identically. A character with no class claims
    nothing yet and goes to the set-up list, so the class pick can grant the full kit.
    """
    if character.armor_class is None:
        character_ac.method.switch(character, "worked", getattr(request, "membership", None))
    if demo_mode():
        grant_starting_points(character, request.user)
    grant_new_character_points(character, request.user)
    if not character.char_class.strip() and character.class_option_id is None:
        messages.success(request, f"Created {character.name}.")
        return redirect("characters:setup", club_slug=club.slug, pk=character.pk)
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
        template = (
            StartingEquipmentTemplate.objects.filter(club=self.club, is_active=True)
            .order_by("name")
            .first()
        )
        ctx = sheet_context.shared_context(
            request,
            self.club,
            character,
            can_view=can_view,
            is_admin=self.is_club_admin(request.user, self.club),
            is_gm=self.is_game_master(request.user, self.club),
            template=template,
        )
        panel_only = request.GET.get("panel") == "1"
        if not can_view:
            if panel_only:
                raise PermissionDenied
            return render(request, "player_characters/characters/detail.html", ctx)

        open_tab = sheet_tabs.requested_tab(request)
        tabs = self._tab_list(request, character, open_tab, panel_only)
        active = next(tab["key"] for tab in tabs["tabs"] if tab["active"])
        if active != open_tab:
            # The asked tab is hidden (Spells without spells): build the one that shows.
            tabs = self._tab_list(request, character, active, panel_only)
        if panel_only and request.GET.get("tab") != active:
            raise Http404("No such sheet tab.")
        shared = dict(ctx)
        ctx.update(sheet_context.TAB_CONTEXTS_BY_KEY[active](request, character, shared))
        ctx.update(sheet_section_list=tabs["sections"], sheet_tabs=tabs["tabs"], open_tab=active)
        if panel_only:
            return render(request, f"player_characters/characters/_tab_{active}.html", ctx)
        return render(request, "player_characters/characters/detail.html", ctx)

    @staticmethod
    def _tab_list(request, character, open_tab, panel):
        sections = get_sheet_sections(
            request,
            character,
            keep=lambda key: sheet_tabs.section_needed(key, open_tab, panel=panel),
        )
        tabs = sheet_tabs.sheet_tab_list(request, (section["key"] for section in sections))
        return {"sections": sections, "tabs": tabs}


def _edit_setup_key(character, origin_was_done):
    """Name the setup step that an edit-page save completes."""
    if origin_was_done and character.has_about_text():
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
            club_admin=self.is_club_admin(request.user, self.club),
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
                "describe_bonus": describe_bonus.owner_points(character, request.user),
            },
        )

    @transaction.atomic
    def post(self, request, club_slug, pk):
        # CharacterForm saves all non-XP columns. Lock before reading the award flags.
        characters = self.get_club_queryset(Character).select_for_update()
        character = self.get_club_object_or_404(Character, queryset=characters, pk=pk)
        if not can_edit_character(request.user, character):
            raise PermissionDenied
        before = edit_snapshot(character)
        origin_was_done = all(
            v.strip() for v in (character.char_class, character.species, character.background)
        )
        form = self._form(request, character, request.POST)
        if form.is_valid():
            form.save()
            extra = describe_bonus.reward_owner(request.user, character)
            record_edit(character, before, by=self.membership)
            messages.success(request, f"Saved {character.name}.{extra}")
            key = _edit_setup_key(character, origin_was_done)
            if key == "about" and character.setup_open:
                # The About step is last and stays open until every part is written.
                return redirect(setup.hub_url(character))
            return setup.redirect_after_save(
                request,
                character,
                key,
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
                "describe_bonus": describe_bonus.owner_points(character, request.user),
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
            if request.POST.get("confirm") != "1":
                return render(
                    request,
                    "player_characters/characters/handover.html",
                    {"form": form, "character": character, "confirm": True, "new_owner": new_owner},
                )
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
