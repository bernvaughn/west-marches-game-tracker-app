"""Rules editions: which rule set an option row belongs to."""

from django.db.models import Case, IntegerField, Q, Value, When

BOTH = ""
EDITION_2014 = "2014"
EDITION_2024 = "2024"

EDITION_CHOICES = [
    (BOTH, "Both editions"),
    (EDITION_2014, "2014 rules (SRD 5.1)"),
    (EDITION_2024, "2024 rules (SRD 5.2.1)"),
]
CLUB_EDITION_CHOICES = [
    (EDITION_2024, "2024 rules (SRD 5.2.1)"),
    (EDITION_2014, "2014 rules (SRD 5.1)"),
]
DEFAULT_EDITION = EDITION_2024
# Editions the SRD seed adds by default.
SEEDED_EDITIONS = (EDITION_2024, EDITION_2014)

EDITION_INPUTS = (EDITION_2014, EDITION_2024, "both")
EDITION_LABELS = {
    BOTH: "Both editions",
    EDITION_2014: "2014 rules",
    EDITION_2024: "2024 rules",
}

BACKFILL_SPECIES = ("orc", "aasimar")


def edition_q(edition, prefix=""):
    """Return a Q that matches rows tagged for both editions or for `edition`."""
    return Q(**{f"{prefix}edition": BOTH}) | Q(**{f"{prefix}edition": edition})


def clash_q(edition, prefix=""):
    """Return a Q for rows that clash with a row of `edition`.

    A "both" row clashes with every edition. Other rows clash with their own
    edition and with "both" rows.
    """
    if edition == BOTH:
        return Q()
    return edition_q(edition, prefix)


def club_edition(club):
    """Return the club's rules edition, 2024 until the club has the field."""
    return getattr(club, "rules_edition", "") or DEFAULT_EDITION


def prefer_edition(qs, edition):
    """Return the best row for `edition`: its own, then "both", then any other."""
    rank = Case(
        When(edition=edition, then=Value(0)),
        When(edition=BOTH, then=Value(1)),
        default=Value(2),
        output_field=IntegerField(),
    )
    return qs.annotate(_edition_rank=rank).order_by("_edition_rank", "pk").first()


def backfill_editions(subclass_model, feat_model, feature_model, species_model):
    """Tag the SRD rows seeded before editions existed as 2024.

    Works on real or historical models, so a migration can call it.
    Migration 0009 retags the Goliath features to 2024 later.
    """
    subclass_model.objects.filter(is_srd=True).update(edition=EDITION_2024)
    feat_model.objects.filter(is_srd=True).update(edition=EDITION_2024)
    feature_model.objects.filter(is_srd=True).exclude(species__name__iexact="goliath").update(
        edition=EDITION_2024
    )
    for name in BACKFILL_SPECIES:
        species_model.objects.filter(name__iexact=name).update(edition=EDITION_2024)


def parse_edition(raw):
    """Return the model value for an edition input, or None when it is invalid.

    "both" and "" give "". "2014" and "2024" give themselves.
    """
    if not isinstance(raw, str):
        return None
    value = raw.strip().lower()
    if value in ("", "both"):
        return BOTH
    if value in (EDITION_2014, EDITION_2024):
        return value
    return None


def edition_label(value):
    """Return the short label for an edition value."""
    return EDITION_LABELS.get(value, value)


def covers(outer, inner):
    """Return True when an `outer` edition holds every row of the `inner` edition."""
    return outer == BOTH or outer == inner
