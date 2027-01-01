"""One form for the whole wrap-up: attendance, loot, XP, points, recap and map credit."""

from collections import Counter
from statistics import median

from django import forms
from django.db.models import Q
from django.forms import formset_factory

from accounts.features import feature_enabled
from items.models import Item
from ledger.coins import UNITS, CoinsField, display_parts, format_coins
from ledger.parcels import parcel_prefill, parcels_for, shared_parcels_for
from ledger.services import Line
from map.models import HexMap, Location, LocationCredit, Tile
from play_sessions.models import SessionAttendance
from play_sessions.services_attendance import active_characters, attendance_rows
from play_sessions.table_updates import MAX_VISITED_TILES
from play_sessions.tables import default_table
from play_sessions.wrapup import WrapupData
from play_sessions.wrapup_split import (
    COINS,
    even_split,
    left_over,
    left_text,
    merge_lines,
    not_assigned_sentence,
    parcel_pieces,
)
from player_characters.forms import BaseItemLineFormSet, ItemLineForm
from player_characters.xp_levels import MAX_LEVEL, XP_THRESHOLDS, level_for_xp

BLANK_ROWS = 2
MAX_ITEM_ROWS = 20
NO_ONE_PLAYED = "Tick at least one character who played."
NO_PARCEL = "A parcel you chose is no longer available."
NOT_MARKED = "No one is marked as played yet. Take attendance first."
FIX_ROWS = "Fix the marked rows."
ODD_RATIO = 5
_COIN_FACTORS = (1000, 100, 10, 1)


class RowCoinsField(CoinsField):
    """Coins for one row. A blank row gives None, so the for-everyone value can apply."""

    def compress(self, data_list):
        if not data_list or not any(n is not None for n in data_list):
            return None
        return super().compress(data_list)


class WrapupItemFormSet(BaseItemLineFormSet):
    """New item rows start at quantity 1. Filled rows keep their own initial."""

    def get_form_kwargs(self, index):
        kwargs = super().get_form_kwargs(index)
        if index is None or index >= self.initial_form_count():
            kwargs["initial"] = {"quantity": 1}
        return kwargs


def _coins_cp(value):
    """Copper for a raw coins value: None when blank, an int, or four parts."""
    if value is None or value == "":
        return None
    if isinstance(value, (list, tuple)):
        parts = [_positive_int(part) for part in value]
        if all(part is None for part in parts):
            return None
        return sum((part or 0) * f for part, f in zip(parts, _COIN_FACTORS, strict=False))
    return _positive_int(value)


def _odd_in_column(amounts):
    """Indexes of amounts that are at least ODD_RATIO times the median of the others."""
    odd = []
    for i, amount in enumerate(amounts):
        if amount is None or amount <= 0:
            continue
        others = [a for j, a in enumerate(amounts) if j != i and a and a > 0]
        if len(others) >= 2 and amount >= ODD_RATIO * median(others):
            odd.append(i)
    return odd


def _plural(n, word):
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _amount_part(amounts, unit):
    """'300 XP each to 2 characters' or '700 XP in total to 2 characters'."""
    n = len(amounts)
    if len(set(amounts)) == 1:
        return f"{amounts[0]} {unit} each to {_plural(n, 'character')}"
    return f"{sum(amounts)} {unit} in total to {_plural(n, 'character')}"


def _named_tiles(club):
    """Place names per tile on the club's active maps, keyed "map_id:q:r"."""
    tiles = (
        Tile.objects.for_club(club)
        .filter(Q(is_safe_town=True) | Q(locations__isnull=False), map__archived=False)
        .distinct()
        .order_by("map__name", "q", "r")
        .prefetch_related("locations")
    )
    names = {}
    for tile in tiles:
        places = [loc.name for loc in tile.locations.all()]
        if tile.is_safe_town:
            places.insert(0, "Town")
        names[f"{tile.map_id}:{tile.q}:{tile.r}"] = ", ".join(places)
    return names


def tile_labels(club, keys):
    """Plain labels for "map_id:q:r" keys. A key with an unknown map or bad numbers is left out.

    A named tile shows its name, with its grid numbers added when two tiles share the name.
    A tile with no name reads "<map>, tile (q, r)", as on the tile page.
    """
    maps = {str(m.pk): m for m in HexMap.objects.for_club(club)}
    several = sum(1 for m in maps.values() if not m.archived) > 1
    names = _named_tiles(club)
    shared = {name for name, n in Counter(names.values()).items() if n > 1}
    labels = {}
    for value in keys:
        try:
            key, q, r = value.split(":")
            hex_map = maps[key]
            q, r = _coordinates(q, r)
        except (KeyError, ValueError):
            continue
        name = names.get(value, "")
        if not name:
            labels[value] = f"{hex_map.name}, tile ({q}, {r})"
            continue
        if name in shared:
            name = f"{name}, tile ({q}, {r})"
        labels[value] = f"{hex_map.name}, {name}" if several else name
    return labels


def give_sentence(xp, points, loot_count, location_count, tile_count=0):
    """Say what Save will give. xp and points are lists of positive per-character amounts."""
    parts = []
    if xp:
        parts.append(_amount_part(xp, "XP"))
    if points:
        unit = "downtime point" if len(set(points)) == 1 and points[0] == 1 else "downtime points"
        if xp and len(points) == len(xp):
            part = _amount_part(points, unit)
            parts.append(part.rsplit(" to ", 1)[0])
        else:
            parts.append(_amount_part(points, unit))
    if loot_count:
        parts.append(f"coins or items to {_plural(loot_count, 'character')}")
    if location_count:
        parts.append(f"map credit for {_plural(location_count, 'location')}")
    if tile_count:
        parts.append(f"visits on {_plural(tile_count, 'tile')}")
    if not parts:
        return "This will give no XP, points, loot or map credit."
    if len(parts) == 1:
        joined = parts[0]
    elif len(parts) == 2:
        joined = " and ".join(parts)
    else:
        joined = ", ".join(parts[:-1]) + ", and " + parts[-1]
    return f"This will give {joined}."


def _positive_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _amount(bound):
    """A typed whole number above zero, else 0."""
    n = _positive_int(bound.value())
    return n if n and n > 0 else 0


class SplitBlock:
    """One shared parcel being split: its pieces and who holds what."""

    def __init__(self, parcel, form):
        self.parcel = parcel
        self.form = form
        self.pieces = parcel_pieces(parcel)

    def targets(self):
        return [row for row in self.form.rows if row.split_target]

    def share(self, row, piece):
        bound = self.form[split_name(self.parcel, row.character, piece)]
        return (_coins_cp(bound.value()) or 0) if piece.is_coins else _amount(bound)

    def assigned(self):
        totals = {}
        for row in self.targets():
            for piece in self.pieces:
                totals[piece.key] = totals.get(piece.key, 0) + self.share(row, piece)
        return totals

    def left(self):
        return left_over(self.pieces, self.assigned())

    @property
    def unassigned_text(self):
        return left_text(self.pieces, self.left()) or "nothing"

    @property
    def piece_rows(self):
        left = self.left()
        rows = []
        for piece in self.pieces:
            amount = left.get(piece.key, 0)
            label = "nothing left"
            if amount:
                value = format_coins(amount) if piece.is_coins else amount
                label = f"{value} not assigned"
            rows.append({"piece": piece, "text": piece.text(piece.total), "left": label})
        return rows


def split_name(parcel, character, piece):
    # Keep split widgets out of the regular row's "-coins_" selectors.
    key = "cp" if piece.is_coins else piece.key
    return f"split-{parcel.pk}-c{character.pk}-{key}"


def split_ids_from_payload(payload):
    """Parcel ids of the splits in a table update payload, in order."""
    return [
        entry["parcel_id"]
        for entry in payload.get("splits", [])
        if isinstance(entry, dict) and isinstance(entry.get("parcel_id"), int)
    ]


class WrapupRow:
    """What the template needs for one character."""

    def __init__(self, character, player_name, form):
        self.character = character
        self.player_name = player_name
        self.played = form[f"c{character.pk}-played"]
        self.coins = form[f"c{character.pk}-coins"]
        self.xp = form[f"c{character.pk}-xp"]
        self.points = form.fields.get(f"c{character.pk}-points") and form[f"c{character.pk}-points"]
        self.formset = form.formsets[character.pk]
        self.split_target = False
        self.split_groups = []
        self.is_played = bool(self.played.value())
        self.not_yes = False
        self.has_request = False
        level = character.level or level_for_xp(character.xp or 0)
        self.two_level_xp = (
            XP_THRESHOLDS[level + 2] - (character.xp or 0) if level + 2 <= MAX_LEVEL else None
        )

    def _item_count(self):
        return sum(1 for sub in self.formset.forms if sub["item"].value())

    @property
    def coins_text(self):
        """Typed coins as '2 gp 5 sp', or '' when blank."""
        raw = self.coins.value()
        if not isinstance(raw, (list, tuple)):
            cp = _coins_cp(raw)
            if not cp:
                return ""
            raw = [cp // 1000, cp % 1000 // 100, cp % 100 // 10, cp % 10]
        parts = []
        for part, unit in zip(raw, ("pp", "gp", "sp", "cp"), strict=False):
            n = _positive_int(part)
            if n:
                parts.append(f"{n} {unit}")
        return " ".join(parts)

    @property
    def split_cp(self):
        return sum(
            _coins_cp(inp["bound"].value()) or 0
            for group in self.split_groups
            for inp in group["inputs"]
            if inp["piece"].is_coins
        )

    @property
    def split_item_count(self):
        return sum(
            1
            for group in self.split_groups
            for inp in group["inputs"]
            if not inp["piece"].is_coins and _amount(inp["bound"])
        )

    @property
    def has_typed_value(self):
        """Parcel shares already have controls in the split panel."""
        xp = _amount(self.xp)
        points = _amount(self.points) if self.points else 0
        return bool(self.coins_text or xp or points or self._item_count())

    @property
    def has_errors(self):
        if not self.formset.is_bound:
            return False
        fields = [self.coins, self.xp] + ([self.points] if self.points else [])
        fields.extend(inp["bound"] for group in self.split_groups for inp in group["inputs"])
        return (
            any(f.errors for f in fields)
            or bool(self.formset.non_form_errors())
            or any(sub.errors for sub in self.formset.forms)
        )

    @property
    def starts_open(self):
        return self.has_typed_value or self.has_errors or self.has_request

    @property
    def extras_text(self):
        parts = []
        if self.coins_text:
            parts.append(f"+{self.coins_text}")
        if self.split_cp:
            parts.append(f"+{format_coins(self.split_cp)}")
        xp = _amount(self.xp)
        if xp:
            parts.append(f"+{xp} XP")
        points = _amount(self.points) if self.points else 0
        if points:
            parts.append(f"+{_plural(points, 'point')}")
        count = self._item_count() + self.split_item_count
        if count:
            parts.append(_plural(count, "item"))
        return ", ".join(parts) or "no extras"


def _coordinates(q, r):
    pair = int(q), int(r)
    if any(n < -(2**31) or n >= 2**31 for n in pair):
        raise ValueError
    return pair


class WrapupForm(forms.Form):
    xp_all = forms.IntegerField(min_value=0, required=False, label="XP for everyone who played")
    coins_all = CoinsField(required=False, label="Coins for everyone who played")
    recap = forms.CharField(widget=forms.Textarea(attrs={"rows": 5}), required=False)

    def __init__(
        self,
        data=None,
        *,
        session,
        club,
        parcel=None,
        allow_one_time=False,
        table=None,
        include_ids=None,
        blank_rows=BLANK_ROWS,
        split_ids=(),
        location_ids=(),
    ):
        self.table = table or default_table(session)
        recap = self.table.recap or (session.recap if self.table.is_default else "")
        super().__init__(data, initial={"recap": recap})
        self.session = session
        self.club = club
        self.initial_parcel = parcel if parcel and parcel.one_time else None
        if allow_one_time:
            self.fields["parcel"] = forms.ModelChoiceField(
                queryset=parcels_for(club, one_time=True).filter(one_time=True),
                widget=forms.HiddenInput,
                required=False,
                initial=parcel.pk if parcel and parcel.one_time else None,
                error_messages={"invalid_choice": "This parcel is no longer available."},
            )
        self.formsets = {}
        self.rows = []
        self.split_blocks = []
        self.split_missing = False
        wanted_splits = [int(v) for v in dict.fromkeys(split_ids) if str(v).isdigit()]
        found = {p.pk: p for p in shared_parcels_for(club).filter(pk__in=wanted_splits)}
        self.split_parcels = [found[pk] for pk in wanted_splits if pk in found]
        self.split_missing = len(found) < len(wanted_splits)
        self.points_on = feature_enabled(club, "downtime")
        self.map_on = feature_enabled(club, "map")

        if self.points_on:
            self.fields["points_all"] = forms.IntegerField(
                min_value=0, required=False, label="Downtime points for everyone who played"
            )
        if self.map_on:
            self._tile_fields()
            self.fields["locations"] = forms.ModelMultipleChoiceField(
                queryset=Location.objects.for_club(club),
                widget=forms.CheckboxSelectMultiple(attrs={"class": "wm-check-list--chips"}),
                required=False,
                label="Locations to credit",
            )
            wanted_places = [int(v) for v in location_ids if str(v).isdigit()]
            if wanted_places and not self.is_bound:
                self.fields["locations"].initial = list(
                    Location.objects.for_club(club)
                    .filter(pk__in=wanted_places)
                    .values_list("pk", flat=True)
                )
            self.fields["credit_kind"] = forms.ChoiceField(
                choices=LocationCredit.Kind.choices,
                required=False,
                initial=LocationCredit.Kind.DISCOVERED,
                label="Credit as",
            )

        prefill = parcel_prefill(parcel) if parcel else None
        items = Item.objects.for_club(club).filter(retired=False)
        factory = formset_factory(
            ItemLineForm,
            formset=WrapupItemFormSet,
            extra=blank_rows,
            max_num=MAX_ITEM_ROWS,
            validate_max=True,
        )
        line_initial = (
            [{"item": item, "quantity": qty} for item, qty in prefill["lines"]] if prefill else []
        )

        self.characters = {}
        self.marked = False
        self.items = items
        self.factory = factory
        self.line_initial = line_initial
        self.prefill = prefill
        elsewhere = self._seated_elsewhere()
        for group in attendance_rows(session, club, also_member_ids=self._seated_owner_ids()):
            for entry in group["characters"]:
                if entry["character"].pk not in elsewhere:
                    self._add_row(entry["character"], group["player_name"], entry["checked"])
        wanted = [pk for pk in dict.fromkeys(include_ids or []) if pk not in self.characters]
        if wanted:
            for char in active_characters(club, session):
                if char.pk in wanted and char.pk not in elsewhere:
                    owner = char.owner
                    name = owner.user.display_name if owner is not None else ""
                    self._add_row(char, name, False, not_yes=True)
        if include_ids:
            first = set(include_ids)
            self.rows.sort(key=lambda row: row.character.pk not in first)
        self._attach_splits()

    def _is_split_target(self, row):
        """A played character, but never the guest GM running this table."""
        if not row.is_played:
            return False
        owner = row.character.owner
        return not (
            self.table.gm_is_guest and owner is not None and owner.user_id == self.table.gm_id
        )

    def _attach_splits(self, preset=None):
        """Give each row its split targets and inputs, and set the first split.

        `preset` is {parcel pk: {char pk: {piece key: amount}}}. It replaces the even split.
        """
        preset = preset or {}
        self.split_blocks = [SplitBlock(parcel, self) for parcel in self.split_parcels]
        for row in self.rows:
            row.split_target = self._is_split_target(row)
            row.split_groups = []
        targets = [row.character.pk for row in self.rows if row.split_target]
        for block in self.split_blocks:
            first = preset.get(block.parcel.pk)
            if first is None:
                first = even_split(block.pieces, targets)
            for row in self.rows:
                inputs = []
                for piece in block.pieces:
                    name = split_name(block.parcel, row.character, piece)
                    field = self.fields.get(name)
                    if field is None:
                        field = (
                            CoinsField(required=False)
                            if piece.is_coins
                            else forms.IntegerField(min_value=0, required=False)
                        )
                        field.widget.attrs.update(
                            {
                                "data-split-input": "",
                                "data-parcel": block.parcel.pk,
                                "data-key": piece.key,
                                "data-char": row.character.pk,
                                "inputmode": "numeric",
                            }
                        )
                        self.fields[name] = field
                    field.initial = first.get(row.character.pk, {}).get(piece.key, 0)
                    label = "Coins" if piece.is_coins else piece.name
                    inputs.append({"piece": piece, "label": label, "bound": self[name]})
                if row.split_target:
                    row.split_groups.append({"block": block, "inputs": inputs})

    def even_split_data(self, parcel_ids):
        """Field values for a fresh even split of the chosen parcels."""
        values = {}
        targets = [row.character.pk for row in self.rows if row.split_target]
        for block in self.split_blocks:
            if str(block.parcel.pk) not in {str(i) for i in parcel_ids}:
                continue
            first = even_split(block.pieces, targets)
            for row in self.rows:
                for piece in block.pieces:
                    amount = first.get(row.character.pk, {}).get(piece.key, 0)
                    name = split_name(block.parcel, row.character, piece)
                    if piece.is_coins:
                        for unit, part in zip(UNITS, display_parts(amount), strict=True):
                            values[f"{name}_{unit}"] = str(part)
                    else:
                        values[name] = str(amount)
        return values

    def leftovers_sentence(self):
        """'2 Torch and 3 cp are not assigned. Save without them?' or ''."""
        parts = []
        for block in self.split_blocks:
            left = block.left()
            parts += [piece.text(left[piece.key]) for piece in block.pieces if piece.key in left]
        return not_assigned_sentence(parts) if parts else ""

    def _add_row(self, char, player_name, checked, not_yes=False):
        pk = char.pk
        self.marked = self.marked or bool(checked)
        self.characters[pk] = char
        self.fields[f"c{pk}-played"] = forms.BooleanField(
            required=False, initial=checked, label="Played"
        )
        self.fields[f"c{pk}-coins"] = RowCoinsField(
            required=False, initial=self.prefill["coins"] if self.prefill else None, label="Coins"
        )
        self.fields[f"c{pk}-xp"] = forms.IntegerField(min_value=0, required=False, label="XP")
        if self.points_on:
            self.fields[f"c{pk}-points"] = forms.IntegerField(
                min_value=0, required=False, label="Points"
            )
        self.formsets[pk] = self.factory(
            self.data if self.is_bound else None,
            prefix=f"items_{pk}",
            initial=self.line_initial,
            form_kwargs={"items": self.items, "club": self.club, "allow_enchanted": True},
        )
        row = WrapupRow(char, player_name, self)
        row.not_yes = not_yes
        self.rows.append(row)

    def _seated_here(self):
        """Played rows seated at this table. The club table also holds rows with no table."""
        rows = SessionAttendance.objects.filter(session=self.session, played=True)
        if self.table.is_default:
            return rows.filter(Q(table__isnull=True) | Q(table=self.table))
        return rows.filter(table=self.table)

    def _seated_owner_ids(self):
        """Members who own a character seated here, whatever they answered."""
        return set(
            self._seated_here()
            .exclude(character__owner__isnull=True)
            .values_list("character__owner_id", flat=True)
        )

    def _seated_elsewhere(self):
        """Pks of characters who played at another table of this session."""
        rows = SessionAttendance.objects.filter(session=self.session, played=True)
        if self.table.is_default:
            rows = rows.exclude(table__isnull=True).exclude(table=self.table)
        else:
            rows = rows.exclude(table=self.table)
        return set(rows.values_list("character_id", flat=True))

    def _tile_fields(self):
        self.visit_maps = {
            str(m.pk): m for m in HexMap.objects.for_club(self.club).filter(archived=False)
        }
        if not self.visit_maps:
            return
        self.tile_names = _named_tiles(self.club)
        self.fields["visited_tiles"] = forms.MultipleChoiceField(
            required=False,
            label="Tiles visited",
            widget=forms.CheckboxSelectMultiple(attrs={"class": "wm-check-list--chips"}),
        )
        self.fields["other_tiles_map"] = forms.ChoiceField(
            required=False,
            label="Map for other tiles",
            choices=self.visit_maps.items(),
            initial=next(iter(self.visit_maps)),
            widget=forms.HiddenInput
            if len(self.visit_maps) == 1
            else forms.Select(attrs={"class": "form-select"}),
        )
        self.fields["other_tiles"] = forms.CharField(
            required=False,
            label="Other tiles",
            max_length=1500,
            help_text=(
                "For a tile with no place on it, type its two grid numbers as shown on the "
                "tile page, like 2,-1. Separate tiles with a semicolon."
            ),
            widget=forms.TextInput(attrs={"class": "form-control"}),
        )
        self.select_tiles(self["visited_tiles"].value() or [])

    def select_tiles(self, values):
        """Include unnamed tiles from an update, a parcel link or a resubmitted form."""
        if "visited_tiles" not in self.fields:
            return
        choices = {}
        self.tile_values = {}
        for value in dict.fromkeys([*self.tile_names, *values]):
            try:
                key, q, r = value.split(":")
                hex_map = self.visit_maps[key]
                q, r = _coordinates(q, r)
            except (KeyError, ValueError):
                continue
            self.tile_values[value] = (hex_map, q, r)
        labels = tile_labels(self.club, self.tile_values)
        choices = {value: labels[value] for value in self.tile_values if value in labels}
        self.fields["visited_tiles"].choices = choices.items()
        self.initial["visited_tiles"] = [v for v in values if v in choices]

    def preset_tiles(self, query):
        """Fill the tile fields from a reload link."""
        self.select_tiles(query.getlist("visited_tiles"))
        for name in ("other_tiles_map", "other_tiles"):
            if name in query:
                self.initial[name] = query[name]
        for name in ("visited_tiles", "other_tiles_map", "other_tiles"):
            self._bound_fields_cache.pop(name, None)

    def _clean_visits(self, cleaned):
        visits = dict.fromkeys(self.tile_values[v] for v in cleaned.get("visited_tiles", []))
        other = cleaned.get("other_tiles")
        if other:
            key = cleaned.get("other_tiles_map")
            if not key and len(self.visit_maps) == 1:
                key = next(iter(self.visit_maps))
            if not key:
                self.add_error("other_tiles_map", "Choose a map for the other tiles.")
                return
            try:
                for pair in other.split(";"):
                    q, r = pair.split(",")
                    visits[(self.visit_maps[key], *_coordinates(q, r))] = None
            except ValueError:
                self.add_error(
                    "other_tiles", "Enter two whole numbers for each tile, for example 2,-1."
                )
                return
        if len(visits) > MAX_VISITED_TILES:
            self.add_error("visited_tiles", f"Pick up to {MAX_VISITED_TILES} tiles.")
        cleaned["visits"] = list(visits)

    def initial_from_payload(self, payload):
        """Fill an unbound form from a table update payload."""
        if payload.get("visited_tiles"):
            self.select_tiles(
                [f"{t['map_id']}:{t['q']}:{t['r']}" for t in payload["visited_tiles"]]
            )
        if self.map_on and payload.get("locations"):
            places = self.fields["locations"].queryset.filter(pk__in=payload["locations"])
            self.initial["locations"] = list(places.values_list("pk", flat=True))
            if payload.get("credit_kind") in LocationCredit.Kind.values:
                self.initial["credit_kind"] = payload["credit_kind"]
        played = set(payload.get("played", []))
        for pk in self.characters:
            if pk in played:
                self.fields[f"c{pk}-played"].initial = True
        recap = payload.get("recap")
        if recap is not None:
            self.initial["recap"] = recap
        for entry in payload.get("characters", []):
            pk = entry.get("character_id")
            if pk not in self.characters:
                continue
            if entry.get("xp"):
                self.fields[f"c{pk}-xp"].initial = entry["xp"]
            if entry.get("points") and self.points_on:
                self.fields[f"c{pk}-points"].initial = entry["points"]
            if entry.get("coins_cp"):
                self.fields[f"c{pk}-coins"].initial = entry["coins_cp"]
            wanted = {
                line["item_id"]: line["quantity"]
                for line in entry.get("items", [])
                if line.get("item_id") is not None
            }
            found = {i.pk: i for i in self.items.filter(pk__in=wanted)}
            initial = [
                {"item": found[item_pk], "quantity": qty}
                for item_pk, qty in wanted.items()
                if item_pk in found
            ]
            if initial:
                self.formsets[pk] = self.factory(
                    None,
                    prefix=f"items_{pk}",
                    initial=initial,
                    form_kwargs={
                        "items": self.items,
                        "club": self.club,
                        "allow_enchanted": True,
                    },
                )
        self.marked = self.marked or bool(played & set(self.characters))
        picked = payload.get("parcels") or []
        if "parcel" in self.fields and picked and isinstance(picked[0], int):
            self.fields["parcel"].initial = picked[0]
        self._bound_fields_cache = {}
        rebuilt = []
        for row in self.rows:
            fresh = WrapupRow(row.character, row.player_name, self)
            fresh.not_yes = row.not_yes
            fresh.has_request = row.has_request
            rebuilt.append(fresh)
        self.rows = sorted(rebuilt, key=lambda row: row.character.pk not in played)
        self._attach_splits(self._preset_from_payload(payload))

    def _preset_from_payload(self, payload):
        """The saved split amounts as {parcel pk: {char pk: {piece key: amount}}}."""
        preset = {}
        for block in self.split_blocks:
            entry = next(
                (
                    e
                    for e in payload.get("splits", [])
                    if isinstance(e, dict) and e.get("parcel_id") == block.parcel.pk
                ),
                None,
            )
            if entry is None:
                continue
            by_item = {p.item.pk: p.key for p in block.pieces if p.item is not None}
            amounts = {}
            for share in entry.get("shares", []):
                mine = amounts.setdefault(share.get("character_id"), {})
                if share.get("coins_cp"):
                    mine[COINS] = share["coins_cp"]
                for item in share.get("items", []):
                    key = by_item.get(item.get("item_id"))
                    if key is not None:
                        mine[key] = item.get("quantity") or 0
            preset[block.parcel.pk] = {
                row.character.pk: {
                    piece.key: amounts.get(row.character.pk, {}).get(piece.key, 0)
                    for piece in block.pieces
                }
                for row in self.rows
            }
        return preset

    def clean(self):
        cleaned = super().clean()
        if not self.marked:
            self.add_error(None, NOT_MARKED)
        elif not any(cleaned.get(f"c{pk}-played") for pk in self.characters):
            self.add_error(None, NO_ONE_PLAYED)
        self._check_seated_present()
        if any(not formset.is_valid() for formset in self.formsets.values()):
            self.add_error(None, FIX_ROWS)
        if self.split_missing:
            self.add_error(None, NO_PARCEL)
        if "visited_tiles" in self.fields:
            self._clean_visits(cleaned)
        self._check_splits(cleaned)
        return cleaned

    def _check_seated_present(self):
        """A seated character whose row is missing from the posted page stops the save."""
        seated = set(self._seated_here().values_list("character_id", flat=True))
        for pk in sorted(seated & set(self.characters)):
            if f"items_{pk}-TOTAL_FORMS" not in self.data:
                self.add_error(
                    None,
                    f"{self.characters[pk]} is seated at this table but is not on the page "
                    "you sent. Reload the page and check who played.",
                )

    def _check_splits(self, cleaned):
        """Shares of the characters who played may not add up to more than a parcel holds."""
        for block in self.split_blocks:
            for piece in block.pieces:
                given = sum(
                    cleaned.get(split_name(block.parcel, row.character, piece)) or 0
                    for row in block.targets()
                )
                if given > piece.total:
                    self.add_error(
                        None,
                        f"{block.parcel.name}: you gave out more {piece.name} "
                        "than the parcel holds.",
                    )

    def _split_lines(self, pk):
        lines = []
        for row in self.rows:
            if row.character.pk != pk or not row.split_target:
                continue
            for group in row.split_groups:
                for inp in group["inputs"]:
                    amount = self.cleaned_data.get(inp["bound"].name) or 0
                    if amount <= 0:
                        continue
                    piece = inp["piece"]
                    if piece.is_coins:
                        lines.append(Line(coins=amount))
                    else:
                        lines.append(Line(item=piece.item, quantity=amount))
        return lines

    @property
    def played_count(self):
        return sum(1 for row in self.rows if row.is_played)

    def _effective(self):
        """One record per played row: XP, copper and points after the for-everyone fallback."""
        xp_all = _positive_int(self["xp_all"].value())
        points_all = _positive_int(self["points_all"].value()) if self.points_on else None
        coins_all = _coins_cp(self["coins_all"].value())
        out = []
        for row in self.rows:
            if not row.is_played:
                continue
            xp = _positive_int(row.xp.value())
            xp = xp_all if xp is None else xp
            points = None
            if row.points:
                points = _positive_int(row.points.value())
                points = points_all if points is None else points
            coins = _coins_cp(row.coins.value())
            coins = coins_all if coins is None else coins
            if row.split_cp:
                coins = (coins or 0) + row.split_cp
            out.append({"row": row, "xp": xp, "coins": coins, "points": points})
        return out

    def give_text(self):
        """The 'This will give' sentence for the current (initial or posted) values."""
        xp, points, loot = [], [], 0
        for rec in self._effective():
            if rec["xp"] and rec["xp"] > 0:
                xp.append(rec["xp"])
            if rec["points"] and rec["points"] > 0:
                points.append(rec["points"])
            has_items = bool(rec["row"].split_item_count) or any(
                sub["item"].value() for sub in rec["row"].formset.forms
            )
            if (rec["coins"] or 0) > 0 or has_items:
                loot += 1
        places = len(self["locations"].value() or []) if self.map_on else 0
        return give_sentence(xp, points, loot, places, self._tile_count())

    def _tile_count(self):
        if "visited_tiles" not in self.fields:
            return 0
        count = len(self["visited_tiles"].value() or [])
        other = self["other_tiles"].value() or ""
        return count + len([part for part in other.split(";") if part.strip()])

    def odd_amounts(self):
        """Soft warnings for amounts far above the rest. They never block a save."""
        records = self._effective()
        warnings = []
        names = [rec["row"].character.name for rec in records]
        for i in _odd_in_column([rec["xp"] for rec in records]):
            warnings.append(f"{names[i]} gets much more XP than the others.")
        for i in _odd_in_column([rec["coins"] for rec in records]):
            warnings.append(f"{names[i]} gets many more coins than the others.")
        for rec in records:
            need = rec["row"].two_level_xp
            if rec["xp"] and need is not None and rec["xp"] >= need:
                warnings.append(f"This XP raises {rec['row'].character.name} by 2 or more levels.")
        return warnings

    def one_time_parcel(self):
        if self.is_bound:
            return self.cleaned_data.get("parcel")
        return self.initial_parcel

    def split_payload(self):
        """The `splits` list of a table update: each target's share, by parcel."""
        out = []
        for block in self.split_blocks:
            shares = []
            for row in block.targets():
                share = {"character_id": row.character.pk}
                items = []
                for piece in block.pieces:
                    amount = self.cleaned_data.get(split_name(block.parcel, row.character, piece))
                    if not amount or amount <= 0:
                        continue
                    if piece.is_coins:
                        share["coins_cp"] = amount
                    else:
                        items.append({"item_id": piece.item.pk, "quantity": amount})
                if items:
                    share["items"] = items
                if len(share) > 1:
                    shares.append(share)
            out.append({"parcel_id": block.parcel.pk, "shares": shares})
        return out

    def wrapup_data(self, splits=True):
        """The wrap-up to save. `splits=False` leaves the split shares out (a guest update)."""
        cleaned = self.cleaned_data
        xp_all = cleaned.get("xp_all") or 0
        points_all = cleaned.get("points_all") or 0
        data = WrapupData(recap=cleaned.get("recap", ""))
        if parcel := cleaned.get("parcel"):
            data.parcels.append(parcel)
        if splits:
            data.parcels += [b.parcel for b in self.split_blocks if b.parcel.one_time]
        data.also_ids = {row.character.pk for row in self.rows if row.not_yes}
        for pk, char in self.characters.items():
            played = bool(cleaned.get(f"c{pk}-played"))
            data.played[char] = played
            if not played:
                continue
            lines = []
            coins = cleaned.get(f"c{pk}-coins")
            if coins is None:
                coins = cleaned.get("coins_all") or 0
            if coins > 0:
                lines.append(Line(coins=coins))
            for sub in self.formsets[pk].forms:
                item = sub.cleaned_data.get("item")
                if item is not None:
                    lines.append(Line(item=item, quantity=sub.cleaned_data["quantity"]))
            split = self._split_lines(pk) if splits else []
            if split:
                lines = merge_lines(lines + split)
            if lines:
                data.loot[char] = lines
            xp = cleaned.get(f"c{pk}-xp")
            xp = xp_all if xp is None else xp
            if xp > 0:
                data.xp[char] = xp
            if self.points_on:
                points = cleaned.get(f"c{pk}-points")
                points = points_all if points is None else points
                if points > 0:
                    data.points[char] = points
        if self.map_on:
            kind = cleaned.get("credit_kind") or LocationCredit.Kind.DISCOVERED
            data.visits = cleaned.get("visits", [])
            data.map_credits = [(loc, kind) for loc in cleaned.get("locations", [])]
        return data
