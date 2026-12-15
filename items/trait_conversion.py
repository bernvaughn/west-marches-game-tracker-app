"""Turn item and enchantment traits into club tags (U323).

``convert_traits`` takes the model classes, so the data migration passes the
historical models and tests pass the real ones. No model import happens here.
"""

from .traits import _PRINTED_LIST, _clean_part, _split_line

TAG_NAME_MAX = 40


def _raw_parts(text):
    """Comma parts of ``text``; a part with an open bracket takes the next parts."""

    parts = []
    for line in str(text or "").splitlines():
        pending = ""
        for piece in _split_line(line):
            piece = f"{pending}, {piece.strip()}" if pending else piece
            if piece.count("(") > piece.count(")") and not _PRINTED_LIST.match(line):
                pending = piece
                continue
            pending = ""
            parts.append(piece)
        if pending:
            parts.append(pending)
    return parts


def split_traits(text):
    """Return ``(tag_names, extras)`` for trait text. No text is dropped.

    A bracket value goes to ``extras`` and the text before the bracket is the
    tag. An empty name, or one over 40 characters, sends the whole part to
    ``extras``. Tag names are unique ignoring case.
    """

    names = []
    seen = set()
    extras = []
    for raw in _raw_parts(text):
        part = _clean_part(raw)
        if not part:
            continue
        name = part
        extra = ""
        if "(" in part:
            index = part.index("(")
            name = part[:index].strip()
            rest = part[index:].strip()
            if part.count("(") == 1 and rest.endswith(")"):
                extra = rest[1:-1].strip()
            else:
                extra = rest
        if not name or len(name) > TAG_NAME_MAX:
            extras.append(part)
            continue
        if extra:
            extras.append(extra)
        key = name.casefold()
        if key not in seen:
            seen.add(key)
            names.append(name)
    return names, extras


def append_to_description(description, extras):
    """Description, a blank line, then one extra per line. Unchanged without extras."""

    if not extras:
        return description
    block = "\n".join(extras)
    if description and description.strip():
        return f"{description}\n\n{block}"
    return block


def _merged_text(base_text, enchantment_text):
    parts = [text for text in (base_text, enchantment_text) if text and text.strip()]
    return "\n\n".join(parts)


def convert_traits(Item, Enchantment, ItemTag, write):
    """Move every trait to a tag of its club. Report per club through ``write``."""

    tags = ItemTag._base_manager
    items = Item._base_manager
    enchantments = Enchantment._base_manager
    cache = {}  # club id -> {casefold name: tag}
    created = {}  # club id -> [names]
    gained = {}  # club id -> {tag id: [tag name, items, enchantments]}

    def club_tags(club_id):
        if club_id not in cache:
            cache[club_id] = {t.name.casefold(): t for t in tags.filter(club_id=club_id)}
        return cache[club_id]

    def tag_for(club_id, name):
        known = club_tags(club_id)
        tag = known.get(name.casefold())
        if tag is None:
            tag = tags.create(club_id=club_id, name=name)
            known[name.casefold()] = tag
            created.setdefault(club_id, []).append(name)
        return tag

    def note_gain(club_id, tag, index):
        if tag.name in created.get(club_id, []):
            return
        entry = gained.setdefault(club_id, {}).setdefault(tag.pk, [tag.name, 0, 0])
        entry[index] += 1

    def add_tags(club_id, manager, tag_list, index):
        have = set(manager.values_list("pk", flat=True))
        new = [tag for tag in tag_list if tag.pk not in have]
        if new:
            manager.add(*new)
        for tag in new:
            note_gain(club_id, tag, index)

    changed_enchantments = set()
    for ench in enchantments.exclude(traits="").iterator():
        names, extras = split_traits(ench.traits)
        add_tags(ench.club_id, ench.tags_added, [tag_for(ench.club_id, n) for n in names], 2)
        ench.description = append_to_description(ench.description, extras)
        ench.traits = ""
        ench.save(update_fields=["description", "traits"])
        changed_enchantments.add(ench.pk)

    changed_items = set()
    for item in items.exclude(traits="").filter(base_item__isnull=True).iterator():
        names, extras = split_traits(item.traits)
        add_tags(item.club_id, item.tags, [tag_for(item.club_id, n) for n in names], 1)
        item.description = append_to_description(item.description, extras)
        item.traits = ""
        item.save(update_fields=["description", "traits"])
        changed_items.add(item.pk)

    generated = items.filter(base_item__isnull=False).select_related("base_item", "enchantment")
    for item in generated.iterator():
        base, ench = item.base_item, item.enchantment
        if not (base.pk in changed_items or ench.pk in changed_enchantments or item.traits):
            continue
        item.description = _merged_text(base.description, ench.description)
        item.traits = ""
        item.save(update_fields=["description", "traits"])
        ids = set(base.tags.values_list("pk", flat=True))
        ids |= set(ench.tags_added.values_list("pk", flat=True))
        ids -= set(ench.tags_removed.values_list("pk", flat=True))
        have = set(item.tags.values_list("pk", flat=True))
        if ids != have:
            item.tags.set(ids)
        by_id = {t.pk: t for t in club_tags(item.club_id).values()}
        for pk in ids - have:
            if pk in by_id:
                note_gain(item.club_id, by_id[pk], 1)

    for club_id in sorted(set(created) | set(gained)):
        write(f"Club {club_id}:\n")
        if created.get(club_id):
            write(f"  created tags: {', '.join(created[club_id])}\n")
        if gained.get(club_id):
            bits = []
            for name, n_items, n_ench in sorted(
                gained[club_id].values(), key=lambda e: e[0].lower()
            ):
                counts = []
                if n_items:
                    counts.append(f"+{n_items} item{'s' if n_items != 1 else ''}")
                if n_ench:
                    counts.append(f"+{n_ench} enchantment{'s' if n_ench != 1 else ''}")
                bits.append(f"{name} ({', '.join(counts)})")
            write(f"  existing tags that gained items: {', '.join(bits)}\n")
