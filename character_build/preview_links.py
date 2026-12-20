"""Build "Try a build" URLs that open with one club option already picked."""

from urllib.parse import urlencode

from django.urls import reverse

from character_options.editions import club_edition
from character_options.models import Background, CharacterClass, OptionFeature, Species, Subclass

from . import preview

DEFAULT_SUBCLASS_LEVEL = 3


class PreviewLinks:
    """Make preview URLs for a club. Caches the lookups so a page costs few queries.

    A feature with class role "Added class only" is treated like any other feature.
    It shows on the sheet only when the class is a second class.
    """

    def __init__(self, club):
        self.club = club
        self._base = reverse("character_build:preview", args=[club.slug])
        self._levels = {}
        self._first = {}

    def _effective(self, edition):
        return edition or club_edition(self.club)

    def subclass_level(self, class_id, edition=""):
        """Return the lowest level of the class's subclass choice feature, else 3."""
        effective = self._effective(edition)
        key = (class_id, effective)
        if key not in self._levels:
            level = (
                OptionFeature.objects.for_club(self.club)
                .filter(
                    character_class_id=class_id,
                    choice_kind="subclass",
                    choice_count__gt=0,
                    is_active=True,
                    class_role__in=("any", "first"),
                    edition__in=("", effective),
                )
                .order_by("level")
                .values_list("level", flat=True)
                .first()
            )
            self._levels[key] = level or DEFAULT_SUBCLASS_LEVEL
        return self._levels[key]

    def _first_class(self, edition):
        effective = self._effective(edition)
        if effective not in self._first:
            self._first[effective] = (
                CharacterClass.objects.for_club(self.club)
                .filter(is_active=True, edition__in=("", effective))
                .order_by("sort_order", "name", "pk")
                .values_list("pk", flat=True)
                .first()
            )
        return self._first[effective]

    def _with_first_class(self, edition, level, **kwargs):
        class_id = self._first_class(edition)
        classes = (preview.ClassPick(class_id, level),) if class_id else ()
        return preview.PreviewInput(classes=classes, edition=edition, **kwargs)

    def _subclass_input(self, sub, edition, level=None):
        base = self.subclass_level(sub.character_class_id, edition)
        pick = preview.ClassPick(sub.character_class_id, max(level or 0, base), sub.pk)
        return preview.PreviewInput(classes=(pick,), edition=edition)

    def _feature_input(self, feature, source):
        source = source or (
            feature.species or feature.character_class or feature.subclass or feature.background
        )
        edition = feature.edition or source.edition
        if isinstance(source, CharacterClass):
            pick = preview.ClassPick(source.pk, feature.level)
            return preview.PreviewInput(classes=(pick,), edition=edition)
        if isinstance(source, Subclass):
            return self._subclass_input(source, edition, feature.level)
        return self._input(source, edition, feature.level)

    def _input(self, obj, edition, level=1):
        if isinstance(obj, Species):
            return self._with_first_class(edition, level, species_id=obj.pk)
        if isinstance(obj, Background):
            return self._with_first_class(edition, level, background_id=obj.pk)
        raise TypeError(f"Cannot preview {type(obj).__name__}")

    def url(self, obj, source=None):
        if isinstance(obj, OptionFeature):
            inp = self._feature_input(obj, source)
        elif isinstance(obj, CharacterClass):
            pick = preview.ClassPick(obj.pk, 1)
            inp = preview.PreviewInput(classes=(pick,), edition=obj.edition)
        elif isinstance(obj, Subclass):
            edition = obj.edition or obj.character_class.edition
            inp = self._subclass_input(obj, edition)
        elif isinstance(obj, Species | Background):
            inp = self._input(obj, obj.edition)
        else:
            raise TypeError(f"Cannot preview {type(obj).__name__}")
        return f"{self._base}?{urlencode(preview.to_params(inp), doseq=True)}"


def preview_url(club, obj, source=None):
    return PreviewLinks(club).url(obj, source)
