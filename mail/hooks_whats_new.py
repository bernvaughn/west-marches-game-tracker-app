"""Hooks for the what's-new email: make sure the job is registered."""


def register():
    import mail.whats_new  # noqa: F401
