"""Club column helper for admin classes that reach their club through a parent."""

from django.contrib import admin


def club_column(path):
    """Return an admin method that shows the club at the end of ``path``.

    ``path`` is a ``__`` separated chain of attributes, for example
    ``"character__club"``. A null link on the way gives None.
    """

    @admin.display(description="Club", ordering=f"{path}__name")
    def row_club(self, obj):
        current = obj
        for part in path.split("__"):
            current = getattr(current, part, None)
            if current is None:
                return None
        return current

    row_club.club_path = path
    return row_club
