"""Shared name helpers."""


def person_label(user, viewer_can_see_email):
    """Return the display name, else the part of the email before "@" when the viewer
    may see emails, else "Member"."""
    name = (getattr(user, "display_name", "") or "").strip()
    if name:
        return name
    if viewer_can_see_email:
        email = (getattr(user, "email", "") or "").strip()
        local = email.partition("@")[0].strip()
        if local:
            return local
    return "Member"


def person_name(user):
    """Return the display name, else the part of the email before "@", else "Member"."""
    return person_label(user, True)
