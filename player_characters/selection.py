"""The character a member is acting as in the current club (U24)."""

from django.core.exceptions import PermissionDenied
from django.db.models import Exists, OuterRef

from core.request_memo import memo

from .models import Character, SelectedCharacter

_CACHE = "_selected_character_cache"


def own_characters(request):
    club = getattr(request, "club", None)
    membership = getattr(request, "membership", None)
    if club is None or membership is None:
        return Character.objects.none()
    return Character.objects.for_club(club).filter(owner=membership).not_archived().order_by("name")


def selected_character(request):
    if hasattr(request, _CACHE):
        return getattr(request, _CACHE)
    club = getattr(request, "club", None)
    membership = getattr(request, "membership", None)
    if club is None or membership is None:
        setattr(request, _CACHE, None)
        return None
    # One query loads every character the member owns in this club (archived
    # ones too), flagged with the stored pick.
    everyone = list(
        Character.objects.for_club(club)
        .filter(owner=membership)
        .select_related("class_option", "owner")
        .annotate(
            picked=Exists(
                SelectedCharacter.objects.filter(membership=membership, character=OuterRef("pk"))
            )
        )
        .order_by("name")
    )
    live = [c for c in everyone if c.archived_at is None]
    chosen = next((c for c in everyone if c.picked), None)
    if chosen is None:
        owned = live or everyone
        if len(owned) == 1:
            chosen = owned[0]
        elif owned:
            chosen = next((c for c in owned if not c.is_dead), owned[0])
    # Share the non-archived list with the context processor and the switcher.
    memo(("own_characters", club.pk, membership.pk), lambda: live)
    setattr(request, _CACHE, chosen)
    return chosen


def set_selected_character(request, character):
    membership = getattr(request, "membership", None)
    club = getattr(request, "club", None)
    if (
        membership is None
        or club is None
        or character.club_id != club.id
        or character.owner_id != membership.id
    ):
        raise PermissionDenied("That is not your character.")
    SelectedCharacter.objects.update_or_create(
        membership=membership, defaults={"character": character}
    )
    if hasattr(request, _CACHE):
        delattr(request, _CACHE)
