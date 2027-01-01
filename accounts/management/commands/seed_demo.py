from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts import demo as accounts_demo
from agent_access import demo as agent_demo
from character_ac import demo as ac_demo
from character_build import demo as build_demo
from character_options.srd_seed import seed_srd_features
from downtime import demo as downtime_demo
from goals import demo as goals_demo
from items import demo as items_demo
from items.enchantment_seed import seed_club_enchantments
from items.srd_armor import seed_srd_armor
from items.srd_common_magic import seed_srd_common_magic
from items.srd_tags import tag_srd_items
from items.srd_weapons import seed_srd_weapons
from items.tags import seed_club_tags
from ledger import demo as ledger_demo
from mail import demo as mail_demo
from map import demo as map_demo
from newsletter import demo as newsletter_demo
from pets import demo as pets_demo
from play_sessions import demo as sessions_demo
from play_tracker import demo as play_tracker_demo
from player_characters import demo as characters_demo
from player_items import demo as player_items_demo
from quests import demo as quests_demo
from rewards import demo as rewards_demo
from shops import demo as shops_demo
from spells import demo as spells_demo
from spells.srd_seed import seed_srd_feature_spells, seed_srd_spells
from starting_equipment import demo as starting_equipment_demo
from wishlist import demo as wishlist_demo


class Command(BaseCommand):
    help = "Create demo data. Safe to run more than once."

    def add_arguments(self, parser):
        parser.add_argument(
            "--unusable-passwords",
            action="store_true",
            help="Give every demo user an unusable password.",
        )
        parser.add_argument(
            "--no-site-admin", action="store_true", help="Do not create the site admin."
        )

    def handle(self, *args, **options):
        unusable = options.get("unusable_passwords", False)
        no_admin = options.get("no_site_admin", False)
        with transaction.atomic():
            club, password = accounts_demo.seed(
                usable_passwords=not unusable, site_admin=not no_admin
            )
            items_demo.seed(club)

            # Seed starting equipment BEFORE characters so packs exist when demo gear is given.
            # Pass --force so an existing demo DB upgrades its default template
            # (demo data is disposable; admin edits to the demo template
            # are expected to be overwritten).
            call_command(
                "seed_starting_equipment",
                "--club",
                club.slug,
                "--force",
                stdout=self.stdout,
            )

            # Backfill SRD weights onto seeded demo items (never overwrites admin-set weights).
            call_command(
                "seed_item_weights",
                "--club",
                club.slug,
                "--apply",
                stdout=self.stdout,
            )

            # SRD armor numbers are a club-level definition, as in seed_new_club.
            seed_srd_armor(club)
            seed_srd_weapons(club)
            seed_srd_common_magic(club)

            # Item tags are a club-level definition: new clubs get them via seed_new_club,
            # so the demo club gets them here too (parity fix). Runs after items exist so
            # tag_srd_items can tag seeded SRD items such as Longsword.
            seed_club_tags(club)
            tag_srd_items(club)

            # Seed example enchantments and their tags.
            seed_club_enchantments(club)

            # Class, species and background features, as a new club gets them.
            seed_srd_features(club)
            seed_srd_spells(club)
            seed_srd_feature_spells(club)

            for module in (
                characters_demo,
                sessions_demo,
                shops_demo,
                quests_demo,
                map_demo,
                ledger_demo,
                downtime_demo,
                agent_demo,
                starting_equipment_demo,
                player_items_demo,
                pets_demo,
                mail_demo,
            ):
                module.seed(club)

            # These need the sessions, items, map and characters above. The wrap-up comes
            # before the goals and the newsletter: it gives Aria the pelts and the issue its loot.
            build_demo.seed(club)
            spells_demo.seed(club)
            spells_demo.seed_swap_offer(club)
            ac_demo.seed(club)
            sessions_demo.seed_rsvp_points(club)
            sessions_demo.seed_wrapup(club)
            sessions_demo.seed_guest_table(club)
            sessions_demo.seed_session_guest(club)
            sessions_demo.seed_rumours(club)
            ledger_demo.seed_parcels(club)
            wishlist_demo.seed(club)
            goals_demo.seed(club)
            newsletter_demo.seed(club)
            accounts_demo.seed_invites(club)
            accounts_demo.seed_join_sheet(club)
            downtime_demo.seed_cleared_points(club)
            characters_demo.seed_describe_bonus(club)
            accounts_demo.seed_deactivated_member(club, password)
            rewards_demo.seed(club)
            # Last, so the play copy snapshots the final sheet.
            play_tracker_demo.seed(club)

        out = self.stdout.write
        out(f"Demo club ready at /c/{club.slug}/")
        out("Demo logins:")
        for email, role in accounts_demo.DEMO_LOGINS:
            if no_admin and email == "admin@example.com":
                continue
            out(f"  {email}  ({role})")
        if unusable:
            out("Passwords: unusable")
        else:
            out(f"Password for all: {password}")
