"""Helpers for a shop's ordered department tag list (U259).

Departments are ``ShopDepartment`` rows. A tag stays in the list even when it
is retired (decision 3); retired tags are skipped when grouping, not here.
"""

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import MAX_DEPARTMENTS, ShopDepartment


def validate_department_tags(club, tags):
    """Check ``tags`` for a shop in ``club``.

    ``tags`` is a list of ``ItemTag``. Raises ``ValidationError`` when a tag
    belongs to another club (the message names the tag), when a tag repeats,
    or when there are more than ``MAX_DEPARTMENTS`` tags. Returns the list
    unchanged. Retired tags are allowed here.
    """
    seen = set()
    for tag in tags:
        if tag.club_id != club.pk:
            raise ValidationError(f'"{tag.name}" is not a tag of this club.')
        if tag.pk in seen:
            raise ValidationError(f'"{tag.name}" appears more than once.')
        seen.add(tag.pk)
    if len(tags) > MAX_DEPARTMENTS:
        raise ValidationError(f"A shop can have at most {MAX_DEPARTMENTS} departments.")
    return tags


def set_departments(shop, tags):
    """Replace the shop's department list with ``tags`` in one transaction.

    Validates first, so a bad list leaves the old rows untouched. Deletes all
    rows, then creates positions 1..n, because the ``(shop, position)``
    unique constraint would clash on a reorder. An empty list clears the
    list. Returns the new ordered list of ``ShopDepartment`` rows.
    """
    tags = validate_department_tags(shop.club, tags)
    with transaction.atomic():
        shop.departments.all().delete()
        departments = [
            ShopDepartment(shop=shop, tag=tag, position=position)
            for position, tag in enumerate(tags, start=1)
        ]
        ShopDepartment.objects.bulk_create(departments)
    return shop.ordered_departments()


def department_tag_names(shop):
    """Return the shop's department tag names as strings, in position order.

    Includes retired tags.
    """
    return [department.tag.name for department in shop.ordered_departments()]
