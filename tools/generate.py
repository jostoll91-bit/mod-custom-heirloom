#!/usr/bin/env python3
"""Builds SQL, client Item.dbc, client patches and a report from sets.yaml.

Reads the world database, never writes to it. All files go to tools/output, release.py releases the SQL.
"""

import argparse
import os
from statistics import median

import yaml

from heirloom.calibrate import (ARMOR_SUBCLASS, IDS_PER_SET, IDS_PER_SLOT, JEWELRY_SUBCLASS, ROBE, STAT_TYPE,
                                Calibrator, choose_displays, load_jewelry, load_look_items, load_references)
from heirloom.db import WorldDB
from heirloom.enchants import build_enchants, load_dbcs, load_scrolls
from heirloom.npcs import build_npc_rows, check_foreign_npcs, load_npcs
from heirloom.output import write_dbc, write_mpq, write_spell_dbc, write_sql
from heirloom.scaling import OriginalHeirlooms
from heirloom.stats import assign_secondaries, build_stats, fixed_stats, norm
from heirloom.trinkets import (DESCRIPTION, KINDS, NAME, TOOLTIP, TRIGGER_ON_EQUIP, TRIGGER_ON_USE, SpellData,
                               buff_stat, build_spell, check_free, load_mechanics, load_trinket_references,
                               measure_armor, measure_effects, proc_ratio, refer_to, spell_dbc_columns, spell_dbc_row,
                               spell_id, uptime)
from heirloom.weapons import build_weapons, dps_of, load_thrown, load_weapons, read_models, weapon_calibrator

TOOLS = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(TOOLS)
CORE = os.path.dirname(os.path.dirname(MODULE))

ITEM_FLAG_IS_BOUND_TO_ACCOUNT = 0x08000000
ITEM_FLAG_UNIQUE_EQUIPPABLE = 0x00080000
MATERIAL_JEWELRY = 4
MAX_ITEM_ID = 999999
MAX_LEVEL = 80
BIND_WHEN_PICKED_UP = 1
MATERIAL = {"cloth": 7, "leather": 8, "mail": 5, "plate": 6}


def parse_arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", action="append", dest="sets",
                        help="nur dieses Set, mehrfach möglich (Standard: alle Sets, nötig zum Freigeben)")
    parser.add_argument("--check", action="store_true",
                        help="nur rechnen und Bericht ausgeben, keine Dateien schreiben")
    parser.add_argument("--conf", default=os.path.join(CORE, "env/dist/etc/worldserver.conf"))
    parser.add_argument("--base-dbc", default="/root/client-enUS/DBFilesClient/Item.dbc")
    parser.add_argument("--dbc-de", default="/root/client-enUS/DBFilesClient-deDE",
                        help="extrahierte DBCs des deDE-Clients (deutsche Texte der Verzauberungen)")
    return parser.parse_args()


def validate_tiers(settings):
    """At most 20 whole levels from 1 to 80, strictly rising: the index of a level is part of the item ID."""
    tiers = settings.get("tiers")
    if not isinstance(tiers, list) or not tiers or not all(type(tier) is int for tier in tiers):
        raise SystemExit("global.tiers muss eine Liste ganzer Zahlen sein")
    if len(tiers) > IDS_PER_SLOT:
        raise SystemExit(f"global.tiers hat {len(tiers)} Einträge, höchstens {IDS_PER_SLOT} passen in den ID-Bereich")
    if any(low >= high for low, high in zip(tiers, tiers[1:])):
        raise SystemExit("global.tiers muss streng aufsteigend sein")
    if not 1 <= tiers[0] <= tiers[-1] <= MAX_LEVEL:
        raise SystemExit(f"global.tiers muss zwischen 1 und {MAX_LEVEL} liegen")


def validate(config, names):
    validate_tiers(config["global"])
    groups = [*config["sets"].values(), *config.get("categories", {}).values(), *trinket_groups(config).values()]
    reserved = config.get("reserved", {})
    indexes = [definition.get("id_index") for definition in groups] + reserved.get("id_index", [])
    if None in indexes or len(set(indexes)) != len(indexes):
        raise SystemExit("Jedes Set und jede Kategorie braucht ein eigenes id_index")
    if min(indexes) < 0 or config["global"]["item_id_start"] + (max(indexes) + 1) * IDS_PER_SET - 1 > MAX_ITEM_ID:
        raise SystemExit(f"id_index außerhalb des ID-Bereichs bis {MAX_ITEM_ID}")
    slots = [slot.get("index") for slot in [*config["slots"].values(), *config["weapon_types"].values(),
                                            *config.get("jewelry_slots", {}).values(),
                                            *config.get("trinket_slots", {}).values()]] + reserved.get("index", [])
    if None in slots or len(set(slots)) != len(slots):
        raise SystemExit("Jeder Slot und jede Waffenart braucht einen eigenen index")
    if not 0 <= min(slots) <= max(slots) < IDS_PER_SET // IDS_PER_SLOT:
        raise SystemExit("Slot-Nummer außerhalb des ID-Bereichs eines Sets")
    for name, category in config.get("categories", {}).items():
        unknown = set(category["sets"]) - set(config["sets"])
        if unknown:
            raise SystemExit(f"{name}: unbekannte Sets {sorted(unknown)}")
        if set(category["stats"]) != set(config["jewelry_slots"]) or set(category["looks"]) != set(
                config["jewelry_slots"]):
            raise SystemExit(f"{name}: stats und looks brauchen genau die Slots {sorted(config['jewelry_slots'])}")
        used = {stat for stats in category["stats"].values() for stat in stats}
        if used - set(category["weights"]) or set(category["weights"]) - set(STAT_TYPE):
            raise SystemExit(f"{name}: jeder Wert in stats braucht ein Gewicht, jedes Gewicht einen bekannten Wert")
        if max(map(len, category["stats"].values())) > config["budget"]["max_stats_per_item"] - 2:
            raise SystemExit(f"{name}: zu viele Sekundärwerte für max_stats_per_item")
    for name, definition in groups_by_name(config).items():
        role = definition.get("role") or {}
        if not (isinstance(role.get("en"), str) and role["en"] and isinstance(role.get("de"), str) and role["de"]):
            raise SystemExit(f"{name}: role braucht en und de (Text im Menü des Quartiermeisters)")
    validate_trinkets(config)
    if config["budget"]["reference"] not in ("heirloom", "blue"):
        raise SystemExit("budget.reference muss heirloom oder blue sein")
    if not 3 <= config["budget"]["max_stats_per_item"] <= 10:
        raise SystemExit("max_stats_per_item muss zwischen 3 und 10 liegen")
    for name in names:
        if name not in config["sets"]:
            raise SystemExit(f"Unbekanntes Set: {name}")
        definition = config["sets"][name]
        unknown = set(definition["weights"]) - set(STAT_TYPE)
        if unknown:
            raise SystemExit(f"{name}: unbekannte Werte {sorted(unknown)}")
        weapons = config["set_weapons"].get(name, {}).get("types", [])
        unknown = set(weapons) - set(config["weapon_types"])
        if unknown or len(set(weapons)) != len(weapons):
            raise SystemExit(f"{name}: unbekannte oder doppelte Waffenarten in {weapons}")
        delays = config["set_weapons"].get(name, {}).get("delay", {})
        if any(weapon not in weapons or "reference" not in config["weapon_types"][weapon] for weapon in delays):
            raise SystemExit(f"{name}: delay nur für Waffenarten des Sets mit reference")
        variants = config["set_weapons"].get(name, {}).get("variants", [])
        if variants and (len(variants) < 2 or len(set(variants)) != len(variants) or set(variants) - set(weapons)):
            raise SystemExit(f"{name}: variants braucht mindestens zwei verschiedene Waffenarten aus types")


def trinket_groups(config):
    return config.get("trinkets", {}).get("groups", {})


def validate_trinkets(config):
    """Each group belongs to a category, its spell IDs stay inside the own range, every buff has a template, and every
    trinket exists on every tier (no level lock, docs/PLAN.md)."""
    if not trinket_groups(config):
        return
    settings, tiers = config["trinkets"], config["global"]["tiers"]
    if "min_level" in settings:
        raise SystemExit("trinkets.min_level gibt es nicht mehr: Schmuckstücke gibt es auf allen Stufen")
    if set(config["trinket_slots"]) != {"trinket_proc", "trinket_use"}:
        raise SystemExit("trinket_slots braucht genau trinket_proc und trinket_use")
    if not 0 < settings["use_factor"] or not 0 < settings["attack_interval"]:
        raise SystemExit("trinkets: use_factor und attack_interval müssen positiv sein")
    for name, trigger in settings["procs"].items():
        if any("{effect}" not in trigger[key] for key in ("text_en", "text_de")):
            raise SystemExit(f"trinkets.procs.{name}: text_en und text_de brauchen {{effect}}")
    spell_indexes = [group.get("spell_index") for group in trinket_groups(config).values()]
    if None in spell_indexes or len(set(spell_indexes)) != len(spell_indexes):
        raise SystemExit("Jede Schmuckstück-Gruppe braucht ein eigenes spell_index")
    for name, group in trinket_groups(config).items():
        if name not in config.get("categories", {}):
            raise SystemExit(f"trinkets.groups.{name}: keine Kategorie dieses Namens")
        for kind in ("proc_aura", "proc_buff", "use_buff"):
            if not settings["spell_id_start"] <= spell_id(config, name, kind, len(tiers) - 1) <= settings[
                    "spell_id_end"]:
                raise SystemExit(f"trinkets.groups.{name}: Spell-IDs außerhalb von spell_id_start bis spell_id_end")
        if group["proc"].get("trigger") not in settings["procs"]:
            raise SystemExit(f"trinkets.groups.{name}: proc.trigger muss unter trinkets.procs stehen")
        buffs = [group["proc"]["buff"], *(entry["buff"] for entry in group["use"]["buffs"])]
        unknown = [buff for buff in buffs if buff not in settings["buffs"]]
        if unknown:
            raise SystemExit(f"trinkets.groups.{name}: kein Eintrag unter trinkets.buffs für {unknown}")
        if "effect_en" not in settings["buffs"][group["proc"]["buff"]]:
            raise SystemExit(f"trinkets.groups.{name}: trinkets.buffs.{group['proc']['buff']} braucht "
                             "effect_en/effect_de")
        starts = [entry["from"] for entry in group["use"]["buffs"]]
        if starts[0] != tiers[0] or starts != sorted(set(starts)):
            raise SystemExit(f"trinkets.groups.{name}: use.buffs muss mit Level {tiers[0]} beginnen und aufsteigen")
        for kind in ("proc", "use"):
            if group[kind]["passive"] not in STAT_TYPE:
                raise SystemExit(f"trinkets.groups.{name}: unbekannter passiver Wert {group[kind]['passive']}")


def at_level(entries, level):
    """Last entry whose 'from' is not above the level."""
    return [entry for entry in entries if entry["from"] <= level][-1]


def all_tiers(settings):
    validate_tiers(settings)
    return list(settings["tiers"])


def max_level(config):
    return config["global"]["tiers"][-1]


def original_kind(config, name):
    """Armor class and main stat type of the original heirlooms that fit a set."""
    definition = config["sets"][name]
    kind = at_level(config["classes"][definition["class"]]["armor"], max_level(config))["type"]
    return kind, STAT_TYPE[fixed_stats(definition["weights"])[1]]


def build_set(config, name, calibrator, references, look_items, tiers, item_levels):
    settings, budget = config["global"], config["budget"]
    definition = config["sets"][name]
    player_class = config["classes"][definition["class"]]
    first_id = settings["item_id_start"] + definition["id_index"] * IDS_PER_SET
    factor = budget["power_factor"]
    armor_class = {tier: at_level(player_class["armor"], max(tier, player_class["start_level"]))["type"]
                   for tier in tiers}

    looks = {}
    starts = [look["from"] for look in definition["looks"]]
    for i, look in enumerate(definition["looks"]):
        last = starts[i + 1] - 1 if i + 1 < len(starts) else tiers[-1]
        if look["display"]:
            looks[look["from"]] = {slot: (look["display"][slot], None, False) for slot in config["slots"]}
        else:
            chosen = choose_displays(references, look_items, config["slots"], ARMOR_SUBCLASS[armor_class[max(
                tier for tier in tiers if tier <= last)]], look["from"], last, budget["reference_quality"],
                look)
            looks[look["from"]] = {slot: (ref.display, ref.entry, ref.robe) for slot, ref in chosen.items()}

    active_tiers = [tier for tier in tiers if tier >= player_class["start_level"]]
    set_kind, main_stat = original_kind(config, name)
    classes, curves = {}, {}
    for slot in config["slots"]:
        classes[slot] = {tier: "cloth" if slot == "back" else armor_class[tier] for tier in tiers}
        subclasses = {tier: ARMOR_SUBCLASS[kind] for tier, kind in classes[slot].items()}
        for field in ("budget", "armor"):
            if budget["reference"] == "blue":
                points = calibrator.curve(field, slot, subclasses)
            else:
                kind = "cloth" if slot == "back" and field == "armor" else set_kind
                points = calibrator.heirloom_curve(field, slot, kind, main_stat)
            for tier, point in zip(tiers, points):
                curves[field, slot, tier] = point
        for tier in tiers:
            curves["item_level", slot, tier] = item_levels[tier]

    budgets = {(slot, tier): curves["budget", slot, tier].value * factor for slot in config["slots"] for tier in tiers}
    secondaries = assign_secondaries(config["slots"], definition["weights"], budget["stat_min_level"],
                                     budget["max_stats_per_item"], budget["stat_exponent"])
    stats = build_stats(active_tiers, budgets, secondaries, definition["weights"], budget["stat_costs"],
                        budget["stat_min_level"], budget["stat_exponent"])

    items = []
    for slot, slot_definition in config["slots"].items():
        for tier_index, tier in enumerate(tiers):
            if tier < player_class["start_level"]:
                continue
            kind = classes[slot][tier]
            sources = [curves[field, slot, tier] for field in ("budget", "armor", "item_level")]
            names_en, names_de = (config[key]["back"] if slot == "back" else config[key][kind][slot]
                                  for key in ("slot_names_en", "slot_names_de"))
            display, display_source, robe = looks[at_level(definition["looks"], tier)["from"]][slot]
            items.append({
                "entry": first_id + slot_definition["index"] * IDS_PER_SLOT + tier_index,
                "set_id": definition["id_index"],
                "slot": slot, "slot_index": slot_definition["index"], "tier": tier, "kind": kind,
                "name_en": f"{names_en} {definition['name_en']}", "name_de": f"{names_de} {definition['name_de']}",
                "display": display, "display_source": display_source, "class_mask": player_class["mask"],
                "inventory_type": ROBE if robe else slot_definition["inventory_type"], "quality": settings["quality"],
                "account_bound": settings["account_bound"],
                "item_level": max(1, round(sources[2].value)), "armor": max(1, round(sources[1].value * factor)),
                "stats": stats[slot, tier], "budget": budgets[slot, tier], "sources": sources,
            })
    return items, (first_id, first_id + IDS_PER_SET - 1)


def category_mask(config, name):
    """AllowableClass of a category: every class that has one of its sets."""
    mask = 0
    for set_name in config["categories"][name]["sets"]:
        mask |= config["classes"][config["sets"][set_name]["class"]]["mask"]
    return mask


def load_jewelry_looks(db, config):
    """Item -> (DisplayID, InventoryType) of every item that a category names as its look."""
    entries = sorted({entry for category in config.get("categories", {}).values()
                      for entry in category["looks"].values()}
                     | {group[kind]["look"] for group in trinket_groups(config).values() for kind in ("proc", "use")})
    rows = db.query("SELECT entry, displayid, InventoryType FROM item_template "
                    f"WHERE entry IN ({', '.join(map(str, entries or [0]))})")
    return {int(row["entry"]): (int(row["displayid"]), int(row["InventoryType"])) for row in rows}


def build_jewelry(config, name, calibrator, looks, tiers, item_levels):
    """Neck and rings of a category. Budget from the original heirloom chest, see Calibrator.jewelry_curve."""
    settings, budget = config["global"], config["budget"]
    category, slots = config["categories"][name], config["jewelry_slots"]
    chest = category["chest"]
    chest_subclass = ARMOR_SUBCLASS[chest["armor"]]
    first_id = settings["item_id_start"] + category["id_index"] * IDS_PER_SET
    start = min(config["classes"][config["sets"][member]["class"]]["start_level"] for member in category["sets"])
    active = [tier for tier in tiers if tier >= start]

    curves = {}
    for slot in slots:
        reference = "neck" if slot == "neck" else "ring"
        curves[slot] = dict(zip(tiers, calibrator.jewelry_curve(reference, chest_subclass, chest["armor"],
                                                                STAT_TYPE[chest["stat"]])))
    budgets = {(slot, tier): curves[slot][tier].value * budget["power_factor"] for slot in slots for tier in tiers}
    stats = build_stats(active, budgets, {slot: category["stats"][slot] for slot in slots}, category["weights"],
                        budget["stat_costs"], budget["stat_min_level"], budget["stat_exponent"])

    items = []
    for slot, definition in slots.items():
        entry = category["looks"][slot]
        if entry not in looks or looks[entry][1] != definition["inventory_type"]:
            raise SystemExit(f"{name}: Item {entry} passt nicht als Optik für {slot}")
        for tier_index, tier in enumerate(tiers):
            if tier < start:
                continue
            items.append({
                "entry": first_id + definition["index"] * IDS_PER_SLOT + tier_index,
                "set_id": category["id_index"], "slot": slot, "slot_index": definition["index"], "tier": tier,
                "kind": "jewelry", "jewelry": True, "unique": definition["unique"],
                "name_en": f"{definition['name_en']} {category['name_en']}",
                "name_de": f"{definition['name_de']} {category['name_de']}",
                "display": looks[entry][0], "display_source": entry, "class_mask": category_mask(config, name),
                "inventory_type": definition["inventory_type"], "quality": settings["quality"],
                "account_bound": settings["account_bound"],
                "item_level": max(1, round(item_levels[tier].value)), "armor": 0,
                "stats": stats[slot, tier], "budget": budgets[slot, tier],
                "sources": [curves[slot][tier], item_levels[tier]],
            })
    return items, (first_id, first_id + IDS_PER_SET - 1)


def trinket_name(name):
    """Name of a trinket group in mod_custom_heirloom_set and for .heirloom give."""
    return f"{name}_trinkets"


def build_trinkets(config, name, calibrator, spells, ratio, looks, tiers, item_levels, mechanics, costs):
    """Proc and on-use trinket of a category on every tier, with their spells.

    Passive value: original heirloom chest x the ratio trinket/chest of blue items (passive stats only), like the
    neck. Proc: average = passive x ratio (median of real trinkets), peak = average / share of time active. On-use:
    average = proc average x use_factor, peak = average x cooldown / duration. Every value is at least 1.
    costs: stat_costs plus armor (measure_armor)."""
    settings = config["trinkets"]
    category, group = config["categories"][name], config["trinkets"]["groups"][name]
    chest = category["chest"]
    first_id = config["global"]["item_id_start"] + group["id_index"] * IDS_PER_SET
    curve = dict(zip(tiers, calibrator.jewelry_curve("trinket", ARMOR_SUBCLASS[chest["armor"]], chest["armor"],
                                                     STAT_TYPE[chest["stat"]])))
    trigger_name = group["proc"]["trigger"]
    trigger, proc_mechanics = settings["procs"][trigger_name], mechanics["procs"][trigger_name]
    proc_template = spells.spells[trigger["aura"]]
    proc_buff = settings["buffs"][group["proc"]["buff"]]
    proc_share = uptime(spells.duration(proc_buff["template"]), proc_mechanics["cooldown"], proc_mechanics["chance"],
                        settings["attack_interval"])

    def cost(stat):
        return costs.get(stat, costs["default"])

    def texts(name_en, name_de, description=None, tooltip=None):
        result = {NAME: {"enUS": name_en, "deDE": name_de}}
        if description:
            result[DESCRIPTION] = {"enUS": description[0], "deDE": description[1]}
        if tooltip:
            result[TOOLTIP] = {"enUS": tooltip[0], "deDE": tooltip[1]}
        return result

    items, new_spells = [], []
    for slot, definition in config["trinket_slots"].items():
        kind = "proc" if slot == "trinket_proc" else "use"
        own = group[kind]
        entry = own["look"]
        if entry not in looks or looks[entry][1] != definition["inventory_type"]:
            raise SystemExit(f"{name}: Item {entry} passt nicht als Optik für {slot}")
        item_en, item_de = f"{own['name_en']} {category['name_en']}", f"{own['name_de']} {category['name_de']}"
        spell_en, spell_de = f"{own['spell_en']} {category['name_en']}", f"{own['spell_de']} {category['name_de']}"
        for tier_index, tier in enumerate(tiers):
            passive_points = curve[tier].value * config["budget"]["power_factor"]
            proc_average = passive_points * ratio
            if kind == "proc":
                buff_name = group["proc"]["buff"]
                share, average = proc_share, proc_average
            else:
                buff_name = at_level(own["buffs"], tier)["buff"]
                share = min(spells.duration(settings["buffs"][buff_name]["template"]) / mechanics["use_cooldown"], 1)
                average = proc_average * settings["use_factor"]
            template, stat = settings["buffs"][buff_name], buff_stat(config, buff_name)
            peak = max(1, round(average / share / cost(stat)))
            buff = spell_id(config, name, f"{kind}_buff", tier_index)
            new_spells.append({
                "id": buff, "template": template["template"], "group": name, "tier": tier, "kind": f"{kind}_buff",
                "stat": stat, "value": peak, "duration": spells.duration(template["template"]),
                "numbers": build_spell(spells, template["template"], buff, value=peak),
                "texts": texts(spell_en, spell_de, (template["text_en"], template["text_de"]),
                               (template["aura_en"], template["aura_de"]))})
            spell = buff
            if kind == "proc":
                spell = spell_id(config, name, "proc_aura", tier_index)
                description = [trigger[f"text_{lang}"].replace("{effect}", template[f"effect_{lang}"])
                               for lang in ("en", "de")]
                new_spells.append({
                    "id": spell, "template": trigger["aura"], "group": name, "tier": tier, "kind": "proc_aura",
                    "trigger": trigger_name,
                    "numbers": build_spell(spells, proc_template[0], spell, trigger=buff),
                    "texts": texts(item_en, item_de, (refer_to(description[0], buff),
                                                      refer_to(description[1], buff)))})
            passive = own["passive"]
            items.append({
                "entry": first_id + definition["index"] * IDS_PER_SLOT + tier_index,
                "set_id": group["id_index"], "slot": slot, "slot_index": definition["index"], "tier": tier,
                "kind": "jewelry", "jewelry": True, "unique": definition["unique"],
                "name_en": item_en, "name_de": item_de, "display": looks[entry][0], "display_source": entry,
                "class_mask": category_mask(config, name), "inventory_type": definition["inventory_type"],
                "quality": config["global"]["quality"], "account_bound": config["global"]["account_bound"],
                "item_level": max(1, round(item_levels[tier].value)), "armor": 0,
                "stats": {passive: max(1, round(passive_points / cost(passive)))}, "budget": passive_points,
                "sources": [curve[tier], item_levels[tier]],
                "spell": {"id": spell, "trigger": TRIGGER_ON_EQUIP if kind == "proc" else TRIGGER_ON_USE,
                          **({"cooldown": -1, "category": 0, "category_cooldown": -1} if kind == "proc" else
                             mechanics["use_item"])},
                "effect": {"stat": stat, "buff": buff_name, "peak": peak, "share": share,
                           "average": peak * cost(stat) * share, "passive_points": passive_points},
            })
    return items, new_spells, (first_id, first_id + IDS_PER_SET - 1)


def template_row(item):
    """Only columns whose table default does not fit."""
    weapon = "look" in item
    row = {
        "entry": item["entry"], "class": item["class"] if weapon else 4,
        "subclass": item["subclass"] if weapon else JEWELRY_SUBCLASS if item.get("jewelry")
        else ARMOR_SUBCLASS[item["kind"]], "SoundOverrideSubclass": -1,
        "name": item["name_en"], "displayid": item["display"], "Quality": item["quality"],
        "Flags": ITEM_FLAG_IS_BOUND_TO_ACCOUNT if item["account_bound"] else 0,
        "InventoryType": item["inventory_type"], "AllowableClass": item["class_mask"], "AllowableRace": -1,
        "ItemLevel": item["item_level"], "RequiredLevel": item["tier"],
    }
    if item.get("unique"):
        row["Flags"] |= ITEM_FLAG_UNIQUE_EQUIPPABLE
    if item.get("spell"):
        spell = item["spell"]
        row.update({"spellid_1": spell["id"], "spelltrigger_1": spell["trigger"], "spellcooldown_1": spell["cooldown"],
                    "spellcategory_1": spell["category"], "spellcategorycooldown_1": spell["category_cooldown"]})
    stats = list(item["stats"].items())
    for i in range(10):
        name, value = stats[i] if i < len(stats) else (None, 0)
        row[f"stat_type{i + 1}"] = STAT_TYPE[name] if name else 0
        row[f"stat_value{i + 1}"] = value
    if weapon:
        # maxcount and the unique flags stay 0, so that a character can wield two of the same weapon
        row.update({"dmg_min1": item["dmg_min"], "dmg_max1": item["dmg_max"], "dmg_type1": item["damage_type"],
                    "armor": item["armor"], "delay": item["delay"], "ammo_type": item["ammo_type"],
                    "RangedModRange": item["ranged_mod"], "bonding": BIND_WHEN_PICKED_UP,
                    "Material": item["material"], "sheath": item["sheath"], "block": item["block"],
                    "MaxDurability": 0, "VerifiedBuild": 0})
        return row
    row.update({"armor": item["armor"], "delay": 0, "bonding": BIND_WHEN_PICKED_UP,
                "Material": MATERIAL_JEWELRY if item.get("jewelry") else MATERIAL[item["kind"]], "sheath": 0,
                "MaxDurability": 0, "VerifiedBuild": 0})
    return row


def check_items(items, max_stats):
    """No value, armor, block or damage may fall from one tier to the next."""
    for low, high in zip(items, items[1:]):
        if len(high["stats"]) > max_stats:
            raise SystemExit(f"{high['entry']}: mehr als {max_stats} Werte")
        if low["slot"] != high["slot"]:
            continue
        falling = [stat for stat, value in low["stats"].items() if high["stats"].get(stat, 0) < value]
        falling += [field for field in ("armor", "block", "dmg_min", "dmg_max")
                    if high.get(field, 0) < low.get(field, 0)]
        if falling:
            raise SystemExit(f"{low['entry']} -> {high['entry']}: {falling} sinkt")


def points_of(stats, costs):
    return [value * costs.get(name, costs["default"]) for name, value in stats.items()]


def table(header, rows):
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header),
            *("| " + " | ".join(map(str, row)) + " |" for row in rows), ""]


def report_distribution(config, name, items):
    """Which slot carries what, and how close the whole set is to the weights."""
    weights, budget = config["sets"][name]["weights"], config["budget"]
    fixed = fixed_stats(weights)
    last = [item for item in items if item["tier"] == items[-1]["tier"]]
    extra = [stat for stat in weights if stat not in fixed]
    lines = ["### Verteilung der Sekundärwerte", "",
             f"{', '.join(fixed)} sind auf jedem Item. Die Zuordnung gilt für alle Stufen.", ""]
    lines += table(["Slot", *extra], [[item["slot"], *("x" if stat in item["stats"] else "" for stat in extra)]
                                      for item in last])

    totals = {stat: sum(item["stats"].get(stat, 0) for item in last) for stat in weights}
    points = {stat: value * budget["stat_costs"].get(stat, budget["stat_costs"]["default"])
              for stat, value in totals.items()}
    lines += [f"Ganzes Set auf Stufe {last[0]['tier']}:", ""]
    lines += table(["Wert", "Summe", "Anteil", "Gewicht", "Slots"], [
        [stat, totals[stat], f"{100 * points[stat] / sum(points.values()):.1f} %",
         f"{100 * weight / sum(weights.values()):.1f} %", sum(stat in item["stats"] for item in last)]
        for stat, weight in weights.items()])

    lines += ["Budget je Stufe (ganzes Set). Über 100 %, wo ein Wert nicht sinken durfte oder aufgerundet wurde:", ""]
    rows = []
    for tier in dict.fromkeys(item["tier"] for item in items):
        pieces = [item for item in items if item["tier"] == tier]
        used = sum(norm(points_of(item["stats"], budget["stat_costs"]), budget["stat_exponent"]) for item in pieces)
        rows.append([tier, f"{100 * used / sum(item['budget'] for item in pieces):.0f} %"])
    return lines + table(["Stufe", "genutzt"], rows)


def report_originals(config, name, items, originals):
    costs, exponent = config["budget"]["stat_costs"], config["budget"]["stat_exponent"]
    lines = ["### Vergleich mit Original-Erbstücken", "",
             "Punkte = Summe (Wert x Kosten). Budget = dieselben Werte nach der nichtlinearen Formel, das ist der "
             "faire Vergleich bei unterschiedlich vielen Werten.", ""]
    for original in originals.matching(*original_kind(config, name)):
        rows = []
        for item in (item for item in items if item["slot"] == original.slot):
            armor, stats = originals.at(original, item["tier"])
            ours, theirs = points_of(item["stats"], costs), points_of(stats, costs)
            rows.append([item["tier"], f"{item['armor']} / {armor}",
                         *(f"{item['stats'].get(stat, 0)} / {stats.get(stat, 0)}" for stat in ("stamina", "strength")),
                         f"{sum(ours):.0f} / {sum(theirs):.0f}",
                         f"{norm(ours, exponent):.0f} / {norm(theirs, exponent):.0f}"])
        lines += [f"{original.slot}: {original.name} ({original.entry}), jeweils unser Item / Original", ""]
        lines += table(["Stufe", "Rüstung", "Ausdauer", "Stärke", "Punkte", "Budget"], rows)
    return lines


def report_weapons(config, name, items, candidates, originals):
    costs, exponent = config["budget"]["stat_costs"], config["budget"]["stat_exponent"]
    lines = [f"## {name}: Waffen, {len(items)} Items", "",
             "Getrennt von der Rüstung berechnet. DPS und Schaden sind die gerundeten Werte des Items.", ""]

    def values(stats):
        return ", ".join(f"{stat} {value}" for stat, value in stats.items()) or "-"

    def source(point):
        return f"{point.source} ({point.count})" if point.count else point.source

    for slot in dict.fromkeys(item["slot"] for item in items):
        pieces = [item for item in items if item["slot"] == slot]
        first, original = pieces[0], pieces[0]["original"]
        lines += [f"### {slot}: {first['name_en']} / {first['name_de']}, ID {first['entry']} bis "
                  f"{pieces[-1]['entry']}", ""]
        if original:
            derived = original.subclass != first["subclass"] or config["weapon_types"][slot].get("dps")
            lines += [f"Referenz: {original.name} ({original.entry})" + (
                ", **abgeleitet**: für diese Waffenart gibt es kein Original" if derived else ""), "",
                f"Tempo auf allen Stufen: {first['delay'] / 1000:.1f}", ""]
            if "budget" in first["sources"]:
                lines += [f"Werte-Budget nicht vom Original, sondern {source(first['sources']['budget'])}: Median des "
                          "Verhältnisses Wurfwaffe/Brust bei blauen Items, in Klammern die Zahl der Stufen mit genug "
                          "Items. Der Vergleich unten zeigt deshalb ein kleineres Budget als beim Original.", ""]
            lines += table(["ID", "Stufe", "Itemlevel", "DPS", "Schaden", "Tempo", "Werte"], [
                [item["entry"], item["tier"], item["item_level"], f"{dps_of(item):.1f}",
                 f"{item['dmg_min']}-{item['dmg_max']}", f"{item['delay'] / 1000:.1f}", values(item["stats"])]
                for item in pieces])
            for other in originals.weapons_of(original.subclass):
                rows = []
                for item in pieces:
                    theirs = originals.weapon_at(other, item["tier"])
                    ours, points = points_of(item["stats"], costs), points_of(theirs.stats, costs)
                    rows.append([item["tier"], f"{dps_of(item):.1f} / {theirs.dps}", values(theirs.stats),
                                 f"{sum(ours):.0f} / {sum(points):.0f}",
                                 f"{norm(ours, exponent):.0f} / {norm(points, exponent):.0f}"])
                lines += [f"Vergleich mit {other.name} ({other.entry}), Tempo {other.delay / 1000:.1f}"
                          + (f", dazu Zauber {other.spell}" if other.spell else "")
                          + (", **Referenz**" if other.entry == original.entry else "")
                          + ". Jeweils unser Item / Original:", ""]
                lines += table(["Stufe", "DPS", "Werte des Originals", "Punkte", "Budget"], rows)
        else:
            lines += ["Kein Original-Erbstück vorhanden. " + (
                "Kurve der Original-Erbstück-Brust x Verhältnis Schild/Brust (Median). Nur die Rüstung vor dem "
                "Wechsel der Rüstungsklasse nutzt das Verhältnis der eigenen Stufe. "
                "Block folgt dem Werte-Budget der Brust."
                if first["armor"] and config["budget"]["reference"] == "heirloom"
                else "An blauen und grünen Items gemessen."), ""]
            lines += table(["ID", "Stufe", "Itemlevel", "Rüstung", "Rüstung blau", "Block", "Werte",
                            "Budget Ziel / Item",
                            "Quellen (" + " / ".join(first["sources"]) + ")"], [
                [item["entry"], item["tier"], item["item_level"], item["armor"],
                 round(item["blue_armor"]) if item["blue_armor"] else "-", item["block"], values(item["stats"]),
                 f"{item['budget']:.0f} / {norm(points_of(item['stats'], costs), exponent):.0f}",
                 " / ".join(map(source, item["sources"].values()))] for item in pieces])

        starts = [start for weapon, start in candidates if weapon == slot]
        for start, end in zip(starts, [*(start - 1 for start in starts[1:]), max_level(config)]):
            used = next(item["look"].entry for item in pieces if item["tier"] >= start)
            lines += [f"Optik-Vorschläge für Stufe {start}-{end}:", ""]
            lines += table(["Nr.", "Item", "Name", "Level", "Qualität", "DisplayID", "Modell", "genutzt"], [
                [number, f"[{look.entry}](https://www.wowhead.com/wotlk/item={look.entry})", look.name, look.level,
                 {3: "blau", 4: "episch"}.get(look.quality, "NPC/einfach"), look.display, look.model.rsplit(".", 1)[0],
                 "x" if look.entry == used else ""] for number, look in enumerate(candidates[slot, start], 1)])
    return lines


def report_jewelry(config, name, items):
    category = config["categories"][name]
    costs, exponent = config["budget"]["stat_costs"], config["budget"]["stat_exponent"]
    lines = [f"## {name}: Hals und Ringe, {len(items)} Items, ID {items[0]['entry']} bis {items[-1]['entry']}", "",
             f"Sets: {', '.join(category['sets'])}. AllowableClass {category_mask(config, name)}. Budget: "
             f"Original-Erbstück-Brust ({category['chest']['armor']}, {category['chest']['stat']}) x Verhältnis "
             "Hals bzw. Ring zu Brust bei blauen Items.", ""]
    for slot in config["jewelry_slots"]:
        pieces = [item for item in items if item["slot"] == slot]
        lines += [f"### {slot}: {pieces[0]['name_en']} / {pieces[0]['name_de']}, Optik von Item "
                  f"{pieces[0]['display_source']} (DisplayID {pieces[0]['display']})"
                  + (", einzigartig anlegbar" if pieces[0]["unique"] else ""), ""]
        lines += table(["ID", "Stufe", "Itemlevel", "Werte", "Budget Ziel / Item", "Quelle"], [
            [item["entry"], item["tier"], item["item_level"],
             ", ".join(f"{stat} {value}" for stat, value in item["stats"].items()),
             f"{item['budget']:.0f} / {norm(points_of(item['stats'], costs), exponent):.0f}",
             item["sources"][0].source] for item in pieces])
    return lines


def trinket_rows(config, items, tiers=None):
    """One row per tier: both items, passive values, peak and average of proc and on-use (in the unit of the stat)."""
    costs = config["budget"]["stat_costs"]
    rows = []
    for tier in dict.fromkeys(item["tier"] for item in items):
        if tiers and tier not in tiers:
            continue
        proc, use = (next(item for item in items if item["tier"] == tier and item["slot"] == slot)
                     for slot in ("trinket_proc", "trinket_use"))

        def passive(item):
            return ", ".join(f"{stat} {value}" for stat, value in item["stats"].items())

        def average(item):
            effect = item["effect"]
            return f"{effect['peak'] * effect['share']:.0f} ({effect['average']:.0f} P.)"
        rows.append([tier, f"{proc['entry']} / {use['entry']}", proc["item_level"], passive(proc), passive(use),
                     f"{proc['effect']['stat']} {proc['effect']['peak']}", average(proc),
                     f"{use['effect']['stat']} {use['effect']['peak']}", average(use),
                     f"{use['effect']['average'] / proc['effect']['average']:.2f}",
                     f"{proc['effect']['passive_points']:.0f}", f"{proc['spell']['id']} / {use['spell']['id']}"])
    return table(["Stufe", "Item Proc / On-Use", "Itemlevel", "Passiv Proc", "Passiv On-Use", "Proc-Spitze",
                  "Proc-Ø (Punkte)", "On-Use-Spitze", "On-Use-Ø (Punkte)", "On-Use/Proc", "Passiv (Punkte)",
                  "Spell Anlegen / Benutzen"], rows)


REPORT_TIERS = (1, 5, 10, 15, 20, 40, 60, 70, 80)


def trinket_summary(config, trinkets):
    """Passive values, peak and average of proc and on-use of every group on a few tiers, in the unit of the stat."""
    rows = []
    for name, (items, _) in trinkets["groups"].items():
        for tier in REPORT_TIERS:
            pieces = {item["slot"]: item for item in items if item["tier"] == tier}
            if len(pieces) != 2:
                continue
            proc, use = pieces["trinket_proc"], pieces["trinket_use"]

            def passive(item):
                return ", ".join(f"{stat} {value}" for stat, value in item["stats"].items())

            def average(item):
                return f"{item['effect']['peak'] * item['effect']['share']:.1f}"
            rows.append([name, tier, passive(proc), f"{proc['effect']['stat']} {proc['effect']['peak']}",
                         average(proc), passive(use), f"{use['effect']['stat']} {use['effect']['peak']}",
                         average(use), f"{use['effect']['average'] / proc['effect']['average']:.2f}"])
    return table(["Kategorie", "Stufe", "Passiv Proc", "Proc-Spitze", "Proc-Ø", "Passiv On-Use", "On-Use-Spitze",
                  "On-Use-Ø", "On-Use/Proc (Punkte)"], rows)


def report_trinkets(config, trinkets):
    if not trinkets["groups"]:
        return []
    settings, mechanics, spells = config["trinkets"], trinkets["mechanics"], trinkets["spells"]
    lines = ["## Schmuckstücke", "",
             f"Spell-IDs {trinkets['range'][0]}-{trinkets['range'][1]}, alle Stufen ab Level "
             f"{config['global']['tiers'][0]}. Vorlagen (Mechanik, Dauer, Symbol; ersetzt werden nur Höhe, IDs und "
             "Texte):", ""]
    for name, trigger in settings["procs"].items():
        own = mechanics["procs"][name]
        row = own["row"]
        lines.append(f"- Auslöser {name}: Proc-Aura {trigger['aura']} {spells.name(trigger['aura'])}, Chance "
                     f"{own['chance']:g} %, interne Abklingzeit {own['cooldown']:g} s, spell_proc SpellTypeMask "
                     f"{row['SpellTypeMask']}, SpellPhaseMask {row['SpellPhaseMask']}, ProcFlags "
                     f"0x{row['ProcFlags'] or spells.spells[trigger['aura']][34]:x}"
                     f"{'' if row['ProcFlags'] else ' (aus Spell.dbc)'}")
    lines += [f"- On-Use: Abklingzeit und Kategorie von Item {settings['use']['item']}: "
              f"{mechanics['use_item']['cooldown'] / 1000:g} s, Kategorie {mechanics['use_item']['category']} "
              f"({mechanics['use_item']['category_cooldown'] / 1000:g} s)",
              *(f"- Buff {buff}: {definition['template']} {spells.name(definition['template'])}, "
                f"{spells.duration(definition['template']):g} s" for buff, definition in settings["buffs"].items()),
              "",
              f"Laufzeit des Procs: Dauer / (interne Abklingzeit + {settings['attack_interval']:g} s / Chance). "
              f"Proc-Ø = passiver Wert (Punkte) x {trinkets['ratio']:.3f} (Median echter Schmuckstücke), "
              f"On-Use-Ø = Proc-Ø x {settings['use_factor']:g}. Spitze = Ø / Laufzeit. Ø in der Einheit des Werts, "
              "in Klammern in Punkten (stat_costs). Jeder Wert mindestens 1.", ""]
    pairs, armor_ratio = trinkets["armor"]
    lines += ["### Umrechnung Rüstung in Punkte", "",
              "Echte On-Use-Schmuckstücke, die nur Rüstung geben, gegen On-Use-Schmuckstücke mit gleichem Itemlevel, "
              "gleicher Dauer und Abklingzeit, die einen Wert erhöhen (Punkte nach stat_costs). Rüstung je Punkt = "
              "Rüstung / Median der Punkte.", ""]
    lines += table(["Item", "Name", "Itemlevel", "Rüstung", "Dauer", "Abklingzeit", "Vergleich", "Punkte",
                    "Rüstung je Punkt"],
                   [[pair.entry, pair.name, pair.item_level, f"{pair.armor:g}", f"{pair.duration:g} s",
                     f"{pair.cooldown:g} s", pair.others, f"{pair.points:.0f}", f"{pair.ratio:.2f}"]
                    for pair in pairs])
    lines += [f"Median {armor_ratio:.2f} Rüstung je Punkt, also kostet 1 Rüstung {1 / armor_ratio:.4f} Punkte. "
              f"Beispiel: On-Use-Ø 10 Punkte bei 20 s von 120 s = Spitze 10 / (20/120) / {1 / armor_ratio:.4f} = "
              f"{round(10 / (20 / 120) * armor_ratio)} Rüstung.", ""]
    lines += ["### Übersicht", ""] + trinket_summary(config, trinkets)
    for name, (items, _) in trinkets["groups"].items():
        group = settings["groups"][name]
        lines += [f"### {name}: {len(items)} Items, ID {items[0]['entry']} bis {items[-1]['entry']}", ""]
        for slot in config["trinket_slots"]:
            first = next(item for item in items if item["slot"] == slot)
            lines += [f"- {slot}: {first['name_en']} / {first['name_de']}, Optik von Item {first['display_source']} "
                      f"(DisplayID {first['display']}), einzigartig anlegbar"]
        category = config["categories"][name]
        for kind in ("proc", "use"):
            lines += [f"- Spell {kind}: {group[kind]['spell_en']} {category['name_en']} / {group[kind]['spell_de']} "
                      f"{category['name_de']}"]
        lines += [f"- Auslöser: {group['proc']['trigger']}, Proc-Buff {group['proc']['buff']}, On-Use "
                  + ", ".join(f"ab {entry['from']} {entry['buff']}" for entry in group["use"]["buffs"])]
        lines += ["", "Passiver Wert: " + items[0]["sources"][0].source, ""]
        lines += trinket_rows(config, items)
    effects = trinkets["effects"]
    for kind, label in (("proc", "Proc"), ("use", "On-Use")):
        chosen = [effect for effect in effects if effect.kind == kind]
        lines += [f"### Messung {label}: {len(chosen)} echte Schmuckstücke, Median Ø/passiv "
                  f"{median(effect.ratio for effect in chosen):.3f}", ""]
        lines += table(["Item", "Name", "Qualität", "Level", "Passiv", "Effekt", "Dauer", "Abklingzeit", "Chance",
                        "Laufzeit", "Ø (Punkte)", "Ø/passiv"], [
            [effect.entry, effect.name, effect.quality, effect.level, effect.passive,
             f"{effect.stat} {effect.peak:g}", f"{effect.duration:g} s", f"{effect.cooldown:g} s",
             f"{effect.chance:g} %" if effect.chance else "-", f"{100 * effect.uptime:.0f} %",
             f"{effect.average:.0f}", f"{effect.ratio:.2f}"] for effect in chosen])
    return lines


def build_report(config, sets, calibrator, used_factors, originals, weapons, jewelry=None, trinkets=None):
    costs = config["budget"]["stat_costs"]
    lines = [
        "# Generator-Bericht", "",
        "Quellen (Werte / Rüstung / Itemlevel), in Klammern die Zahl der Referenz-Items:", "",
        "- `Original`: Original-Erbstück dieses Slots, über ScalingStatDistribution und ScalingStatValues berechnet",
        "- `Slot-Verhältnis`: Original-Erbstücke der anderen Slots x Verhältnis der Slots bei blauen und grünen Items",
        "- `blau`: Median blauer Items, gleicher Slot und gleiche Rüstungsklasse",
        "- `blau/alle`: wie oben, aber über alle Rüstungsklassen (nur Werte und Itemlevel)",
        "- `grün`: Median grüner Items x gemessener Faktor blau/grün",
        "- `andere Slots`: keine Items so niedriger Stufe für diesen Slot; aus anderen Slots derselben Stufe, "
        "skaliert mit dem Verhältnis der Slots (in Klammern die Zahl der Slots)",
        "- `interpoliert`: aus den Nachbarstufen berechnet",
        "- `*`: geglättet, damit die Kurve nie fällt", "",
        "Bonusrüstung der Referenz-Items ist herausgerechnet.", "",
        "Faktoren blau/grün: " + ", ".join(
            f"{label} {calibrator.green_factor(*key).value:.2f} ({calibrator.green_factor(*key).count} Vergleiche)"
            for label, key in used_factors.items()), "",
    ]

    def source(point):
        return f"{point.source} ({point.count})" if point.count else point.source

    for name, items in sets.items():
        lines += [f"## {name}: {len(items)} Items, ID {items[0]['entry']} bis {items[-1]['entry']}", ""]
        lines += report_distribution(config, name, items)
        lines += report_originals(config, name, items, originals)
        for slot in dict.fromkeys(item["slot"] for item in items):
            pieces = [item for item in items if item["slot"] == slot]
            displays = dict.fromkeys((item["display"], item["display_source"], item["kind"]) for item in pieces)
            lines += [f"### {slot}", "", "Namen: " + ", ".join(dict.fromkeys(
                f"{item['name_en']} / {item['name_de']}" for item in pieces)), "",
                "DisplayIDs: " + ", ".join(f"{display} ({kind}, " + (f"von Item {entry})" if entry else "aus YAML)")
                                            for display, entry, kind in displays), ""]
            original = originals.for_slot(slot, *original_kind(config, name))
            rows = []
            for item in pieces:
                row = [item["entry"], item["tier"], item["kind"], item["item_level"], item["armor"],
                       ", ".join(f"{stat} {value}" for stat, value in item["stats"].items()),
                       " / ".join(map(source, item["sources"]))]
                if original:
                    armor, stats = originals.at(original, item["tier"])
                    row.append(f"Rüstung {armor}, stamina {stats.get('stamina', 0)}, strength "
                               f"{stats.get('strength', 0)}, Punkte {sum(points_of(stats, costs)):.0f}")
                rows.append(row)
            lines += table(["ID", "Stufe", "Art", "Itemlevel", "Rüstung", "Werte", "Quellen"]
                           + (["Original-Erbstück"] if original else []), rows)
        if name in weapons:
            lines += report_weapons(config, name, *weapons[name], originals)
    for name, items in (jewelry or {}).items():
        lines += report_jewelry(config, name, items)
    lines += report_trinkets(config, trinkets or {"groups": {}})
    return "\n".join(lines)


def groups_by_name(config):
    return {**config["sets"], **config.get("categories", {})}


def menu_texts(config, name):
    """What the quartermaster shows for a set, a category or its trinkets, (English, German)."""
    if name.endswith("_trinkets") and name[:-len("_trinkets")] in trinket_groups(config):
        definition = config["categories"][name[:-len("_trinkets")]]
        return (f"{definition['role']['en']}: trinkets {definition['name_en']}",
                f"{definition['role']['de']}: Schmuckstücke {definition['name_de']}")
    definition = config["sets"].get(name) or config["categories"][name]
    if name in config["sets"]:
        return (f"{definition['role']['en']}: armor and weapons {definition['name_en']}",
                f"{definition['role']['de']}: Rüstung und Waffen {definition['name_de']}")
    return (f"{definition['role']['en']}: neck and rings {definition['name_en']}",
            f"{definition['role']['de']}: Hals und Ringe {definition['name_de']}")


def variant_rows(config, names):
    """Weapon types of which a character gets only one. The name is the one in sets.yaml, for .heirloom give."""
    rows = []
    for name in names:
        set_id = config["sets"][name]["id_index"]
        for position, weapon in enumerate(config["set_weapons"].get(name, {}).get("variants", [])):
            kind = config["weapon_types"][weapon]
            rows.append({"id": set_id * 100 + position, "set_id": set_id, "position": position, "slot": kind["index"],
                         "name": weapon, "menu_en": kind["name_en"], "menu_de": kind["name_de"]})
    return rows


def load_enchants(path=None):
    with open(path or os.path.join(TOOLS, "enchants.yaml"), encoding="utf-8") as source:
        return yaml.safe_load(source)


def calculate_quartermaster(arguments, selection=None, npcs=None):
    """Rows of the enchantment scrolls and the tables of the quartermaster NPC. Needs the database and the DBCs."""
    selection, npcs = selection or load_enchants(), npcs or load_npcs()
    spells, texts, profession = load_dbcs(os.path.dirname(arguments.base_dbc), arguments.dbc_de)
    with WorldDB(arguments.conf) as db:
        enchants = build_enchants(selection, spells, texts, profession, load_scrolls(db))
        check_foreign_npcs(db, npcs)
    return enchants, build_npc_rows(npcs)


def load_config():
    with open(os.path.join(TOOLS, "sets.yaml"), encoding="utf-8") as source:
        return yaml.safe_load(source)


def check_foreign_items(db, id_range, own):
    """The ID range of a set may only contain items that the generator creates itself."""
    rows = db.query(f"SELECT entry, name FROM item_template WHERE entry BETWEEN {id_range[0]} AND {id_range[1]}")
    foreign = [row for row in rows if own.get(row["entry"]) != row["name"]]
    if foreign:
        raise SystemExit(f"ID-Bereich {id_range} enthält fremde Items: {foreign[:3]}")


def calculate(config, names, arguments, categories=None):
    """Everything that needs the database: armor and weapons per set, necks, rings and trinkets per category, ID ranges
    and what the report needs. Without categories all of them, if names are all sets, otherwise none."""
    if categories is None:
        categories = list(config.get("categories", {})) if set(names) == set(config["sets"]) else []
    validate(config, names)
    tiers = all_tiers(config["global"])
    if len(tiers) > IDS_PER_SLOT:
        raise SystemExit("Zu viele Stufen für den ID-Bereich eines Slots")
    max_stats = config["budget"]["max_stats_per_item"]
    dbc_dir = os.path.dirname(arguments.base_dbc)

    with WorldDB(arguments.conf) as db:
        references = load_references(db, config)
        look_items = load_look_items(db, config)
        originals = OriginalHeirlooms(db, dbc_dir, config["slots"])
        calibrator = Calibrator(references, config, tiers, originals)
        item_levels = calibrator.item_level_curve()
        weapon_references, looks = load_weapons(db, config, read_models(os.path.join(dbc_dir, "ItemDisplayInfo.dbc")))
        spells = SpellData(dbc_dir, arguments.dbc_de)
        weapon_references += load_thrown(db, config, spells)
        held_calibrator = weapon_calibrator(config, tiers, references, weapon_references, originals)
        sets, weapons, ranges = {}, {}, []
        for name in names:
            sets[name], id_range = build_set(config, name, calibrator, references, look_items, tiers, item_levels)
            check_items(sets[name], max_stats)
            own = {str(item["entry"]): item["name_en"] for item in sets[name]}
            if config["set_weapons"].get(name):
                weapons[name] = build_weapons(config, name, held_calibrator, originals, looks, tiers,
                                              original_kind(config, name), item_levels)
                check_items(weapons[name][0], max_stats)
                own.update((str(item["entry"]), item["name_en"]) for item in weapons[name][0])
            ranges.append(id_range)
            check_foreign_items(db, id_range, own)
        jewelry = {}
        if categories:
            jewelry_calibrator = Calibrator(references + load_jewelry(db, config), config, tiers, originals,
                                            [*config["slots"], "neck", "ring"])
            looks = load_jewelry_looks(db, config)
        for name in categories:
            jewelry[name], id_range = build_jewelry(config, name, jewelry_calibrator, looks, tiers, item_levels)
            check_items(jewelry[name], max_stats)
            ranges.append(id_range)
            check_foreign_items(db, id_range, {str(item["entry"]): item["name_en"] for item in jewelry[name]})
        trinkets = calculate_trinkets(db, config, [name for name in categories if name in trinket_groups(config)],
                                      spells, references, originals, looks if categories else {}, tiers,
                                      item_levels, ranges)
    return sets, weapons, ranges, calibrator, originals, jewelry, trinkets


def calculate_trinkets(db, config, names, spells, references, originals, looks, tiers, item_levels, ranges):
    """Trinkets of the categories and what the report and the spell tables need. Empty without names."""
    if not names:
        return {"groups": {}}
    max_stats = config["budget"]["max_stats_per_item"]
    armor = measure_armor(db, spells, config)
    costs = {**config["budget"]["stat_costs"], "armor": 1 / armor[1]}
    mechanics = load_mechanics(db, spells, config, costs["armor"])
    effects = measure_effects(db, spells, config)
    ratio = proc_ratio(effects)
    calibrator = Calibrator(references + load_trinket_references(db, config), config, tiers, originals,
                            [*config["slots"], "trinket"])
    groups, own_spells = {}, set()
    for name in names:
        items, new_spells, id_range = build_trinkets(config, name, calibrator, spells, ratio, looks, tiers,
                                                     item_levels, mechanics, costs)
        check_items(items, max_stats)
        ranges.append(id_range)
        check_foreign_items(db, id_range, {str(item["entry"]): item["name_en"] for item in items})
        groups[name] = items, new_spells
        own_spells.update(spell["id"] for spell in new_spells)
    first, last = config["trinkets"]["spell_id_start"], config["trinkets"]["spell_id_end"]
    in_client, in_database = check_free(spells, db, first, last)
    if in_client or set(in_database) - own_spells:
        raise SystemExit(f"Spell-IDs {first}-{last} schon vergeben: Spell.dbc {in_client[:5]}, spell_dbc "
                         f"{sorted(set(in_database) - own_spells)[:5]}")
    return {"groups": groups, "effects": effects, "ratio": ratio, "mechanics": mechanics, "spells": spells,
            "range": (first, last), "armor": armor, "costs": costs}


def main():
    arguments = parse_arguments()
    config = load_config()
    sets, weapons, ranges, calibrator, originals, jewelry, trinkets = calculate(
        config, arguments.sets or list(config["sets"]), arguments)

    items = [item for pieces in sets.values() for item in pieces]
    factors = {"Werte": ("budget", None), "Itemlevel": ("item_level", None)}
    factors.update({f"Rüstung {kind}": ("armor", ARMOR_SUBCLASS[kind]) for kind in dict.fromkeys(
        item["kind"] for item in items)})
    report = build_report(config, sets, calibrator, factors, originals, weapons, jewelry, trinkets)
    if arguments.check:
        print(report)
        return

    items += [item for pieces, _ in weapons.values() for item in pieces]
    items += [item for pieces in jewelry.values() for item in pieces]
    items += [item for pieces, _ in trinkets["groups"].values() for item in pieces]
    new_spells = [spell for _, group_spells in trinkets["groups"].values() for spell in group_spells]
    templates = [template_row(item) for item in items]
    tier_rows = [{"entry": item["entry"], "set_id": item["set_id"], "slot": item["slot_index"],
                  "tier_level": item["tier"]} for item in items]
    set_rows = [{"set_id": config["sets"][name]["id_index"], "name": name,
                 "class_mask": config["classes"][config["sets"][name]["class"]]["mask"]} for name in sets]
    set_rows += [{"set_id": config["categories"][name]["id_index"], "name": name,
                  "class_mask": category_mask(config, name)} for name in jewelry]
    set_rows += [{"set_id": trinket_groups(config)[name]["id_index"], "name": trinket_name(name),
                  "class_mask": category_mask(config, name)} for name in trinkets["groups"]]
    for row in set_rows:
        row["menu_en"], row["menu_de"] = menu_texts(config, row["name"])
    enchants, npc_tables = calculate_quartermaster(arguments)
    output = os.path.join(TOOLS, "output")
    os.makedirs(output, exist_ok=True)

    dbc = os.path.join(output, "Item.dbc")
    before, after = write_dbc(arguments.base_dbc, dbc, templates)
    patches, spell_dbcs = [], {}
    for locale in ("enUS", "deDE"):
        files = {"Item.dbc": dbc}
        if new_spells:
            # Spell.dbc has texts: each locale gets its own, built on the Spell.dbc of its own client
            spell_dbcs[locale] = os.path.join(output, locale, "Spell.dbc")
            os.makedirs(os.path.dirname(spell_dbcs[locale]), exist_ok=True)
            write_spell_dbc(trinkets["spells"].paths[locale], spell_dbcs[locale], new_spells, locale)
            files["Spell.dbc"] = spell_dbcs[locale]
        patches.append(os.path.join(output, f"patch-{locale}-4.MPQ"))
        write_mpq(files, patches[-1])

    spell_tables = []
    if new_spells:
        with WorldDB(arguments.conf) as db:
            columns, unsigned = spell_dbc_columns(db)
        procs = [{**trinkets["mechanics"]["procs"][spell["trigger"]]["row"], "SpellId": spell["id"]}
                 for spell in new_spells if spell["kind"] == "proc_aura"]
        spell_tables = [("spell_dbc", "ID", [trinkets["range"]],
                         [spell_dbc_row(spell["numbers"], spell["texts"], columns, unsigned) for spell in new_spells]),
                        ("spell_proc", "SpellId", [trinkets["range"]], procs)]
    sql = os.path.join(output, "mod_custom_heirloom_items.sql")
    write_sql(sql, templates, tier_rows, {item["entry"]: item["name_de"] for item in items}, ranges, set_rows,
              enchants, npc_tables, spell_tables, variant_rows(config, sets))
    report_path = os.path.join(output, "bericht.md")
    with open(report_path, "w", encoding="utf-8") as target:
        target.write(report)

    print(f"{len(items)} Items, Item.dbc {before} -> {after} Einträge, {len(new_spells)} Spells, "
          f"{len(enchants)} Verzauberungsrollen, {len(npc_tables[-1][3])} Quartiermeister")
    for path in (sql, dbc, *spell_dbcs.values(), report_path):
        print(path)
    for path in patches:
        print(f"{path} ({os.path.getsize(path) / 2 ** 20:.1f} MiB)")


if __name__ == "__main__":
    main()
