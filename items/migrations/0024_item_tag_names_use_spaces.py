"""Rename item tags: underscores become single spaces, merged on a name clash."""

from collections import defaultdict

from django.db import migrations


def normalize_tag_name(name):
    """Fold case, underscores and runs of spaces (copied here; no app import)."""
    return " ".join(name.replace("_", " ").split()).lower()


def _tag_fk(through, item_tag):
    """The concrete FK of a through model that points at ItemTag."""
    for field in through._meta.get_fields():
        if (
            field.concrete
            and field.is_relation
            and field.remote_field.model == item_tag
        ):
            return field
    raise AssertionError(f"through model {through} has no ItemTag foreign key")


def _other_fk(through, item_tag, tag_field):
    """The concrete FK of a through model that points at the owning model."""
    for field in through._meta.get_fields():
        if (
            field.concrete
            and field.is_relation
            and field is not tag_field
        ):
            return field
    raise AssertionError(f"through model {through} has no owner foreign key")


def _move_m2m_rows(through, item_tag, other_ids, keeper_id):
    """Re-point through rows of the old tags to the keeper, skipping duplicates."""
    tag_field = _tag_fk(through, item_tag)
    other_field = _other_fk(through, item_tag, tag_field)
    tag_att = tag_field.attname
    other_att = other_field.attname
    rows = list(through.objects.filter(**{f"{tag_att}__in": other_ids}))
    for row in rows:
        if through.objects.filter(
            **{other_att: getattr(row, other_att), tag_att: keeper_id}
        ).exists():
            row.delete()
        else:
            setattr(row, tag_att, keeper_id)
            row.save(update_fields=[tag_att])


def rename_tag_names_to_spaces(apps, schema_editor):
    """Rename every tag so underscores become single spaces.

    Per club, tags that normalize to the same key are merged: the keeper keeps
    its color and retired flag, and the other tags' item, enchantment, shop and
    adventure rows move to it before they are deleted. Groups whose names only
    differ in case are left alone (0023 handled lower-casing).
    """
    item_tag = apps.get_model("items", "ItemTag")
    item = apps.get_model("items", "Item")
    enchantment = apps.get_model("items", "Enchantment")
    shop_department = apps.get_model("shops", "ShopDepartment")
    shop_buy_tag_entry = apps.get_model("shops", "ShopBuyTagEntry")
    adventure_choice = apps.get_model("downtime", "AdventureChoice")

    tag_sets = (
        "tags_added",
        "tags_removed",
        "require_all",
        "require_any",
        "require_none",
    )

    tags_by_club = defaultdict(list)
    for tag in item_tag.objects.all():
        tags_by_club[tag.club_id].append(tag)

    for club_id, tags in tags_by_club.items():
        groups = defaultdict(list)
        for tag in tags:
            groups[normalize_tag_name(tag.name)].append(tag)

        for key, group in groups.items():
            # Case-only groups were left alone by 0023 on purpose.
            if all(tag.name.lower() == key for tag in group):
                continue

            ordered = sorted(group, key=lambda tag: tag.pk)
            keeper = next((tag for tag in ordered if "_" not in tag.name), ordered[0])
            keeper_id = keeper.pk
            others = [tag for tag in ordered if tag.pk != keeper.pk]
            other_ids = [tag.pk for tag in others]
            if other_ids:
                # Item.tags.
                _move_m2m_rows(item.tags.through, item_tag, other_ids, keeper_id)

            # The five Enchantment tag sets.
            for field_name in tag_sets:
                _move_m2m_rows(
                    getattr(enchantment, field_name).through, item_tag, other_ids, keeper_id
                )

            affected_shops = set()
            # ShopDepartment.tag: delete the old row on a clash in the same shop,
            # then renumber that shop's positions 1..n.
            for department in shop_department.objects.filter(tag_id__in=other_ids):
                if shop_department.objects.filter(
                    shop_id=department.shop_id, tag_id=keeper_id
                ).exists():
                    department.delete()
                else:
                    department.tag_id = keeper_id
                    department.save(update_fields=["tag_id"])
                affected_shops.add(department.shop_id)

            # ShopBuyTagEntry.tag: keep the keeper's entry on a clash in the
            # same shop.
            for entry in shop_buy_tag_entry.objects.filter(tag_id__in=other_ids):
                if shop_buy_tag_entry.objects.filter(
                    shop_id=entry.shop_id, tag_id=keeper_id
                ).exists():
                    entry.delete()
                else:
                    entry.tag_id = keeper_id
                    entry.save(update_fields=["tag_id"])

            # AdventureChoice.gate_tag (PROTECT): it must move or the delete fails.
            adventure_choice.objects.filter(gate_tag_id__in=other_ids).update(
                gate_tag_id=keeper_id
            )

            item_tag.objects.filter(pk__in=other_ids).delete()
            keeper.name = key
            keeper.save(update_fields=["name"])

            # Renumber the positions of every shop that lost a department row.
            for shop_id in affected_shops:
                departments = list(
                    shop_department.objects.filter(shop_id=shop_id).order_by("position", "id")
                )
                for index, department in enumerate(departments, start=1):
                    department.position = 100000 + index
                shop_department.objects.bulk_update(departments, ["position"])
                for index, department in enumerate(departments, start=1):
                    department.position = index
                shop_department.objects.bulk_update(departments, ["position"])


class Migration(migrations.Migration):
    dependencies = [
        ("items", "0023_lowercase_item_tag_names"),
        ("shops", "0013_shopbuytagentry"),
        ("downtime", "0004_adventure_contract"),
    ]

    operations = [
        migrations.RunPython(rename_tag_names_to_spaces, migrations.RunPython.noop),
    ]
