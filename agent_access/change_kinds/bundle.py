# Overlap rule: two starting children in one bundle must not overlap on
    # (template_id, table, class or background name, level range).
    # We check this by comparing the cleaned payloads of all starting children.
    starting_children = [c for c in cleaned_children if c["kind"] in ("starting_class_entry", "starting_class_entry_remove", "starting_background_entry", "starting_background_entry_remove", "starting_level_grant", "starting_magic_entitlement", "starting_level_remove", "starting_magic_remove")]
    # Sort starting_children by temp_id to ensure all pairs are checked
    starting_children = sorted(starting_children, key=lambda c: c["temp_id"])
    for i, child_i in enumerate(starting_children):