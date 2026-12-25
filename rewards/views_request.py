from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from player_characters import life
from player_characters.access import owns_character
from player_characters.models import Character

from .forms import BEFORE, NO_ASK, RequestForm, RequestLineFormSet
from .services import create_request
from .states import played_sessions


def _initial(request, sessions):
    wanted = request.GET.get("session", "")
    if wanted == BEFORE or (not sessions and not wanted):
        session = BEFORE
    elif wanted in {str(s.pk) for s in sessions}:
        session = wanted
    else:
        session = str(sessions[0].pk) if sessions else BEFORE
    initial = {"session": session}
    reward = request.GET.get("reward", "")
    if reward in ("loot", "xp", "points"):
        initial[f"ask_{reward}"] = True
    return initial


@club_member_required
@require_http_methods(["GET", "POST"])
def request_new(request, club_slug, pk):
    """The player's form to ask for rewards earned in play."""
    club = request.club
    character = club_get_object_or_404(request, Character, pk=pk)
    if not owns_character(request.user, character):
        raise Http404
    if not life.can_act(character):
        raise PermissionDenied
    sessions = played_sessions(club, [character.pk])[character.pk]
    kwargs = {"character": character, "sessions": sessions}
    formset_kwargs = {"prefix": "line", "form_kwargs": {"club": club}}
    if request.method == "POST":
        form = RequestForm(request.POST, **kwargs)
        formset = RequestLineFormSet(request.POST, **formset_kwargs)
        if form.is_valid() and formset.is_valid():
            data = form.cleaned_data
            lines = formset.lines()
            ask_loot = bool(data["ask_loot"] or lines or data["coins"])
            ask_xp = bool(data["ask_xp"] or data["xp"])
            ask_points = bool(data.get("ask_points") or data.get("points"))
            if not (ask_loot or ask_xp or ask_points):
                form.add_error(None, NO_ASK)
            else:
                create_request(
                    character,
                    request.membership,
                    data["session"],
                    lines=lines,
                    coins=data["coins"],
                    ask_xp=ask_xp,
                    xp=data["xp"],
                    ask_points=ask_points,
                    points=data.get("points"),
                    ask_loot=ask_loot,
                    source=data["source"].strip(),
                )
                messages.success(request, "Request sent to your game master and the club admins.")
                return redirect("rewards:character_rewards", club_slug=club.slug, pk=character.pk)
    else:
        form = RequestForm(initial=_initial(request, sessions), **kwargs)
        formset = RequestLineFormSet(**formset_kwargs)

    def in_use(f):
        return f.is_bound and f.has_changed()

    filled = [f for f in formset.forms if in_use(f)]
    spares = [f for f in formset.forms if not in_use(f)]
    more = spares[1:]
    context = {
        "form": form,
        "formset": formset,
        "character": character,
        "club": club,
        "points_on": form.points_on,
        "rows_visible": filled + spares[:1],
        "rows_more": more,
        "rows_more_open": any(f.is_bound and f.errors for f in more),
    }
    return render(request, "rewards/request_new.html", context)
