def _should_show_status_changes(form):
    """Return True if the status changes section should be shown.

    Ledger-only filters (kind, item, downtime, item_name) hide the section.
    """
    if form is None or not form.is_valid():
        return True
    v = form._values()
    return not any(k in v for k in ("kind", "item", "downtime", "item_name"))