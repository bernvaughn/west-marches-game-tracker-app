"""Agent tool: list features and feats whose text states a rule no effect carries."""

from typing import Any

from character_options import effect_hints
from character_options.models import Feat, FeatureOption, OptionFeature

from .paging import paginate_list
from .server import ToolError, agent_tool

_SOURCE_TYPES = ("feature", "feature_option", "feat")
_ORDER = {name: rank for rank, name in enumerate(_SOURCE_TYPES)}
_OWNERS = ("species", "character_class", "subclass", "background")


def _owner_name(feature):
    for field in _OWNERS:
        owner = getattr(feature, field)
        if owner is not None:
            return owner.name
    return ""


def _rows(source_type, obj, *, owner, feature_id, is_srd, source_kind, include_dismissed):
    dismissed_keys = set(obj.effect_hints_dismissed or [])
    hints = effect_hints.find_hints(
        obj.description, obj.effects or [], source_kind=source_kind, dismissed=()
    )
    rows = []
    for hint in hints:
        dismissed = hint.key in dismissed_keys
        if dismissed and not include_dismissed:
            continue
        suggested = {k: v for k, v in hint.effect.items() if k != "id"}
        rows.append(
            {
                "source_type": source_type,
                "id": obj.pk,
                "name": obj.name,
                "owner": owner,
                "feature_id": feature_id,
                "is_srd": is_srd,
                "hint_key": hint.key,
                "matched_text": hint.matched,
                "suggested_effect": suggested,
                "dismissed": dismissed,
            }
        )
    return rows


@agent_tool(read_only=True)
def list_effect_gaps(
    ctx,
    source_type: str = "",
    active_only: bool = True,
    include_dismissed: bool = False,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    """List features, feature options and feats whose text states a rule no effect carries.

    Read only. Club scoped. Any connection may read. `source_type` is blank for all, or
    feature, feature_option or feat. `active_only` (default true) hides deactivated rows.
    A hint the GM dismissed is hidden unless `include_dismissed` is true. A rule that an
    effect already carries never shows.

    Each row: source_type, id, name, owner (the species, class, subclass or background
    name; the feat category for a feat), feature_id (for a feature option, else null),
    is_srd, hint_key, matched_text, suggested_effect and dismissed. Rows are ordered by
    source type, owner, name, id and hint_key. Returns gaps, total, has_more, offset and
    limit.

    To fix a gap, read the current effects with list_option_features or list_feats, then
    send them with the suggested effect added. For a feature, call
    propose_option_feature_update(feature_id=id, effects=current + [suggested_effect]).
    For a feat, call propose_feat_update(feat_id=id, effects=current + [suggested_effect]).
    For a feature option, call propose_option_feature_update on feature_id. Its `options`
    list replaces all options, so send every option and add the suggested effect to the
    `effects` of this one. The suggested effect has no id, so the app gives it a free one.
    """
    source_type = source_type.strip()
    if source_type and source_type not in _SOURCE_TYPES:
        raise ToolError(
            f"Unknown source_type {source_type!r}. Use feature, feature_option or feat."
        )
    wanted = (source_type,) if source_type else _SOURCE_TYPES
    club = ctx.club
    related = tuple(_OWNERS)
    rows = []
    if "feature" in wanted:
        qs = OptionFeature.objects.for_club(club).select_related(*related)
        if active_only:
            qs = qs.filter(is_active=True)
        for f in qs:
            rows += _rows(
                "feature",
                f,
                owner=_owner_name(f),
                feature_id=None,
                is_srd=f.is_srd,
                source_kind="feature",
                include_dismissed=include_dismissed,
            )
    if "feature_option" in wanted:
        qs = FeatureOption.objects.filter(feature__club=club).select_related(
            "feature", *(f"feature__{name}" for name in related)
        )
        if active_only:
            qs = qs.filter(is_active=True, feature__is_active=True)
        for o in qs:
            rows += _rows(
                "feature_option",
                o,
                owner=_owner_name(o.feature),
                feature_id=o.feature_id,
                is_srd=o.feature.is_srd,
                source_kind="option",
                include_dismissed=include_dismissed,
            )
    if "feat" in wanted:
        qs = Feat.objects.for_club(club)
        if active_only:
            qs = qs.filter(is_active=True)
        for f in qs:
            rows += _rows(
                "feat",
                f,
                owner=f.category,
                feature_id=None,
                is_srd=f.is_srd,
                source_kind="feat",
                include_dismissed=include_dismissed,
            )
    rows.sort(
        key=lambda r: (_ORDER[r["source_type"]], r["owner"], r["name"], r["id"], r["hint_key"])
    )
    page, meta = paginate_list(rows, limit, offset)
    return {"gaps": page, **meta}
