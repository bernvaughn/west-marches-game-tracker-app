"""The "Try a build" page: a read-only sheet from the query string. Nothing is saved."""

from dataclasses import replace
from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import render
from django.views.decorators.http import require_GET

from accounts.permissions import can_see_gm_details, can_view_inventory, is_club_admin
from player_characters.classes import multiclassing_enabled
from player_characters.models import Character

from . import ability_methods, forms_preview, preview

ROW_KEYS = ("class_id", "class_level", "class_sub")


def preview_scope(request):
    """Return the preview scope this user may use, or None.

    Staff see every club option. A member sees only what the club switched on.
    """
    club = getattr(request, "club", None)
    if club is None:
        return None
    if can_see_gm_details(request.user, club):
        return preview.Scope.STAFF
    if getattr(request, "membership", None) is not None:
        return preview.Scope.PLAYER
    return None


def _default_method(club):
    """Return the method a player's form starts with: the first enabled one."""
    enabled = preview.enabled_methods(club)
    for method in ("free", "point_buy", "roll", "array"):
        if method in enabled:
            return method
    return ""


def _fit_player_inp(club, inp):
    """Make a player's input use an enabled method, with the array filled in."""
    method = inp.ability_method
    scores = inp.scores
    if method not in preview.enabled_methods(club):
        method = _default_method(club)
    if method == "array" and len(set(scores.values())) <= 1:
        keys = ability_methods.ability_keys()
        scores = dict(zip(keys, ability_methods.STANDARD_ARRAY, strict=True))
    return replace(inp, ability_method=method, scores=scores)


def _source_character(request, club):
    """Return the character in ?from= if this user may see it, else None."""
    raw = request.GET.get("from", "")
    if not raw.isdigit():
        return None
    character = Character.objects.filter(club=club, pk=int(raw)).first()
    if character is None or not can_view_inventory(request.user, character):
        return None
    return character


def _canonical(query):
    """Turn the form's class rows into the class= format, and drop blank picks."""
    params = query.copy()
    ids = params.getlist("class_id")
    levels = params.getlist("class_level")
    subs = params.getlist("class_sub")
    for key in ROW_KEYS:
        params.pop(key, None)
    rows = []
    for index, class_id in enumerate(ids):
        if not class_id:
            continue
        level = (levels[index] if index < len(levels) else "") or "1"
        sub = subs[index] if index < len(subs) else ""
        rows.append(f"{class_id}:{level}" + (f":{sub}" if sub else ""))
    params.setlist("class", rows)
    params.setlist("pick", [p for p in params.getlist("pick") if p.split(":")[-1]])
    return params


@login_required
@require_GET
def preview_page(request, club_slug):
    scope = preview_scope(request)
    if scope is None:
        raise Http404
    club = request.club
    if club.slug != club_slug:
        raise Http404
    if "class_id" in request.GET:
        return HttpResponseRedirect(f"{request.path}?{_canonical(request.GET).urlencode()}")
    error = ""
    starting_from = ""
    source = _source_character(request, club) if "from" in request.GET else None
    if "from" in request.GET and not request.GET.get("class"):
        if source is None:
            error = "No such character."
        else:
            try:
                inp = preview.from_character(source)
            except preview.PreviewError as exc:
                error = str(exc)
            else:
                if scope is preview.Scope.PLAYER:
                    inp = _fit_player_inp(club, inp)
                query = urlencode(preview.to_params(inp), doseq=True)
                return HttpResponseRedirect(f"{request.path}?{query}&from={source.pk}")
    if source is not None:
        starting_from = source.name
    sheet = None
    selects = []
    inp = preview.PreviewInput(())
    if request.GET.get("class"):
        try:
            inp = preview.from_params(request.GET)
            with preview.refuse_writes():
                character, state, warnings = preview.preview_state(club, inp, scope=scope)
                sheet = preview.sheet_from_state(character, state, warnings)
                selects = forms_preview.choice_selects(character, state)
        except preview.PreviewError as exc:
            error = str(exc)
            sheet = None
            selects = []
    else:
        try:
            inp = preview.from_params(request.GET)
        except preview.PreviewError as exc:
            error = str(exc)
            inp = preview.PreviewInput(())
    parts = [
        f"{p.feature_id}:{p.slot}:{effect}:{','.join(keys)}"
        for p in inp.choices
        for effect, keys in p.parts.items()
    ]
    can_add_class = scope is preview.Scope.STAFF or multiclassing_enabled(club)
    form_inp = inp
    if scope is preview.Scope.PLAYER and not request.GET.get("class"):
        form_inp = _fit_player_inp(club, inp)
    context = {
        "form": forms_preview.PreviewForm(
            club, form_inp, scope=scope, club_admin=is_club_admin(request.user, club)
        ),
        "class_rows": forms_preview.class_rows(
            club, inp, extra="add_class" in request.GET and can_add_class, scope=scope
        ),
        "starting_from": starting_from,
        "source_pk": source.pk if source else "",
        "can_add_class": can_add_class,
        "method_help": forms_preview.method_help(club) if scope is preview.Scope.PLAYER else "",
        "selects": selects,
        "sheet": sheet,
        "error": error,
        "parts": parts,
        "has_class": bool(request.GET.get("class")),
    }
    return render(request, "character_build/preview.html", context)
