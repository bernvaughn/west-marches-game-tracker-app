"""Agent tools: read subclasses, feats and features (A76). Stubs: M1 fills them."""

from typing import Any

from .paging import paginate_list
from .server import agent_tool


@agent_tool(read_only=True)
def list_subclasses(
    ctx,
    class_id: int | None = None,
    active_only: bool = False,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    """List the subclasses of this club's classes.

    Read only. Club scoped. Any connection may read. `class_id` limits the list
    to one class (from list_character_options). `active_only` hides deactivated
    subclasses.

    Each row: subclass_id, class_id, class_name, name, description, sort_order,
    is_active, is_srd. Rows are ordered by class sort order and name, then
    sort_order, name, id. Returns subclasses, total, has_more, offset and limit.
    """
    rows, meta = paginate_list([], limit, offset)
    return {"subclasses": rows, **meta}


@agent_tool(read_only=True)
def list_feats(
    ctx,
    category: str = "",
    active_only: bool = False,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    """List this club's feats.

    Read only. Club scoped. Any connection may read. `category` is blank for
    all, or origin, general, fighting_style, epic_boon or other. `active_only`
    hides deactivated feats.

    Each row: feat_id, name, category, prerequisite, repeatable, description,
    sort_order, is_active, is_srd. Rows are ordered by sort_order, name, id.
    Returns feats, total, has_more, offset and limit.
    """
    rows, meta = paginate_list([], limit, offset)
    return {"feats": rows, **meta}


@agent_tool(read_only=True)
def list_option_features(
    ctx,
    source_type: str = "",
    source_id: int | None = None,
    active_only: bool = False,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    """List the features of species, classes, subclasses and backgrounds.

    Read only. Club scoped. Any connection may read. `source_type` is blank for
    all, or species, classes, subclasses or backgrounds. `source_id` limits the
    list to one source. `active_only` hides deactivated features.

    Each row: feature_id, source_type, source_id, source_name, name, level,
    description, sort_order, is_active, is_srd, grants_skills, grants_saves,
    choice_kind, choice_count, choice_from and options. Each option has
    option_id, name, description, sort_order and is_active. Rows are ordered by
    source type, source, level, sort_order, name, id. Returns features, total,
    has_more, offset and limit.
    """
    rows, meta = paginate_list([], limit, offset)
    return {"features": rows, **meta}
