"""Check that a code tree can still write to a migrated database.

Usage: DATABASE_PATH=<file> python scripts/ci_rollback_smoke.py <code tree>

Run it with the OLD release's Python. The tree on argv[1] goes first on
sys.path, so the old models are the ones that run. Exit 0 and print "ok" on
success. Exit 1 on any error. Exit 2 when DATABASE_PATH is unset.
"""

import os
import sys
import traceback
import uuid


def main(argv):
    if len(argv) != 2:
        print("usage: ci_rollback_smoke.py <code tree>", file=sys.stderr)
        return 2
    if not os.environ.get("DATABASE_PATH"):
        print("DATABASE_PATH is not set. Refusing to touch a real database.", file=sys.stderr)
        return 2

    tree = os.path.abspath(argv[1])
    sys.path[0] = tree
    os.chdir(tree)
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"

    try:
        import django

        django.setup()

        from django.contrib.auth import get_user_model
        from django.db import transaction

        from accounts.models import Club, Membership
        from player_characters.models import Character

        suffix = uuid.uuid4().hex[:10]
        with transaction.atomic():
            user = get_user_model().objects.create_user(
                email=f"smoke-{suffix}@example.com", password="smoke-pass-123"
            )
            club = Club.objects.create(name=f"Smoke {suffix}", slug=f"smoke-{suffix}")
            membership = Membership.objects.create(user=user, club=club)
            character = Character.objects.create(
                club=club, owner=membership, name=f"Smoke {suffix}"
            )
    except Exception:
        traceback.print_exc()
        print("FAILED: the code tree could not write to the database.", file=sys.stderr)
        return 1

    print(f"ok {user.pk} {club.pk} {membership.pk} {character.pk}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
