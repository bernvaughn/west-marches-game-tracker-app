from django.db.models.functions import Lower
from django.shortcuts import render
from django.urls import reverse

from accounts.permissions import can_see_email, club_member_required, is_club_admin, is_game_master
from accounts.scoping import club_queryset
from player_characters.classes import class_summary as plain_class_summary
from player_characters.classes import prefetch_classes

from ..forms_slips import SlipsForm
from ..models import Character
from ..sheet import ability_rows, combat_numbers, initiative_label

SLIPS_PER_SHEET = 12
T = "player_characters/characters/"


def slip_queryset(request):
    qs = (
        prefetch_classes(club_queryset(request, Character))
        .select_related("owner__user")
        .order_by(Lower("name"))
    )
    club = getattr(request, "club", None)
    if is_club_admin(request.user, club) or is_game_master(request.user, club):
        return qs.present()
    membership = getattr(request, "membership", None)
    if membership is None:
        return qs.none()
    return qs.filter(owner=membership)


def _pills(pairs):
    """Label/value pills, with blank values left out."""
    return [{"label": k, "value": v} for k, v in pairs if v is not None and v != ""]


def _slip(c, viewer, show_email):
    owner = c.owner.user
    combat = combat_numbers(c)
    pills_top = _pills(
        [("Species", c.species), ("Class", plain_class_summary(c)), ("Level", c.level)]
    )
    full = c.class_summary
    for pill in pills_top:
        if pill["label"] == "Class" and full != pill["value"]:
            pill["full"] = full
    return {
        "player": (
            (owner.display_name or owner.email)
            if show_email or owner.pk == viewer.pk
            else str(owner)
        ),
        "name": c.name,
        "portrait": c.portrait,
        "portrait_color": c.portrait_color,
        "pronouns": c.pronouns or "",
        "pills_top": pills_top,
        "pills_bottom": _pills(
            [
                ("AC", combat["ac"]),
                ("Passive Perc.", combat["passive_perception"]),
                ("Max HP", combat["max_hp"]),
                ("Init", initiative_label(combat, short=True)),
            ]
        ),
        "abilities": ability_rows(c),
    }


def _back_link(request, qs, club_slug):
    """Back to the sheet when sent from one (and the id is visible to the user), else to slips."""
    raw = request.GET.get("character", "")
    if request.GET.get("from") == "sheet" and raw.isdigit() and qs.filter(pk=int(raw)).exists():
        return reverse("characters:detail", args=[club_slug, int(raw)]), "Back to sheet"
    return reverse("characters:slips", args=[club_slug]), "Back to slips"


@club_member_required
def slips(request, club_slug):
    qs = slip_queryset(request)
    return render(request, T + "slips.html", {"form": SlipsForm(queryset=qs), "characters": qs})


@club_member_required
def slips_print(request, club_slug):
    qs = slip_queryset(request)
    form = SlipsForm(request.GET, queryset=qs)
    if not form.is_valid():
        return render(request, T + "slips.html", {"form": form, "characters": qs})
    chosen = sorted(form.cleaned_data["characters"], key=lambda c: c.name.lower())
    show_email = can_see_email(request.user, request.club)
    items = [_slip(c, request.user, show_email) for c in chosen]
    sheets = [items[i : i + SLIPS_PER_SHEET] for i in range(0, len(items), SLIPS_PER_SHEET)]
    back_url, back_label = _back_link(request, qs, club_slug)
    return render(
        request,
        T + "slips_print.html",
        {"sheets": sheets, "back_url": back_url, "back_label": back_label},
    )
