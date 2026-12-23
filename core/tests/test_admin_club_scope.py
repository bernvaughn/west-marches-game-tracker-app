"""Guard: every club-owned admin list shows and filters by club.

A model is club scoped when its admin list has a club column and a club
filter, and its change form shows the club. Site-wide models are listed in
NOT_CLUB_SCOPED with a reason. Models that a slice still has to fix are in
PENDING; a slice deletes its own lines when it scopes them.
"""

from types import SimpleNamespace

import pytest
from django.contrib import admin
from django.test import RequestFactory

from core.admin_club import club_column
from core.tests.admin_club_scope import assert_club_scoped
from core.tests.test_admin_coverage import first_party_app_configs, is_test_only_model

# Site-wide models: they belong to no single club.
NOT_CLUB_SCOPED = {
    # a club is the scope itself
    "accounts.Club",
    # a person can belong to many clubs
    "accounts.User",
    # tied to a person, not a club
    "accounts.PasswordHistory",
    # one row for the whole site
    "accounts.SiteSettings",
    # site feedback tokens are issued for the whole site
    "agent_access.SiteFeedbackToken",
    "agent_access.SiteFeedbackTokenAudit",
    # single-use form tokens carry no club
    "core.UsedFormToken",
    # a site-wide send block by address
    "mail.DoNotEmail",
    # background job runs are site-wide
    "mail.JobRun",
    # notice log keyed by address
    "mail.NoticeSent",
    # demo IP claims are site-wide
    "sandbox.DemoIpClaim",
}

# Models a slice still has to scope. Slices keep the comment line and delete
# only their own entries.
PENDING = {
    # slice A: accounts, core, mail, sandbox, agent_access, ledger, items
    "accounts.ClubInviteLink",
    "accounts.ClubPosterSettings",
    "accounts.ClubTransfer",
    "accounts.JoinRequest",
    "accounts.NavPin",
    "accounts.SiteFeedbackStatusChange",
    "agent_access.ProposedLine",
    "core.ClubCatchUp",
    "core.ClubExport",
    "items.ClubWeightSettings",
    "items.ContainerOpening",
    "items.ContainerSlot",
    "items.ContainerSlotOption",
    "items.RecentItemPick",
    "ledger.LedgerLine",
    "mail.ClubMailSettings",
    "mail.EmailMessage",
    "mail.EmailPreference",
    "mail.OneTimeToken",
    "sandbox.DemoSandbox",
    # slice B: character_ac, character_build, achievements, spells, player_characters, character_options  # noqa: E501
    "achievements.AchievementState",
    "character_ac.AcChange",
    "character_ac.CharacterAc",
    "character_ac.WornItem",
    "character_build.AbilityRoll",
    "character_build.AbilityScoreChange",
    "character_build.CharacterChoice",
    "character_build.CharacterChoiceChange",
    "character_build.ClubAbilityRules",
    "character_build.DeferredChoice",
    "character_build.HitPointChange",
    "character_build.HitPointLevel",
    "character_build.HitPointRule",
    "character_build.NewCharacterRoll",
    "character_build.NumberAdjustment",
    "character_build.NumberAdjustmentChange",
    "character_build.ProficiencyMark",
    "character_options.FeatureOption",
    "character_options.OptionFeature",
    "player_characters.CharacterStatusChange",
    "player_characters.FavoriteItem",
    "player_characters.ItemNote",
    "player_characters.JunkMark",
    "player_characters.SelectedCharacter",
    "spells.CharacterSpell",
    "spells.CharacterSpellChange",
    "spells.FeatureSpell",
    "spells.Spell",
    "spells.SpellSwapOffer",
    # slice C: play_sessions, rewards, play_tracker, pets, goals, player_items
    "goals.GoalGift",
    "goals.GoalGiftItem",
    "goals.GoalItemNeed",
    "goals.GoalReward",
    "pets.Pet",
    "pets.PetHistory",
    "play_sessions.AttendanceChange",
    "play_sessions.AttendanceHint",
    "play_sessions.PlayerRSVP",
    "play_sessions.RumourInterest",
    "play_sessions.SessionAttendance",
    "play_sessions.SessionAward",
    "play_sessions.SessionRsvpAward",
    "play_sessions.SessionSettings",
    "play_sessions.SessionTable",
    "play_sessions.SessionWrapup",
    "play_sessions.TableUpdate",
    "play_sessions.WrapupXP",
    "play_tracker.PlayCopy",
    "play_tracker.PlayCopyChange",
    "play_tracker.RosterRow",
    "player_items.PlayerItem",
    "player_items.PlayerItemChange",
    "player_items.PlayerNotice",
    "rewards.OutsideRewardsDismissal",
    "rewards.RewardGrant",
    "rewards.RewardMark",
    "rewards.RewardRequestLine",
    "rewards.SelfXP",
    # slice D: map, shops, quests, downtime, wishlist, starting_equipment
    "downtime.AdventureChoice",
    "downtime.AdventureOutcome",
    "downtime.AdventurePrompt",
    "downtime.AdventureRun",
    "downtime.AdventureRunStep",
    "downtime.DowntimeEntry",
    "downtime.DowntimeEntryItem",
    "downtime.DowntimePointEntry",
    "downtime.DowntimeResult",
    "map.CreditGrant",
    "map.Encounter",
    "map.FoundMark",
    "map.Location",
    "map.LocationCredit",
    "map.Tile",
    "map.TileVisit",
    "quests.QuestCompletion",
    "quests.QuestRequirement",
    "quests.QuestReward",
    "shops.FavoriteShop",
    "shops.ShopBuyEntry",
    "shops.ShopBuyTagEntry",
    "shops.ShopDepartment",
    "shops.ShopStock",
    "shops.ShopVisit",
    "starting_equipment.MagicEntitlement",
    "starting_equipment.MagicItemStartingOption",
    "starting_equipment.MagicStartingSlot",
    "starting_equipment.StartingEquipmentBackgroundEntry",
    "starting_equipment.StartingEquipmentBackgroundLine",
    "starting_equipment.StartingEquipmentClassEntry",
    "starting_equipment.StartingEquipmentClassLine",
    "starting_equipment.StartingEquipmentLevelCoins",
    "starting_equipment.StartingEquipmentRequest",
    "wishlist.WishlistEntry",
}

STORY = "U1052"


def club_path_for(model, model_admin):
    """The club path of a model: direct club, then model.club_path, then the admin."""
    try:
        field = model._meta.get_field("club")
    except Exception:
        field = None
    if field is not None and field.concrete and field.is_relation:
        return "club"
    path = getattr(model, "club_path", None)
    if path:
        return path
    row_club = getattr(model_admin, "row_club", None)
    return getattr(row_club, "club_path", None)


def club_scope_problems(model, model_admin, request):
    path = club_path_for(model, model_admin)
    if path is None:
        return ["no club path"]
    problems = []
    filters = [e if isinstance(e, str) else e[0] for e in model_admin.get_list_filter(request)]
    if path not in filters:
        problems.append(f"{path} is not in list_filter")
    direct = path == "club" and model._meta.get_field("club").concrete
    display = list(model_admin.get_list_display(request))
    row_club = getattr(model_admin, "row_club", None)
    if direct:
        if "club" not in display and "row_club" not in display:
            problems.append("no club column")
    else:
        if "row_club" not in display or getattr(row_club, "club_path", None) != path:
            problems.append("no row_club column for the path")
        if "row_club" not in model_admin.get_fields(request):
            problems.append("row_club is not on the change form")
    return problems


def _key(model):
    return f"{model._meta.app_label}.{model.__name__}"


def _request():
    from accounts.models import User

    request = RequestFactory().get("/")
    request.user = User(is_superuser=True, is_staff=True, is_active=True)
    return request


def _registered_first_party():
    for config in first_party_app_configs():
        for model in config.get_models():
            if not is_test_only_model(model) and model in admin.site._registry:
                yield model, admin.site._registry[model]


def _problems_by_key():
    request = _request()
    result = {}
    for model, model_admin in _registered_first_party():
        key = _key(model)
        if key in NOT_CLUB_SCOPED:
            continue
        result[key] = club_scope_problems(model, model_admin, request)
    return result


@pytest.mark.story(STORY)
def test_every_admin_is_club_scoped_or_listed():
    failing = {
        key: problems
        for key, problems in _problems_by_key().items()
        if problems and key not in PENDING
    }
    assert not failing, f"Scope these admins by club, or list them: {failing}"


@pytest.mark.story(STORY)
def test_pending_has_no_stale_entry():
    stale = sorted(
        key for key, problems in _problems_by_key().items() if key in PENDING and not problems
    )
    assert not stale, f"Already scoped, delete from PENDING: {stale}"


@pytest.mark.story(STORY)
def test_listed_keys_are_registered_models():
    registered = {_key(model) for model, _ in _registered_first_party()}
    unknown = sorted((NOT_CLUB_SCOPED | PENDING) - registered)
    assert not unknown, f"Not registered first-party models: {unknown}"


@pytest.mark.story(STORY)
def test_club_column_direct_path():
    club = object()
    obj = SimpleNamespace(club=club)
    column = club_column("club")
    assert column(None, obj) is club
    assert column.short_description == "Club"
    assert column.admin_order_field == "club__name"
    assert column.club_path == "club"


@pytest.mark.story(STORY)
def test_club_column_nested_path():
    club = object()
    obj = SimpleNamespace(character=SimpleNamespace(club=club))
    column = club_column("character__club")
    assert column(None, obj) is club
    assert column.admin_order_field == "character__club__name"
    assert column.club_path == "character__club"


@pytest.mark.story(STORY)
def test_club_column_null_link_gives_none():
    column = club_column("character__club")
    assert column(None, SimpleNamespace(character=None)) is None
    assert column(None, SimpleNamespace(character=SimpleNamespace(club=None))) is None


@pytest.mark.story(STORY)
@pytest.mark.django_db
def test_assert_club_scoped_on_quest(login, site_admin, club, other_club):
    from quests.models import Quest

    quest = Quest.objects.create(club=club, name="Slay the Wyrm")
    other = Quest.objects.create(club=other_club, name="Find the Lamp")
    assert_club_scoped(login(site_admin), quest, club, other)
