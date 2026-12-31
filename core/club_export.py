"""Full club export: one ZIP of a club's rows, built by a background job.

The file is stored in ``ClubExport.content`` because a deploy switches the
release folder. ``POLICY`` decides what each club model contributes; a test
fails when a new club model has no entry.
"""

import io
import json
import logging
import zipfile
from dataclasses import dataclass, field
from datetime import timedelta

from django.apps import apps
from django.conf import settings
from django.core import serializers
from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.utils import timezone

from core.models import ClubExport

logger = logging.getLogger(__name__)

FORMAT = 1
MAX_BYTES = 50 * 1024 * 1024
KEEP_FOR = timedelta(days=7)
STALE_AFTER = timedelta(hours=1)


class ExportBusy(Exception):
    """The club already has a pending or running export."""


class ExportTooLarge(Exception):
    """The ZIP is over the size limit."""


@dataclass(frozen=True)
class Export:
    """Export the model, without the fields in ``drop``."""

    drop: frozenset = field(default_factory=frozenset)


@dataclass(frozen=True)
class LeaveOut:
    """Leave the whole model out of the export."""

    reason: str


def _drop(*names):
    return Export(drop=frozenset(names))


# Every club model is listed. Add a new one here (a test fails if you forget).
POLICY = {
    "core.ClubExport": LeaveOut("The export itself."),
    "accounts.WhitelistEntry": LeaveOut("Holds email addresses."),
    "accounts.ClubInviteLink": _drop("token"),
    "agent_access.AgentConnection": _drop("token_hash", "token_prefix", "oauth_application"),
    "play_sessions.SessionSettings": _drop("feed_token"),
    "agent_access.ProposedBatch": Export(),
    "agent_access.ProposedChange": Export(),
    "agent_access.ProposedItem": Export(),
    "agent_access.ProposedLine": Export(),
    "character_build.AbilityRoll": Export(),
    "character_build.NewCharacterRoll": Export(),
    "character_build.AbilityScoreChange": Export(),
    "spells.CharacterSpell": Export(),
    "spells.CharacterSpellChange": Export(),
    "spells.SpellSwapOffer": Export(),
    "play_tracker.PlayCopy": Export(),
    "play_tracker.PlayCopyChange": Export(),
    "play_tracker.RosterRow": Export(),
    "spells.Spell": Export(),
    "spells.FeatureSpell": Export(),
    "character_ac.AcChange": Export(),
    "character_ac.CharacterAc": Export(),
    "character_ac.UnwornGearDismissal": Export(),
    "character_ac.WornItem": Export(),
    "character_build.CharacterChoice": Export(),
    "character_build.ClubAbilityRules": Export(),
    "character_build.CharacterChoiceChange": Export(),
    "character_build.DeferredChoice": Export(),
    "character_build.HitPointChange": Export(),
    "character_build.HitPointLevel": Export(),
    "character_build.HitPointRule": Export(),
    "character_build.NumberAdjustment": Export(),
    "character_build.NumberAdjustmentChange": Export(),
    "character_build.ProficiencyMark": Export(),
    "character_options.Background": Export(),
    "character_options.CharacterClass": Export(),
    "character_options.CustomValueReview": Export(),
    "character_options.Feat": Export(),
    "character_options.FeatureOption": Export(),
    "character_options.OptionFeature": Export(),
    "character_options.Species": Export(),
    "character_options.Subclass": Export(),
    "play_sessions.AttendanceChange": Export(),
    "play_sessions.AttendanceHint": Export(),
    "play_sessions.PlaySession": Export(),
    "play_sessions.PlayerRSVP": Export(),
    "play_sessions.Rumour": Export(),
    "play_sessions.RumourInterest": Export(),
    "play_sessions.SessionAttendance": Export(),
    "play_sessions.SessionAward": Export(),
    "play_sessions.SessionRsvpAward": Export(),
    "play_sessions.SessionTable": Export(),
    "play_sessions.SessionGuestGM": Export(),
    "play_sessions.SessionWrapup": Export(),
    "play_sessions.TableUpdate": Export(),
    "play_sessions.WrapupXP": Export(),
    "player_characters.Character": Export(),
    "player_characters.CharacterAddedClass": Export(),
    "player_characters.CharacterLevelChange": Export(),
    "player_characters.CharacterStatusChange": Export(),
    "player_characters.FavoriteItem": Export(),
    "player_characters.ItemNote": Export(),
    "player_characters.JunkMark": Export(),
    "player_characters.SelectedCharacter": Export(),
    "player_items.PlayerItem": Export(),
    "player_items.PlayerItemChange": Export(),
    "player_items.PlayerNotice": Export(),
    "starting_equipment.MagicEntitlement": Export(),
    "starting_equipment.MagicItemRequest": Export(),
    "starting_equipment.MagicItemStartingOption": Export(),
    "starting_equipment.MagicStartingSlot": Export(),
    "starting_equipment.StartingEquipmentBackgroundEntry": Export(),
    "starting_equipment.StartingEquipmentBackgroundLine": Export(),
    "starting_equipment.StartingEquipmentClassEntry": Export(),
    "starting_equipment.StartingEquipmentClassLine": Export(),
    "starting_equipment.StartingEquipmentLevelCoins": Export(),
    "starting_equipment.StartingEquipmentRequest": Export(),
    "starting_equipment.StartingEquipmentTemplate": Export(),
    "accounts.ClubPosterSettings": Export(),
    "accounts.ClubTransfer": Export(),
    "accounts.JoinRequest": Export(),
    "accounts.Membership": Export(),
    "accounts.Message": Export(),
    "accounts.HintDismissal": Export(),
    "accounts.NavPin": Export(),
    "achievements.AchievementState": Export(),
    "achievements.CharacterAchievement": Export(),
    "core.ClubCatchUp": Export(),
    "rewards.OutsideRewardsDismissal": Export(),
    "rewards.RewardGrant": Export(),
    "rewards.RewardMark": Export(),
    "rewards.RewardRequest": Export(),
    "rewards.RewardRequestLine": Export(),
    "rewards.SelfXP": Export(),
    "downtime.AdventureChoice": Export(),
    "downtime.AdventureOutcome": Export(),
    "downtime.AdventurePrompt": Export(),
    "downtime.AdventureRun": Export(),
    "downtime.AdventureRunStep": Export(),
    "downtime.ClearedHeldPoints": Export(),
    "downtime.DowntimeAction": Export(),
    "downtime.DowntimeEntry": Export(),
    "downtime.DowntimeEntryItem": Export(),
    "downtime.DowntimePointEntry": Export(),
    "downtime.DowntimePointRequest": Export(),
    "downtime.DowntimeResult": Export(),
    "downtime.SavingGoal": Export(),
    "goals.ClubGoal": Export(),
    "goals.GoalGift": Export(),
    "goals.GoalGiftItem": Export(),
    "goals.GoalItemNeed": Export(),
    "goals.GoalReward": Export(),
    "items.ClubWeightSettings": Export(),
    "items.ContainerOpening": Export(),
    "items.ContainerSlot": Export(),
    "items.ContainerSlotOption": Export(),
    "items.Enchantment": Export(),
    "items.Item": Export(),
    "items.ItemTag": Export(),
    "items.RecentItemPick": Export(),
    "ledger.LedgerEntry": Export(),
    "ledger.LedgerLine": Export(),
    "ledger.LootParcel": Export(),
    "ledger.LootParcelLine": Export(),
    "map.CreditGrant": Export(),
    "map.Encounter": Export(),
    "map.FoundMark": Export(),
    "map.HexMap": Export(),
    "map.Location": Export(),
    "map.LocationCredit": Export(),
    "map.MapRequest": Export(),
    "map.Tile": Export(),
    "map.TileVisit": Export(),
    "map.XPLevel": Export(),
    "newsletter.NewsletterIssue": Export(),
    "pets.Pet": Export(),
    "pets.PetHistory": Export(),
    "quests.Quest": Export(),
    "quests.QuestCompletion": Export(),
    "quests.QuestRequirement": Export(),
    "quests.QuestReward": Export(),
    "shops.FavoriteShop": Export(),
    "shops.Rotation": Export(),
    "shops.Shop": Export(),
    "shops.ShopBuyEntry": Export(),
    "shops.ShopBuyTagEntry": Export(),
    "shops.ShopDepartment": Export(),
    "shops.ShopEnchantment": Export(),
    "shops.ShopStock": Export(),
    "shops.ShopVisit": Export(),
    "shops.TownFixture": Export(),
    "wishlist.WishlistEntry": Export(),
}


def _is_test_only(model):
    module = model.__module__
    return ".tests." in module or module.split(".")[-1].startswith("test_")


def club_models():
    """Every real model that declares ``club_path``."""
    return sorted(
        (
            m
            for m in apps.get_models()
            if hasattr(m, "club_path")
            and not m._meta.proxy
            and m._meta.managed
            and not _is_test_only(m)
        ),
        key=lambda m: m._meta.label,
    )


def _kept_fields(model, drop):
    names = [f.name for f in model._meta.concrete_fields if not f.primary_key]
    names += [f.name for f in model._meta.many_to_many]
    return [n for n in names if n not in drop]


def _check_size(buffer):
    if buffer.tell() > MAX_BYTES:
        raise ExportTooLarge("The export is larger than 50 MB.")


def build_export(club) -> bytes:
    """Return a ZIP of the club's rows, with secrets and other clubs removed."""
    from accounts.models import Membership

    buffer = io.BytesIO()
    counts = {}
    left_out = {}
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for model in club_models():
            label = model._meta.label
            rule = POLICY.get(label, Export())
            if isinstance(rule, LeaveOut):
                left_out[label] = rule.reason
                continue
            rows = QuerySet(model=model).filter(**{model.club_path: club}).order_by("pk")
            name = f"data/{model._meta.app_label}.{model._meta.model_name}.json"
            count = 0

            def counted(rows=rows):
                nonlocal count
                for row in rows.iterator(chunk_size=2000):
                    count += 1
                    yield row

            with zf.open(name, "w", force_zip64=True) as handle:
                wrapper = io.TextIOWrapper(handle, encoding="utf-8", write_through=True)
                serializers.serialize(
                    "json",
                    counted(),
                    fields=_kept_fields(model, rule.drop),
                    stream=wrapper,
                )
                wrapper.flush()
                wrapper.detach()
            counts[label] = count
            _check_size(buffer)

        people = {}
        for membership in Membership.objects.filter(club=club).select_related("user"):
            user = membership.user
            people[str(user.pk)] = user.display_name or f"Member {user.pk}"
        zf.writestr("people.json", json.dumps(people, indent=2, sort_keys=True))
        manifest = {
            "format": FORMAT,
            "club": {"name": club.name, "slug": getattr(club, "slug", "")},
            "exported_at": timezone.now().astimezone(timezone.UTC).isoformat(),
            "app_version": getattr(settings, "APP_VERSION", ""),
            "counts": counts,
            "left_out": left_out,
        }
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))
    _check_size(buffer)
    return buffer.getvalue()


def request_export(club, user):
    """Queue an export. Raise ExportBusy when one is already waiting or running."""
    busy = ExportBusy("An export is already waiting or running for this club.")
    if ClubExport.objects.filter(club=club, status__in=["pending", "running"]).exists():
        raise busy
    try:
        with transaction.atomic():
            return ClubExport.objects.create(club=club, requested_by=user)
    except IntegrityError:
        raise busy from None


def run_pending(now=None):
    """Build at most one pending export, then expire old ones."""
    now = now or timezone.now()
    Status = ClubExport.Status

    ClubExport.objects.filter(status=Status.RUNNING, started_at__lt=now - STALE_AFTER).update(
        status=Status.FAILED,
        finished_at=now,
        error="The export stopped before it finished. Ask for a new one.",
    )

    export = ClubExport.objects.filter(status=Status.PENDING).order_by("created", "pk").first()
    if export is not None:
        claimed = ClubExport.objects.filter(pk=export.pk, status=Status.PENDING).update(
            status=Status.RUNNING, started_at=now
        )
        if claimed:
            _build_one(export)

    ClubExport.objects.filter(status=Status.READY, expires_at__lte=now).update(
        status=Status.EXPIRED, content=None
    )


def _build_one(export):
    Status = ClubExport.Status
    try:
        data = build_export(export.club)
    except ExportTooLarge as exc:
        export.status, export.error = Status.FAILED, str(exc)
        export.finished_at = timezone.now()
        export.save(update_fields=["status", "error", "finished_at"])
        return
    except Exception:
        logger.exception("Club export %s failed", export.pk)
        export.status = Status.FAILED
        export.error = "The export could not be built. Ask for a new one."
        export.finished_at = timezone.now()
        export.save(update_fields=["status", "error", "finished_at"])
        return
    finished = timezone.now()
    export.status = Status.READY
    export.content = data
    export.size_bytes = len(data)
    export.finished_at = finished
    export.expires_at = finished + KEEP_FOR
    export.save(update_fields=["status", "content", "size_bytes", "finished_at", "expires_at"])
