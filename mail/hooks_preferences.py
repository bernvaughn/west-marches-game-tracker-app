"""Hooks for email preferences (E8/M9): register unsubscribe footer extras and nav entry."""


def register():
    """Register unsubscribe footer extras for optional email kinds and nav entry."""
    from accounts.navigation import register as register_nav
    from mail.builders import register_email_extra
    from mail.preferences import unsubscribe_extra

    # Register unsubscribe footer extras for the canonical email kinds
    # used by M6 (reminders: "reminder") and M6/M7 (notices: "cancel", "change")
    # Use order=900 so unsubscribe runs last (after RSVP buttons)
    for kind in ("reminder", "cancel", "change"):
        register_email_extra(kind, unsubscribe_extra(kind), order=900)

    # Register navigation entry: "mail" group, "My email preferences", url "mail:preferences"
    # check=membership present (handled by club_member_required on the view)
    register_nav(
        group="mail",
        label="My email preferences",
        url_name="mail:preferences",
        icon="envelope-paper",
        check=lambda request: getattr(request, "membership", None) is not None,
        order=10,
    )
