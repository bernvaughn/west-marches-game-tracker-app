"""Read the proposal revision that an approve form posted."""


def posted_revision(request, name="revision") -> int:
    """Return the posted revision, or -1 when it is missing or not a whole number.

    -1 never matches a stored revision, so a form without a revision approves nothing.
    """
    raw = request.POST.get(name, "").strip()
    if not raw.isascii() or not raw.isdigit():
        return -1
    return int(raw)
