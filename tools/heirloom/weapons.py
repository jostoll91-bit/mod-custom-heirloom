"""Weapons, shields and held items of a set.

Calculated apart from the armor with their own calibrator, so nothing in here can change an armor piece.
"""

import re
import struct
from collections import namedtuple

from .calibrate import (ARMOR_SUBCLASS, GREEN, IDS_PER_SET, IDS_PER_SLOT, STAT_COLUMNS, STAT_NAME, Calibrator,
                        Ref, make_reference)
from .stats import build_stats, fixed_stats, norm

CLASS_WEAPON, CLASS_ARMOR = 2, 4
SHIELD = 6
EPIC = 4
CANDIDATES = 5
TWO_HAND = 17
# Field of a shield -> field of the chest it follows. A chest has no block, its budget grows most like it.
THROWN, THROWN_SUBCLASS, INVTYPE_THROWN = "thrown", 16, 25
EQUIP_SPELLS = range(1, 6)
TRIGGER_ON_EQUIP = 1
CHEST_FIELD = {"armor": "armor", "block": "budget", "budget": "budget"}
ONE_HAND = (13, 21, 22)                 # either hand, main hand, off hand: same weapons, same models
TWO_HAND_SPREAD, SPREAD = 0.2, 0.3      # like Player::_ApplyWeaponDamage
UNUSABLE_NAME = re.compile(r"\b(test|deprecated|dep|old|monster|npc|ph|unused|placeholder)\b|[\[\]_]", re.I)

Look = namedtuple("Look", "entry name quality level display material sheath model stats")


def is_shield(definition):
    return definition["class"] == CLASS_ARMOR and definition["subclass"] == SHIELD


def read_models(path):
    """DisplayID -> model name of ItemDisplayInfo.dbc."""
    with open(path, "rb") as dbc:
        data = dbc.read()
    magic, records, fields, size, _ = struct.unpack_from("<4s4I", data)
    if magic != b"WDBC" or fields != 25:
        raise SystemExit(f"{path}: unerwartetes Format")
    strings = 20 + records * size
    models = {}
    for i in range(records):
        display, left = struct.unpack_from("<2I", data, 20 + i * size)
        start = strings + left
        models[display] = data[start:data.index(b"\0", start)].decode("latin-1")
    return models


def load_weapons(db, config, models):
    """References (green and blue) and possible looks of every weapon type.

    Looks are blue and epic items, and all items that sets.yaml names itself."""
    named = {entry for weapons in config["set_weapons"].values()
             for choice in weapons.get("items", {}).values() for entry in choice.values()}
    named.update(entry for weapons in config["set_weapons"].values()
                 for choice in weapons.get("candidates", {}).values() for entries in choice.values()
                 for entry in entries)
    blue = config["budget"]["reference_quality"]
    types = config["weapon_types"]
    names = {(d["class"], d["subclass"], d["inventory_type"]): name for name, d in types.items()}
    look_names = {}
    for name, definition in types.items():                  # throwing axes and knives share all three numbers
        item_class, subclass, inventory_type = (definition[key] for key in ("class", "subclass", "inventory_type"))
        for other in ONE_HAND if inventory_type in ONE_HAND else (inventory_type,):
            look_names.setdefault((item_class, subclass, other), []).append(name)
    rows = db.query(
        "SELECT entry, name, class, Quality, subclass, InventoryType, RequiredLevel, ItemLevel, armor, block, "
        "displayid, itemset, Material, sheath, RandomProperty, RandomSuffix, spellid_1, "
        f"ROUND(ArmorDamageModifier) AS bonus_armor, {STAT_COLUMNS} FROM item_template "
        f"WHERE (class, subclass, InventoryType) IN ({', '.join(map(str, look_names))}) "
        f"AND (Quality IN ({GREEN}, {blue}, {EPIC}) AND RequiredLevel > 0 "
        f"OR entry IN ({', '.join(map(str, sorted(named) or [0]))})) ORDER BY entry")
    references, looks = [], {name: [] for name in types}
    for row in rows:
        item_name = row.pop("name")
        values = {key: int(value) for key, value in row.items()}
        kind = values["class"], values["subclass"], values["InventoryType"]
        if kind in names and values["Quality"] in (GREEN, blue) and values["RequiredLevel"] > 0:
            reference = make_reference(values, names[kind], config["budget"])
            # Weapon budgets come from the original heirlooms and must not mix with those of shields and held items
            references.append(reference if values["class"] == CLASS_ARMOR
                              else reference._replace(budget=None, armor=None))
        if values["entry"] not in named and (
                values["Quality"] == GREEN or values["Material"] <= 0 or UNUSABLE_NAME.search(item_name)):
            continue
        model = models.get(values["displayid"], "")
        stats = {STAT_NAME.get(values[f"stat_type{i}"]) for i in range(1, 11) if values[f"stat_value{i}"] > 0}
        look = Look(values["entry"], item_name, values["Quality"], values["RequiredLevel"], values["displayid"],
                    values["Material"], values["sheath"], model, stats - {None})
        for name in look_names[kind]:
            # Looks chosen by hand may be carried differently, the item keeps the sheath of its weapon type
            fits = look.entry in named or look.sheath == types[name]["sheath"]
            if fits and re.match(types[name]["model"], model, re.I):
                looks[name].append(look)
    return references, looks


def load_thrown(db, config, spells):
    """Blue thrown weapons with their whole budget: fixed stats plus equip spells that raise one stat (most carry
    their attack power that way). Items with other spells, random stats or without damage (never finished) are left out.
    Only the ratio thrown/chest is measured with them."""
    budget = config["budget"]
    costs = budget["stat_costs"]
    columns = ", ".join(f"spellid_{i}, spelltrigger_{i}" for i in EQUIP_SPELLS)
    rows = db.query(
        f"SELECT entry, Quality, subclass, RequiredLevel, ItemLevel, displayid, itemset, {columns}, {STAT_COLUMNS} "
        f"FROM item_template WHERE class = {CLASS_WEAPON} AND subclass = {THROWN_SUBCLASS} "
        f"AND InventoryType = {INVTYPE_THROWN} AND Quality = {budget['reference_quality']} AND RequiredLevel > 0 "
        "AND RandomProperty = 0 AND RandomSuffix = 0 AND dmg_max1 > 0 AND entry < 900000 ORDER BY entry")
    references = []
    for row in rows:
        values = {key: int(value) for key, value in row.items()}
        points = [values[f"stat_value{i}"] * costs.get(STAT_NAME.get(values[f"stat_type{i}"]), costs["default"])
                  for i in range(1, 11) if values[f"stat_value{i}"] > 0]
        equip = [(values[f"spellid_{i}"], values[f"spelltrigger_{i}"]) for i in EQUIP_SPELLS
                 if values[f"spellid_{i}"] > 0]
        found = [spells.buff_points(spell, costs) if trigger == TRIGGER_ON_EQUIP else None for spell, trigger in equip]
        if None in found or not points + found:
            continue
        references.append(Ref(values["entry"], values["Quality"], values["subclass"], THROWN, values["RequiredLevel"],
                              values["ItemLevel"], None, norm(points + [effect[2] for effect in found],
                                                              budget["stat_exponent"]),
                              values["displayid"], values["itemset"]))
    return references


def weapon_calibrator(config, tiers, armor_references, weapon_references, originals):
    """Like the one of the armor, with shields and held items as additional slots."""
    held = [name for name, definition in config["weapon_types"].items() if definition["class"] == CLASS_ARMOR]
    return Calibrator(armor_references + weapon_references, config, tiers, originals, [*config["slots"], *held])


def split_secondaries(config, set_name):
    """Weapon type -> secondary stats. A shield or held item chooses first, its weapon prefers the remaining ones."""
    weights = config["sets"][set_name]["weights"]
    types = config["weapon_types"]
    fixed = fixed_stats(weights)
    count = config["budget"]["max_stats_per_item"] - len(fixed)
    ranking = sorted((name for name in weights if name not in fixed), key=lambda name: -weights[name])
    chosen, used = {}, []
    weapons = sorted(config["set_weapons"][set_name]["types"], key=lambda name: types[name]["class"] != CLASS_ARMOR)
    for weapon in weapons:
        own = [name for name in ranking if name == "block_value" and is_shield(types[weapon])]
        picks = (own + [name for name in ranking if name not in used + own]
                 + [name for name in ranking if name in used and name not in own])[:count]
        chosen[weapon] = [name for name in weights if name in picks]
        if types[weapon]["class"] == CLASS_ARMOR:
            used = picks
    return chosen


def suggest_looks(looks, weights, theme, first, last):
    """The best candidates for a level range, each with its own display.

    Theme means a keyword in the name and stats that fit the set: every stat of the set counts for an item, every
    other one against it. Then epic before blue and the middle of the level range before its ends."""
    keywords = re.compile(r"\b(" + "|".join(map(re.escape, theme)) + ")", re.I)

    def rank(look):
        fitting = sum(1 if stat in weights else -1 for stat in look.stats)
        return -(2 * bool(keywords.search(look.name)) + max(-2, min(2, fitting))), -look.quality, \
            abs(look.level - (first + last) / 2), look.entry

    best = {}
    for look in sorted((look for look in looks if first <= look.level <= last), key=rank):
        best.setdefault(look.display, look)
    return list(best.values())[:CANDIDATES]


def damage(dps, delay, two_hand):
    average, spread = dps * delay / 1000, TWO_HAND_SPREAD if two_hand else SPREAD
    return round(average * (1 - spread)), round(average * (1 + spread))


def dps_of(item):
    return (item["dmg_min"] + item["dmg_max"]) / 2 / (item["delay"] / 1000)


def build_weapons(config, set_name, calibrator, originals, looks, tiers, chest_kind, item_levels):
    """chest_kind is the armor class at the maximum level and the main stat type of the fitting original heirlooms.
    item_levels maps a tier to the item level point shared by all items, see Calibrator.item_level_curve."""
    settings, budget = config["global"], config["budget"]
    definition, weapons = config["sets"][set_name], config["set_weapons"][set_name]
    player_class = config["classes"][definition["class"]]
    factor = budget["weapon_power_factor"]
    active = [tier for tier in tiers if tier >= player_class["start_level"]]
    secondaries = split_secondaries(config, set_name)
    starts = [look["from"] for look in definition["looks"]]
    chest_subclasses = {tier: ARMOR_SUBCLASS[[entry["type"] for entry in player_class["armor"] if entry["from"] <= max(
        tier, player_class["start_level"])][-1]] for tier in tiers}
    items, candidates = [], {}

    for weapon in weapons["types"]:
        kind = config["weapon_types"][weapon]
        shield = is_shield(kind)
        subclasses = dict.fromkeys(tiers, kind["subclass"])
        curves = {"item_level": item_levels}
        original = originals.weapon(kind["reference"]) if "reference" in kind else None
        if original:
            delay = weapons.get("delay", {}).get(weapon, kind.get("delay", original.delay))
            scaled = {tier: originals.weapon_at(original, tier, kind.get("dps")) for tier in tiers}
            budgets = {tier: norm([value * budget["stat_costs"].get(stat, budget["stat_costs"]["default"])
                                   for stat, value in scaled[tier].stats.items()], budget["stat_exponent"])
                       for tier in tiers}
            if kind.get("budget") == "chest":
                points = calibrator.chest_ratio_curve("budget", THROWN, kind["subclass"], "budget", chest_subclasses,
                                                      *chest_kind)
                curves["budget"] = dict(zip(tiers, points))
                budgets = {tier: point.value for tier, point in curves["budget"].items()}
        else:
            delay = 0
            for field in ("budget", *(("armor", "block") if shield else ())):
                if shield and budget["reference"] == "heirloom":
                    points = calibrator.chest_ratio_curve(field, weapon, kind["subclass"], CHEST_FIELD[field],
                                                          chest_subclasses, *chest_kind)
                else:
                    points = calibrator.curve(field, weapon, subclasses)
                curves[field] = dict(zip(tiers, points))
            budgets = {tier: point.value for tier, point in curves["budget"].items()}
        # One point is the least an item can have
        budgets = {tier: max(1.0, value * factor) for tier, value in budgets.items()}
        stats = build_stats(active, {(weapon, tier): budgets[tier] for tier in tiers}, {weapon: secondaries[weapon]},
                            definition["weights"], budget["stat_costs"], budget["stat_min_level"],
                            budget["stat_exponent"])

        chosen = {}
        for i, start in enumerate(starts):
            last = starts[i + 1] - 1 if i + 1 < len(starts) else tiers[-1]
            picked = weapons.get("candidates", {}).get(start, {}).get(weapon)
            by_entry = {look.entry: look for look in looks[weapon]}
            missing = sorted(set(picked or []) - set(by_entry))
            if missing:
                raise SystemExit(f"{set_name}: keine passende Optik für {weapon}: {missing}")
            candidates[weapon, start] = [by_entry[entry] for entry in picked] if picked else suggest_looks(
                looks[weapon], definition["weights"], weapons["theme"], start, last)
            wanted = weapons.get("items", {}).get(start, {}).get(weapon)
            fitting = [look for look in looks[weapon] if look.entry == wanted] if wanted else candidates[weapon, start]
            if not fitting:
                raise SystemExit(f"{set_name}: keine passende Optik für {weapon} ab {start}"
                                 + (f" (Item {wanted})" if wanted else ""))
            chosen[start] = fitting[0]
            if fitting[0] not in candidates[weapon, start]:
                others = [look for look in candidates[weapon, start] if look.display != fitting[0].display]
                candidates[weapon, start] = [fitting[0], *others][:CANDIDATES]

        for tier in active:
            look = chosen[max(start for start in starts if start <= tier)]
            item = {
                "entry": settings["item_id_start"] + definition["id_index"] * IDS_PER_SET
                + kind["index"] * IDS_PER_SLOT + tiers.index(tier),
                "set_id": definition["id_index"], "slot": weapon, "slot_index": kind["index"],
                "tier": tier, "name_en": f"{kind['name_en']} {definition['name_en']}",
                "name_de": f"{kind['name_de']} {definition['name_de']}", "display": look.display, "look": look,
                "class": kind["class"], "subclass": kind["subclass"], "class_mask": player_class["mask"],
                "inventory_type": kind["inventory_type"], "quality": settings["quality"],
                "account_bound": settings["account_bound"], "sheath": kind["sheath"], "material": look.material,
                "item_level": max(1, round(curves["item_level"][tier].value)), "stats": dict(stats[weapon, tier]),
                "budget": budgets[tier], "delay": delay, "dmg_min": 0, "dmg_max": 0, "armor": 0, "block": 0,
                "damage_type": kind.get("damage_type", 0), "ammo_type": kind.get("ammo_type", 0),
                "ranged_mod": kind.get("ranged_mod", 0),
                "sources": {name: curve[tier] for name, curve in curves.items()}, "original": original,
                "blue_armor": calibrator.reference_value("armor", tier, weapon, kind["subclass"]) if shield else None,
            }
            if original:
                item["dmg_min"], item["dmg_max"] = damage(
                    scaled[tier].dps * factor, delay, kind["inventory_type"] == TWO_HAND)
                # Caster heirlooms get this on top of their budget, in exchange for less damage
                if scaled[tier].spell_power:
                    item["stats"]["spell_power"] = (item["stats"].get("spell_power", 0)
                                                    + round(scaled[tier].spell_power * factor))
            elif shield:
                item["armor"], item["block"] = (max(1, round(curves[field][tier].value * factor))
                                                for field in ("armor", "block"))
            items.append(item)
    return items, candidates
