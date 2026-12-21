"""Budget, armor and item level curves derived from original heirlooms or from items of the world database."""

from collections import namedtuple
from statistics import median

from .stats import norm

ARMOR_SUBCLASS = {"cloth": 1, "leather": 2, "mail": 3, "plate": 4}
STAT_TYPE = {
    "agility": 3, "strength": 4, "intellect": 5, "spirit": 6, "stamina": 7, "defense": 12, "dodge": 13, "parry": 14,
    "block": 15, "hit": 31, "crit": 32, "haste": 36, "expertise": 37, "attack_power": 38, "mp5": 43,
    "armor_penetration": 44, "spell_power": 45, "block_value": 48,
}
STAT_NAME = {number: name for name, number in STAT_TYPE.items()}
MIN_SAMPLES = 3
IDS_PER_SET = 1000
IDS_PER_SLOT = 20
GREEN = 2
CHEST, ROBE = 5, 20                     # InventoryType
JEWELRY_SUBCLASS = 0                    # class 4 (armor), subclass 0 (misc): necks, rings and trinkets

Ref = namedtuple("Ref", "entry quality subclass slot level item_level armor budget display itemset block robe",
                 defaults=(None, False))
Point = namedtuple("Point", "value source count")
STAT_COLUMNS = ", ".join(f"stat_type{i}, stat_value{i}" for i in range(1, 11))


def make_reference(values, slot, budget):
    """Budget is None if the fixed stats do not describe the whole item."""
    costs = budget["stat_costs"]
    points = []
    for i in range(1, 11):
        if values[f"stat_value{i}"] > 0:
            name = STAT_NAME.get(values[f"stat_type{i}"], "default")
            points.append(values[f"stat_value{i}"] * costs.get(name, costs["default"]))
    # Random stats are missing in the template, equip spells carry stats on many old items, and bonus armor is
    # paid from the same budget
    bonus_armor = values["bonus_armor"]
    complete = not (values["RandomProperty"] or values["RandomSuffix"] or values["spellid_1"] or bonus_armor > 0)
    return Ref(
        values["entry"], values["Quality"], values["subclass"], slot, values["RequiredLevel"], values["ItemLevel"],
        max(values["armor"] - bonus_armor, 0) or None,
        norm(points, budget["stat_exponent"]) if points and complete else None,
        values["displayid"], values["itemset"], values.get("block") or None)


def load_references(db, config):
    """Green and blue armor."""
    return load_armor(db, config, f"Quality IN ({GREEN}, {config['budget']['reference_quality']}) "
                                  "AND RequiredLevel > 0")


def load_look_items(db, config):
    """Armor of any quality that the looks in sets.yaml name. Only for the look, never for the values."""
    looks = [look for definition in config["sets"].values() for look in definition["looks"]]
    itemsets = sorted({look["itemset"] for look in looks if look.get("itemset")})
    entries = sorted({entry for look in looks for entry in look.get("items", {}).values()})
    return load_armor(db, config, f"(itemset IN ({', '.join(map(str, itemsets or [-1]))}) "
                                  f"OR entry IN ({', '.join(map(str, entries or [-1]))}))", robes=True)


def load_jewelry(db, config):
    """Green and blue necks and rings. Both rings of a category measure against the same ring references."""
    slots = {definition["inventory_type"]: "neck" if name == "neck" else "ring"
             for name, definition in config["jewelry_slots"].items()}
    rows = db.query(
        "SELECT entry, Quality, subclass, InventoryType, RequiredLevel, ItemLevel, armor, displayid, itemset, "
        "RandomProperty, RandomSuffix, spellid_1, ROUND(ArmorDamageModifier) AS bonus_armor, "
        f"{STAT_COLUMNS} FROM item_template WHERE class = 4 AND subclass = {JEWELRY_SUBCLASS} "
        f"AND Quality IN ({GREEN}, {config['budget']['reference_quality']}) AND RequiredLevel > 0 "
        f"AND InventoryType IN ({', '.join(map(str, slots))}) ORDER BY entry")
    references = []
    for row in rows:
        values = {key: int(value) for key, value in row.items()}
        references.append(make_reference(values, slots[values["InventoryType"]], config["budget"])._replace(armor=None))
    return references


def load_armor(db, config, condition, robes=False):
    inventory_types = {slot["inventory_type"]: name for name, slot in config["slots"].items()}
    if robes:
        inventory_types[ROBE] = inventory_types[CHEST]
    rows = db.query(
        "SELECT entry, Quality, subclass, InventoryType, RequiredLevel, ItemLevel, armor, displayid, itemset, "
        "RandomProperty, RandomSuffix, spellid_1, ROUND(ArmorDamageModifier) AS bonus_armor, "
        f"{STAT_COLUMNS} FROM item_template "
        f"WHERE class = 4 AND subclass BETWEEN 1 AND 4 AND {condition} "
        f"AND InventoryType IN ({', '.join(map(str, inventory_types))}) ORDER BY entry")
    references = []
    for row in rows:
        values = {key: int(value) for key, value in row.items()}
        reference = make_reference(values, inventory_types[values["InventoryType"]], config["budget"])
        references.append(reference._replace(robe=values["InventoryType"] == ROBE))
    return references


class Calibrator:
    def __init__(self, references, config, tiers, originals, slots=None):
        self._references = references
        self._originals = originals
        self._costs = config["budget"]["stat_costs"]
        self._exponent = config["budget"]["stat_exponent"]
        self._blue = config["budget"]["reference_quality"]
        self._window = config["budget"]["reference_level_window"]
        self._slots = list(slots or config["slots"])
        self._tiers = tiers
        self._factors = {}

    def _samples(self, field, tier, quality, slot=None, subclass=None):
        return [getattr(ref, field) for ref in self._references
                if ref.quality == quality and abs(ref.level - tier) <= self._window
                and getattr(ref, field) is not None and (slot is None or ref.slot == slot)
                and (subclass is None or ref.subclass == subclass)
                and (ref.subclass == ARMOR_SUBCLASS["cloth"] or ref.slot != "back")]

    def green_factor(self, field, subclass=None):
        """Median of blue/green over all tiers and slots where both have enough samples."""
        key = (field, subclass)
        if key not in self._factors:
            ratios = []
            for tier in self._tiers:
                for slot in self._slots:
                    blue = self._samples(field, tier, self._blue, slot, subclass)
                    green = self._samples(field, tier, GREEN, slot, subclass)
                    if len(blue) >= MIN_SAMPLES and len(green) >= MIN_SAMPLES:
                        ratios.append(median(blue) / median(green))
            # e.g. cloth armor only exists on the back slot of this set, but the ratio is measured on all slots
            self._factors[key] = Point(median(ratios) if ratios else 1.0, "", len(ratios))
        return self._factors[key]

    def _measure(self, field, tier, slot, subclass):
        samples = self._samples(field, tier, self._blue, slot, subclass)
        if len(samples) >= MIN_SAMPLES:
            return Point(median(samples), "blau", len(samples))

        # Armor depends on the armor class, stats and item level do not
        wide = subclass if field == "armor" else None
        if wide is None:
            samples = self._samples(field, tier, self._blue, slot)
            if len(samples) >= MIN_SAMPLES:
                return Point(median(samples), "blau/alle", len(samples))

        samples = self._samples(field, tier, GREEN, slot, wide)
        if len(samples) >= MIN_SAMPLES:
            return Point(median(samples) * self.green_factor(field, wide).value, "grün", len(samples))
        return None

    def curve(self, field, slot, subclass_of_tier):
        """One point per tier, never falling. subclass_of_tier maps a tier to the armor subclass of the set."""
        measured = {}
        for subclass in set(subclass_of_tier.values()):
            points = {tier: self._measure(field, tier, slot, subclass) for tier in self._tiers}
            points.update(self._from_other_slots(field, slot, subclass, points))
            measured.update({(tier, subclass): point for tier, point in points.items()})

        points = []
        for tier in self._tiers:
            subclass = subclass_of_tier[tier]
            point = measured[tier, subclass]
            if point is None:
                point = self._interpolate({t: measured[t, subclass].value for t in self._tiers
                                           if measured[t, subclass]}, tier)
            points.append(point)
        return self._monotonic(points)

    def item_level_curve(self):
        """Tier -> item level point, the same for every slot and set: blue (low tiers green) chests of all armor
        classes. Original heirlooms all have item level 1, and the item level changes neither stats nor damage."""
        return dict(zip(self._tiers, self.curve("item_level", "chest", dict.fromkeys(self._tiers, None))))

    def slot_ratio(self, field, slot, anchor, kind):
        """Median of slot/anchor over all tiers where blue or green items exist for both."""
        ratios = []
        for tier in self._tiers:
            ours, theirs = (self._measure(field, tier, name, ARMOR_SUBCLASS[kind]) for name in (slot, anchor))
            if ours and theirs:
                ratios.append(ours.value / theirs.value)
        if not ratios:
            raise SystemExit(f"Kein Verhältnis {slot}/{anchor} für {kind} messbar")
        return median(ratios)

    def heirloom_curve(self, field, slot, kind, stat_type):
        """Budget or armor of the original heirlooms, one point per tier.

        kind is the armor class of the set at the maximum level: plate and mail heirlooms themselves have the armor
        of the next lower class below level 40. Slots without an original get the mean of what the originals of the
        other slots yield through the slot ratios."""
        own = self._originals.for_slot(slot, kind, stat_type)
        if own:
            anchors = [(own, 1.0)]
        else:
            found = [self._originals.for_slot(other, kind, stat_type) for other in self._slots]
            anchors = [(item, self.slot_ratio(field, slot, item.slot, kind)) for item in found if item]
        if not anchors:
            raise SystemExit(f"Kein Original-Erbstück für {kind}")

        points = []
        for tier in self._tiers:
            values = []
            for item, ratio in anchors:
                armor, stats = self._originals.at(item, tier)
                value = armor if field == "armor" else norm(
                    [amount * self._costs.get(name, self._costs["default"]) for name, amount in stats.items()],
                    self._exponent)
                values.append(value * ratio)
            points.append(Point(sum(values) / len(values), "Original" if own else "Slot-Verhältnis", 0))
        return self._monotonic(points)

    def chest_ratio_curve(self, field, slot, subclass, chest_field, chest_subclasses, kind, stat_type):
        """Curve of the original heirloom chest x the ratio slot/chest of blue (or scaled green) items.

        chest_subclasses maps a tier to the armor subclass of the set. The median ratio of all tiers is used, so no step
        between two tiers is larger than that of the original chest. Armor is different if the set changes its armor
        class: the chest jumps there, a shield does not. Below the change the ratio rises from tier to tier, so each of
        those tiers uses its own one, and the median only covers the tiers from the change on."""
        ratios = {}
        for tier in self._tiers:
            ours = self._measure(field, tier, slot, subclass)
            chest = self._measure(chest_field, tier, "chest", chest_subclasses[tier])
            if ours and chest:
                ratios[tier] = ours.value / chest.value
        last = chest_subclasses[self._tiers[-1]]
        early = [tier for tier in self._tiers if field == "armor" and chest_subclasses[tier] != last]
        late = [ratio for tier, ratio in ratios.items() if tier not in early]
        if not late or (early and not any(tier in ratios for tier in early)):
            raise SystemExit(f"Kein Verhältnis {slot}/chest für {field} messbar")

        points = []
        for tier, point in zip(self._tiers, self.heirloom_curve(chest_field, "chest", kind, stat_type)):
            if tier in early:
                # Tiers without items take the ratio of the nearest measured one
                nearest = min((other for other in early if other in ratios), key=lambda other: abs(other - tier))
                ratio, count = ratios[nearest], 1
            else:
                ratio, count = median(late), len(late)
            points.append(Point(point.value * ratio, f"Original-Brust x {ratio:.3f}", count))
        return self._monotonic(points)

    def jewelry_curve(self, slot, chest_subclass, kind, stat_type):
        """Budget of a neck or ring: original heirloom chest x the ratio slot/chest of blue (or scaled green) items.

        Like the shield, with the median ratio of all tiers. If that makes any step larger than the one of the
        original chest between the same tiers, each tier takes its own ratio (the nearest measured one) instead.
        Raises if that does not hold either."""
        chest = self.heirloom_curve("budget", "chest", kind, stat_type)
        ratios = {}
        for tier in self._tiers:
            ours = self._measure("budget", tier, slot, JEWELRY_SUBCLASS)
            theirs = self._measure("budget", tier, "chest", chest_subclass)
            if ours and theirs:
                ratios[tier] = ours.value / theirs.value
        if not ratios:
            raise SystemExit(f"Kein Verhältnis {slot}/chest messbar")

        ratio = median(ratios.values())
        points = [Point(point.value * ratio, f"Original-Brust x {ratio:.3f}", len(ratios)) for point in chest]
        if steps_within(points, chest):
            return points
        points = []
        for tier, point in zip(self._tiers, chest):
            nearest = min(ratios, key=lambda other: (abs(other - tier), other))
            points.append(Point(point.value * ratios[nearest], f"Original-Brust x {ratios[nearest]:.3f} (je Stufe)", 1))
        points = self._monotonic(points)
        if not steps_within(points, chest):
            raise SystemExit(f"{slot}: Sprung größer als bei der Original-Brust, auch mit dem Verhältnis je Stufe")
        return points

    def reference_value(self, field, tier, slot, subclass):
        """Median of blue (or scaled green) items, None without enough of them."""
        point = self._measure(field, tier, slot, subclass)
        return point.value if point else None

    def _from_other_slots(self, field, slot, subclass, points):
        """Tiers outside the measured range, e.g. there are no low level helmets at all.

        Extending the line of the slot itself would be far too strong there, so take the other slots of the
        same tier and scale them by the ratio between the slots on the tiers both have."""
        known = [tier for tier in self._tiers if points[tier]]
        missing = [tier for tier in self._tiers if known and not known[0] <= tier <= known[-1]]
        estimates = {tier: [] for tier in missing}
        for other in self._slots:
            if not missing or other in (slot, "back"):
                continue
            theirs = {tier: self._measure(field, tier, other, subclass) for tier in self._tiers}
            ratios = [points[tier].value / theirs[tier].value for tier in known if theirs[tier]]
            for tier in missing:
                if ratios and theirs[tier]:
                    estimates[tier].append(theirs[tier].value * median(ratios))
        return {tier: Point(median(values), "andere Slots", len(values))
                for tier, values in estimates.items() if values}

    @staticmethod
    def _interpolate(known, tier):
        below = sorted(t for t in known if t < tier)
        above = sorted(t for t in known if t > tier)
        if below and above:
            low, high = below[-1], above[0]
        elif len(above) >= 2:
            low, high = above[:2]
        elif len(below) >= 2:
            low, high = below[-2:]
        else:
            raise SystemExit(f"Zu wenige Referenz-Items für Stufe {tier}")
        value = known[low] + (known[high] - known[low]) * (tier - low) / (high - low)
        # Extrapolating below the first measured tier must not reach zero
        return Point(max(value, known[min(known)] * tier / min(known)) if not below else value, "interpoliert", 0)

    @staticmethod
    def _monotonic(points):
        """Pool adjacent violators: falling stretches are replaced by their mean, weighted by sample count."""
        blocks = []
        for point in points:
            blocks.append([point.value, max(point.count, 1), 1])
            while len(blocks) > 1 and blocks[-2][0] > blocks[-1][0]:
                value, weight, size = blocks.pop()
                last = blocks[-1]
                last[0] = (last[0] * last[1] + value * weight) / (last[1] + weight)
                last[1] += weight
                last[2] += size
        values = [value for value, _, size in blocks for _ in range(size)]
        return [point._replace(value=value, source=point.source + ("*" if abs(value - point.value) > 1e-9 else ""))
                for point, value in zip(points, values)]


def steps_within(points, chest, tolerance=1e-9):
    """No step between two tiers is larger than the one of the chest between the same tiers."""
    return all(high.value / low.value <= high_chest.value / low_chest.value + tolerance
               for low, high, low_chest, high_chest in zip(points, points[1:], chest, chest[1:]))


def choose_displays(references, look_items, slots, subclass, first, last, blue, look):
    """One display per slot for the levels first..last, if possible from one item set so that the pieces match.

    The look may name the item set and single items per slot, which win over the set."""
    itemset, named = look.get("itemset"), look.get("items", {})
    middle = (first + last) / 2
    candidates = [ref for ref in references if first <= ref.level <= last]
    sets = {}
    for ref in look_items if itemset else candidates:
        if ref.itemset and ref.subclass == subclass and ref.slot != "back" and itemset in (None, ref.itemset):
            sets.setdefault(ref.itemset, {}).setdefault(ref.slot, ref)

    if itemset and not sets:
        raise SystemExit(f"Item-Set {itemset} hat keine passenden Teile für {first}-{last}")

    def rank(pieces):
        distance = abs(median(ref.level for ref in pieces.values()) - middle)
        return -len(pieces), distance, min(ref.entry for ref in pieces.values())

    chosen = dict(min(sets.values(), key=rank)) if sets else {}
    for slot, entry in named.items():
        wanted = ARMOR_SUBCLASS["cloth"] if slot == "back" else subclass
        fitting = [ref for ref in look_items if (ref.entry, ref.slot, ref.subclass) == (entry, slot, wanted)]
        if not fitting or not fitting[0].display:
            raise SystemExit(f"Item {entry} passt nicht als Optik für {slot} ({first}-{last})")
        chosen[slot] = fitting[0]
    for slot in slots:
        if slot in chosen:
            continue
        wanted = ARMOR_SUBCLASS["cloth"] if slot == "back" else subclass
        fitting = [ref for ref in candidates if ref.slot == slot and ref.subclass == wanted and ref.display]
        if not fitting:
            raise SystemExit(f"Keine Optik für {slot} ({first}-{last}) gefunden")
        target = median(ref.level for ref in chosen.values()) if chosen else middle
        chosen[slot] = min(fitting, key=lambda ref: (abs(ref.level - target), ref.quality != blue, ref.entry))
    return chosen
