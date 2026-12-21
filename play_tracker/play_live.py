"""Feature text and spell details for the play copy, read live from the database."""

from character_build import build as build_module
from character_options.models import Feat, OptionFeature
from spells.models import Spell

GROUP_LABELS = (
    ("class", "Class"),
    ("subclass", "Subclass"),
    ("species", "Species"),
    ("background", "Background"),
    ("feat", "Feats"),
)


def _stored_entries(copy, tracker):
    """Return the stored feature entries, or build them for a copy that has none."""
    stored = tracker.reference.get("active_features")
    if stored is not None:
        return [dict(e) for e in stored]
    numbers = {f["name"]: f["text"] for f in tracker.reference.get("features", [])}
    entries = []
    for row in build_module.active_features(copy.character):
        entry = row.feature if row.feature is not None else row.feat
        entries.append(
            {
                "kind": "feature" if row.feature is not None else "feat",
                "id": entry.pk,
                "name": row.name,
                "group": row.source_kind,
                "source": row.source_name,
                "numbers": numbers.get(row.name, ""),
            }
        )
    return entries


def _descriptions(model, club, ids):
    if not ids:
        return {}
    rows = model.objects.filter(club=club, pk__in=ids, is_active=True).only("pk", "description")
    return {r.pk: r.description for r in rows}


def feature_groups(copy, tracker):
    """Return ``[(label, [entry])]``. Each entry has name, source, numbers, uses and text."""
    entries = _stored_entries(copy, tracker)
    club = copy.character.club
    texts = {
        "feature": _descriptions(
            OptionFeature, club, [e["id"] for e in entries if e["kind"] == "feature"]
        ),
        "feat": _descriptions(Feat, club, [e["id"] for e in entries if e["kind"] == "feat"]),
    }
    boxes = {b.key: b for b in tracker.boxes}
    by_group = {}
    for entry in entries:
        entry["text"] = texts[entry["kind"]].get(entry["id"], "")
        box = boxes.get(f"feature-{entry['id']}") if entry["kind"] == "feature" else None
        entry["uses"] = ""
        if box is not None:
            entry["uses"] = f"{box.count} uses" if box.count != 1 else "1 use"
            if box.detail:
                entry["uses"] = box.detail
        by_group.setdefault(entry["group"], []).append(entry)
    return [(label, by_group[key]) for key, label in GROUP_LABELS if key in by_group]


def spell_details(copy, tracker):
    """Return ``{spell_id: Spell}`` for the spells of the copy. One query."""
    ids = [r.spell_id for r in tracker.spells]
    if not ids:
        return {}
    spells = Spell.objects.filter(club=copy.character.club, pk__in=ids, is_active=True)
    return {s.pk: s for s in spells}
