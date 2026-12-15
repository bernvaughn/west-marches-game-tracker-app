"""Rules editions: which rule set an option row belongs to."""

from django.db.models import Q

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
# Editions the SRD seed adds by default. The 2014 set stays closed until it is ready.
SEEDED_EDITIONS = (EDITION_2024,)

BACKFILL_SPECIES = ("orc", "aasimar")


def edition_q(edition, prefix=""):
    """Return a Q that matches rows tagged for both editions or for `edition`."""
    return Q(**{f"{prefix}edition": BOTH}) | Q(**{f"{prefix}edition": edition})


def backfill_editions(subclass_model, feat_model, feature_model, species_model):
    """Tag the SRD rows seeded before editions existed as 2024.

    Works on real or historical models, so a migration can call it.
    Goliath features stay tagged for both editions.
    """
    subclass_model.objects.filter(is_srd=True).update(edition=EDITION_2024)
    feat_model.objects.filter(is_srd=True).update(edition=EDITION_2024)
    feature_model.objects.filter(is_srd=True).exclude(species__name__iexact="goliath").update(
        edition=EDITION_2024
    )
    for name in BACKFILL_SPECIES:
        species_model.objects.filter(name__iexact=name).update(edition=EDITION_2024)
