"""Sort a list by a URL key, for the shared sortable table header.

Model: ``player_items/views/review.py``. A view calls ``sort_from_request`` with the
sortable fields, uses ``sort.order_by`` on its queryset, and passes ``sort`` to the
template. The template draws each header with ``components/sort_header.html``:

    {% include "components/sort_header.html" with col=sort.columns.name label="Name" %}

GET values: ``sort`` (a key from ``fields``) and ``dir`` (``asc`` or ``desc``). The
header links keep the other GET values such as ``q`` and drop ``page``.
"""

from dataclasses import dataclass, field

from django.db.models import F


@dataclass(frozen=True)
class SortColumn:
    key: str
    active: bool
    direction: str  # the direction this column is sorted in; "asc" when not active
    aria: str  # "ascending", "descending" or "none"
    url: str  # "?..." link that sorts by this column


@dataclass(frozen=True)
class Sort:
    key: str
    direction: str
    order_by: list = field(default_factory=list)
    columns: dict = field(default_factory=dict)


def sort_from_request(request, fields, default):
    """Read ``?sort=`` and ``?dir=``; return a ``Sort``.

    ``fields`` maps a URL key to an order-by expression (a name or a Django
    expression). ``default`` is a key in ``fields``; a leading ``-`` means
    descending. An unknown key falls back to the default key and direction, and a
    bad ``dir`` falls back to ``asc``.
    """
    default_dir = "desc" if default.startswith("-") else "asc"
    default_key = default.lstrip("-")
    key = request.GET.get("sort", "")
    if key in fields:
        direction = request.GET.get("dir")
        direction = direction if direction in ("asc", "desc") else "asc"
    else:
        key, direction = default_key, default_dir

    expression = fields[key]
    if isinstance(expression, str):
        expression = F(expression)
    ordering = (
        expression.desc(nulls_last=True) if direction == "desc" else expression.asc(nulls_last=True)
    )

    columns = {}
    for name in fields:
        active = name == key
        next_dir = ("asc" if direction == "desc" else "desc") if active else "asc"
        params = request.GET.copy()
        params.pop("page", None)
        params["sort"] = name
        params["dir"] = next_dir
        columns[name] = SortColumn(
            key=name,
            active=active,
            direction=direction if active else "asc",
            aria=("ascending" if direction == "asc" else "descending") if active else "none",
            url="?" + params.urlencode(),
        )
    return Sort(key=key, direction=direction, order_by=[ordering, "pk"], columns=columns)
