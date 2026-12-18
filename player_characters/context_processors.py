from core.request_memo import memo

from .selection import own_characters, selected_character


def selection(request):
    if getattr(request, "club", None) is None:
        return {}
    chosen = selected_character(request)
    request.selected_character = chosen
    membership = getattr(request, "membership", None)
    key = ("own_characters", request.club.pk, getattr(membership, "pk", None))
    owned = memo(key, lambda: list(own_characters(request)))
    return {"own_characters": owned, "selected_character": chosen}
