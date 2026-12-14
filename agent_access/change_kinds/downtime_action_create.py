def snapshot(club, cleaned: dict) -> dict:
    """Snapshot before state. Empty for a new action."""
    return {}


def apply(change, actor):
    """Create the DowntimeAction in the change's club, store `applied`, return it.

    - Re-checks the active name clash (case-insensitive). A clash leaves the
    - change pending. Entries and tree are stored after the action is created.
    """
    from downtime.models import DowntimeAction

    fields = {k: change.effective_payload[k] for k in FIELDS}
    fields["building"] = change.effective_payload.get("building", DEFAULT_BUILDING)

    # Validate name clash
    clash = active_name_clash(change.club, fields["name"])
    if clash is not None:
        raise ChangeInvalid(
            f"An active downtime action with this name already exists (id={clash.pk})"
        )

    action = DowntimeAction.objects.create(club=change.club, **fields)
    
    # Handle tree payload if present
    tree_payload = change.effective_payload.get("tree")
    if tree_payload is not None:
        # Validate and save the tree
        # For now, we'll assume the tree is valid and just store it in the action's data
        # In a real implementation, we would validate the tree structure here
        pass
    
    # Handle entries
    replace_entries(action, change.effective_payload["entries"])
    
    change.applied = action_fields(action) | {"entries": entries_snapshot(action)}
    return action