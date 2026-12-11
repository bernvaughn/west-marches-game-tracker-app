"""Seed helpers for item tags.

``SRD_TAG_NAMES`` holds the ten SRD basic tag names seeded into each club.
``seed_club_tags`` creates any missing SRD tags for a club, matching by
lower-case name, and never renames or removes an existing tag.
"""

from items.models import ItemTag

SRD_TAG_NAMES = (
    "weapon",
    "sword",
    "martial",
    "light",
    "metal",
    "armor",
    "medium",
    "heavy",
    "shield",
    "ammunition",
)


def seed_club_tags(club) -> list[str]:
    """Create missing SRD tags for ``club`` and return their names.

    Matches existing tags by lower-case name, including retired tags, so an
    admin's renamed or retired SRD tag is never duplicated or renamed.
    Never removes a tag. Idempotent: a second run returns ``[]``.
    """
    existing = {
        name.lower() for name in ItemTag.objects.filter(club=club).values_list("name", flat=True)
    }
    created: list[str] = []
    for tag_name in SRD_TAG_NAMES:
        if tag_name.lower() not in existing:
            ItemTag.objects.create(club=club, name=tag_name)
            created.append(tag_name)
    return created
