"""Pure grouping of shop stock rows into department shelves (U260, U261).

No database access of its own: callers pass rows whose ``item.tags`` are
already prefetched, and ``ShopDepartment`` rows ordered by position.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Section:
    """One shelf section: a department, "General", or the plain shelf."""

    key: str  # tag id as a string, "general", or "plain"
    tag_name: str | None
    rows: list = field(default_factory=list)


@dataclass(frozen=True)
class Shelves:
    """The grouped result. ``plain`` is True when there is no active department."""

    sections: list
    plain: bool


def group_rows(rows, departments):
    """Group ``rows`` into department sections.

    ``departments`` is an iterable of ``ShopDepartment`` rows, already ordered
    by position; they are sorted by position defensively. A department whose
    tag is retired is skipped. Each row goes in the first non-retired
    department whose tag the row's item has; otherwise in "General".
    Rows keep their input order inside a section. Empty sections are dropped
    and "General" comes last with ``tag_name=None`` and key ``"general"``.

    With no active departments (an empty list, or only retired tags) all rows
    go in one plain section with key ``"plain"`` and ``plain=True``; with no
    rows at all the result is ``Shelves(sections=[], plain=True)``.
    """
    active = sorted(
        (department for department in departments if not department.tag.retired),
        key=lambda department: department.position,
    )
    rows = list(rows)
    if not active:
        if not rows:
            return Shelves(sections=[], plain=True)
        return Shelves(
            sections=[Section(key="plain", tag_name=None, rows=rows)],
            plain=True,
        )

    buckets = {department.tag_id: [] for department in active}
    general = []
    for row in rows:
        row_tag_ids = {tag.pk for tag in row.item.tags.all()}
        for department in active:
            if department.tag_id in row_tag_ids:
                buckets[department.tag_id].append(row)
                break
        else:
            general.append(row)

    sections = [
        Section(
            key=str(department.tag_id),
            tag_name=department.tag.name,
            rows=buckets[department.tag_id],
        )
        for department in active
        if buckets[department.tag_id]
    ]
    if general:
        sections.append(Section(key="general", tag_name=None, rows=general))
    return Shelves(sections=sections, plain=False)
