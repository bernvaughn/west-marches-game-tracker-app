import ast
import re

from django.db import migrations

_PRINTED_LIST = re.compile(r"^\s*\[.*\]\s*$")


def _split_line(line):
    try:
        parsed = ast.literal_eval(line.strip())
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        parsed = None
    if isinstance(parsed, (list, tuple)):
        return [str(item) for item in parsed]
    return line.strip()[1:-1].split(",")


def _clean(part):
    text = str(part).strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        text = text[1:-1].strip()
    return text


def _join(parts):
    seen = set()
    result = []
    for part in parts:
        name = _clean(part)
        if name and name.casefold() not in seen:
            seen.add(name.casefold())
            result.append(name)
    return ", ".join(result)


def _fixed(value):
    """New text when a line is a printed list, else None (value stays as is)."""

    lines = (value or "").splitlines()
    if not any(_PRINTED_LIST.match(line) for line in lines):
        return None
    out = [_join(_split_line(line)) if _PRINTED_LIST.match(line) else line for line in lines]
    return "\n".join(out)


def _merged(base_text, enchantment_text):
    parts = [text for text in (base_text, enchantment_text) if text and text.strip()]
    return "\n\n".join(parts)


def fix_printed_traits(apps, schema_editor):
    Item = apps.get_model("items", "Item")
    Enchantment = apps.get_model("items", "Enchantment")

    changed_items = set()
    for item in Item.objects.exclude(traits="").only("id", "traits").iterator():
        new = _fixed(item.traits)
        if new is not None and new != item.traits:
            item.traits = new
            item.save(update_fields=["traits"])
            changed_items.add(item.pk)

    changed_enchantments = set()
    for ench in Enchantment.objects.exclude(traits="").only("id", "traits").iterator():
        new = _fixed(ench.traits)
        if new is not None and new != ench.traits:
            ench.traits = new
            ench.save(update_fields=["traits"])
            changed_enchantments.add(ench.pk)

    if not (changed_items or changed_enchantments):
        return
    generated = (
        Item.objects.filter(base_item__isnull=False)
        .select_related("base_item", "enchantment")
        .only("id", "traits", "base_item__traits", "enchantment__traits")
    )
    for item in generated.iterator():
        if item.base_item_id not in changed_items and item.enchantment_id not in changed_enchantments:
            continue
        merged = _merged(item.base_item.traits, item.enchantment.traits)
        if merged != item.traits:
            item.traits = merged
            item.save(update_fields=["traits"])


class Migration(migrations.Migration):
    dependencies = [
        ("items", "0018_item_leaves_behind_item_leaves_behind_qty_and_more"),
    ]

    operations = [
        migrations.RunPython(fix_printed_traits, migrations.RunPython.noop),
    ]
