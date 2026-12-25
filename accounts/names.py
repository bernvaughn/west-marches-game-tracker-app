"""Shared name helpers."""


def person_name(user):
    """Return the display name, else the part of the email before "@", else "Member"."""
    name = (getattr(user, "display_name", "") or "").strip()
    if name:
        return name
    email = (getattr(user, "email", "") or "").strip()
    local = email.partition("@")[0].strip()
    return local or "Member"
