"""The "Try a build" page: a read-only sheet from the query string. Nothing is saved."""

from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import render
from django.views.decorators.http import require_GET

from accounts.permissions import can_see_gm_details

from . import forms_preview, preview

ROW_KEYS = ("class_id", "class_level", "class_sub")


def preview_scope(request):
    """Return the preview scope this user may use, or None. Story P3 widens this."""
    club = getattr(request, "club", None)
    if club is not None and can_see_gm_details(request.user, club):
        return preview.Scope.STAFF
    return None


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
    context = {
        "form": forms_preview.PreviewForm(club, inp),
        "class_rows": forms_preview.class_rows(club, inp, extra="add_class" in request.GET),
        "selects": selects,
        "sheet": sheet,
        "error": error,
        "parts": parts,
        "has_class": bool(request.GET.get("class")),
    }
    return render(request, "character_build/preview.html", context)
