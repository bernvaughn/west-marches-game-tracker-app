"""Views to correct a pick and read the history of every pick."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from accounts.htmx import htmx_or_redirect, is_htmx
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from character_options.models import OptionFeature
from player_characters.access import require_inventory_access
from player_characters.models import Character

from .build import load_build
from .choices import can_correct_pick, clear_pick, record_pick
from .forms_corrections import CorrectPickForm
from .models import CharacterChoice, CharacterChoiceChange

MODAL = "character_build/_correct_modal.html"


def _source_name(feature):
    for attr in ("subclass", "character_class", "species", "background"):
        obj = getattr(feature, attr)
        if obj is not None:
            return obj.name
    return ""


def _row(feature, slot, pick, *, active, pending=False):
    return {
        "feature": feature,
        "source": _source_name(feature),
        "slot": slot,
        "number": slot + 1,
        "pick": pick,
        "value": pick.value_text() if pick is not None else "Not chosen",
        "note": pick.note if pick is not None else "",
        "active": active,
        "pending": pending,
    }


def slot_rows(character, state):
    """Return a row per slot with a pick or a pending pick, active rows first."""
    rows = []
    active_keys = set()
    for s in state.slots:
        active_keys.add((s.feature.pk, s.slot))
        if s.pick is not None or s.pending:
            rows.append(_row(s.feature, s.slot, s.pick, active=True, pending=s.pending))
    inactive = [pick for key, pick in state.picks.items() if key not in active_keys]
    if inactive:
        features = {
            f.pk: f
            for f in OptionFeature.objects.filter(
                pk__in={p.feature_id for p in inactive}
            ).select_related("species", "character_class", "subclass", "background")
        }
        extra = [_row(features[p.feature_id], p.slot, p, active=False) for p in inactive]
        extra.sort(key=lambda r: (r["feature"].level, r["feature"].name, r["slot"]))
        rows.extend(extra)
    return rows


def _history_url(club_slug, pk):
    return redirect("character_build:choices_history", club_slug=club_slug, pk=pk).url


@club_member_required
@require_GET
def history(request, club_slug, pk):
    """Show every slot and the history of every pick."""
    character = club_get_object_or_404(request, Character, pk=pk)
    require_inventory_access(request.user, character)
    state = load_build(character)
    changes = CharacterChoiceChange.objects.filter(character=character).select_related(
        "feature", "by__user"
    )
    context = {
        "character": character,
        "club": request.club,
        "slot_rows": slot_rows(character, state),
        "changes": changes,
        "can_correct": can_correct_pick(request.user, character),
    }
    return render(request, "character_build/choices_history.html", context)


def _load(request, club_slug, pk, feature_pk, slot):
    character = club_get_object_or_404(request, Character, pk=pk)
    if not can_correct_pick(request.user, character):
        raise PermissionDenied
    feature = get_object_or_404(OptionFeature.objects.for_club(request.club), pk=feature_pk)
    pick = CharacterChoice.objects.filter(character=character, feature=feature, slot=slot).first()
    return character, feature, pick


def _modal_context(character, feature, slot, pick, mode, form=None):
    return {
        "character": character,
        "feature": feature,
        "slot": slot,
        "number": slot + 1,
        "pick": pick,
        "mode": mode,
        "form": form,
    }


@club_member_required
@require_http_methods(["GET", "POST"])
def change(request, club_slug, pk, feature_pk, slot):
    """Change a pick (GET shows the modal, POST saves)."""
    character, feature, pick = _load(request, club_slug, pk, feature_pk, slot)
    back = _history_url(club_slug, character.pk)
    state = load_build(character)
    if request.method == "POST":
        form = CorrectPickForm(
            request.POST, character=character, feature=feature, slot=slot, build=state, pick=pick
        )
        if form.is_valid():
            try:
                record_pick(
                    character,
                    feature,
                    slot,
                    form.cleaned_value(),
                    form.cleaned_data["note"],
                    by=request.membership,
                )
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                messages.success(request, "Choice saved.")
                return htmx_or_redirect(request, back)
        if is_htmx(request):
            ctx = _modal_context(character, feature, slot, pick, "change", form)
            return render(request, MODAL, ctx, status=400)
        messages.error(request, "That choice could not be saved.")
        return redirect(back)
    if not is_htmx(request):
        return redirect(back)
    form = CorrectPickForm(character=character, feature=feature, slot=slot, build=state, pick=pick)
    return render(request, MODAL, _modal_context(character, feature, slot, pick, "change", form))


@club_member_required
@require_http_methods(["GET", "POST"])
def clear(request, club_slug, pk, feature_pk, slot):
    """Clear a pick (GET shows a confirm, POST clears)."""
    character, feature, pick = _load(request, club_slug, pk, feature_pk, slot)
    back = _history_url(club_slug, character.pk)
    if request.method == "POST":
        try:
            clear_pick(character, feature, slot, by=request.membership)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            messages.success(request, "Choice cleared.")
        return htmx_or_redirect(request, back)
    if not is_htmx(request):
        return redirect(back)
    return render(request, MODAL, _modal_context(character, feature, slot, pick, "clear"))
