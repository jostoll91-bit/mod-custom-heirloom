#!/usr/bin/env python3
"""Builds SQL, client Item.dbc, client patches and a report from sets.yaml.

Reads the world database, never writes to it. All files go to tools/output, release.py releases the SQL.
"""

import argparse
import os

import yaml

from heirloom.calibrate import (ARMOR_SUBCLASS, IDS_PER_SET, IDS_PER_SLOT, ROBE, STAT_TYPE, Calibrator,
                                choose_displays, load_look_items, load_references)
from heirloom.db import WorldDB
from heirloom.output import write_dbc, write_mpq, write_sql
from heirloom.scaling import OriginalHeirlooms
from heirloom.stats import assign_secondaries, build_stats, fixed_stats, norm
from heirloom.weapons import build_weapons, dps_of, load_weapons, read_models, weapon_calibrator

TOOLS = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(TOOLS)
CORE = os.path.dirname(os.path.dirname(MODULE))

ITEM_FLAG_IS_BOUND_TO_ACCOUNT = 0x08000000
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
    return parser.parse_args()


def validate(config, names):
    indexes = [definition.get("id_index") for definition in config["sets"].values()]
    if None in indexes or len(set(indexes)) != len(indexes):
        raise SystemExit("Jedes Set braucht ein eigenes id_index")
    slots = [slot.get("index") for slot in [*config["slots"].values(), *config["weapon_types"].values()]]
    if None in slots or len(set(slots)) != len(slots):
        raise SystemExit("Jeder Slot und jede Waffenart braucht einen eigenen index")
    if not 0 <= min(slots) <= max(slots) < IDS_PER_SET // IDS_PER_SLOT:
        raise SystemExit("Slot-Nummer außerhalb des ID-Bereichs eines Sets")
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


def at_level(entries, level):
    """Last entry whose 'from' is not above the level."""
    return [entry for entry in entries if entry["from"] <= level][-1]


def all_tiers(settings):
    interval = settings["tier_interval"]
    return sorted({settings["min_level"], settings["max_level"],
                   *range(interval, settings["max_level"] + 1, interval)})


def original_kind(config, name):
    """Armor class and main stat type of the original heirlooms that fit a set."""
    definition = config["sets"][name]
    kind = at_level(config["classes"][definition["class"]]["armor"], config["global"]["max_level"])["type"]
    return kind, STAT_TYPE[fixed_stats(definition["weights"])[1]]


def build_set(config, name, calibrator, references, look_items, tiers):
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
        last = starts[i + 1] - 1 if i + 1 < len(starts) else settings["max_level"]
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
        for field in ("budget", "armor", "item_level"):
            # Original heirlooms all have item level 1, so the item level always follows the blue items
            if budget["reference"] == "blue" or field == "item_level":
                points = calibrator.curve(field, slot, subclasses)
            else:
                kind = "cloth" if slot == "back" and field == "armor" else set_kind
                points = calibrator.heirloom_curve(field, slot, kind, main_stat)
            for tier, point in zip(tiers, points):
                curves[field, slot, tier] = point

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


def template_row(item):
    """Only columns whose table default does not fit."""
    weapon = "look" in item
    row = {
        "entry": item["entry"], "class": item["class"] if weapon else 4,
        "subclass": item["subclass"] if weapon else ARMOR_SUBCLASS[item["kind"]], "SoundOverrideSubclass": -1,
        "name": item["name_en"], "displayid": item["display"], "Quality": item["quality"],
        "Flags": ITEM_FLAG_IS_BOUND_TO_ACCOUNT if item["account_bound"] else 0,
        "InventoryType": item["inventory_type"], "AllowableClass": item["class_mask"], "AllowableRace": -1,
        "ItemLevel": item["item_level"], "RequiredLevel": item["tier"],
    }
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
                "Material": MATERIAL[item["kind"]], "sheath": 0, "MaxDurability": 0, "VerifiedBuild": 0})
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
        for start, end in zip(starts, [*(start - 1 for start in starts[1:]), config["global"]["max_level"]]):
            used = next(item["look"].entry for item in pieces if item["tier"] >= start)
            lines += [f"Optik-Vorschläge für Stufe {start}-{end}:", ""]
            lines += table(["Nr.", "Item", "Name", "Level", "Qualität", "DisplayID", "Modell", "genutzt"], [
                [number, f"[{look.entry}](https://www.wowhead.com/wotlk/item={look.entry})", look.name, look.level,
                 {3: "blau", 4: "episch"}.get(look.quality, "NPC/einfach"), look.display, look.model.rsplit(".", 1)[0],
                 "x" if look.entry == used else ""] for number, look in enumerate(candidates[slot, start], 1)])
    return lines


def build_report(config, sets, calibrator, used_factors, originals, weapons):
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
    return "\n".join(lines)


def load_config():
    with open(os.path.join(TOOLS, "sets.yaml"), encoding="utf-8") as source:
        return yaml.safe_load(source)


def check_foreign_items(db, id_range, own):
    """The ID range of a set may only contain items that the generator creates itself."""
    rows = db.query(f"SELECT entry, name FROM item_template WHERE entry BETWEEN {id_range[0]} AND {id_range[1]}")
    foreign = [row for row in rows if own.get(row["entry"]) != row["name"]]
    if foreign:
        raise SystemExit(f"ID-Bereich {id_range} enthält fremde Items: {foreign[:3]}")


def calculate(config, names, arguments):
    """Everything that needs the database: armor and weapons per set, ID ranges and what the report needs."""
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
        weapon_references, looks = load_weapons(db, config, read_models(os.path.join(dbc_dir, "ItemDisplayInfo.dbc")))
        held_calibrator = weapon_calibrator(config, tiers, references, weapon_references, originals)
        sets, weapons, ranges = {}, {}, []
        for name in names:
            sets[name], id_range = build_set(config, name, calibrator, references, look_items, tiers)
            check_items(sets[name], max_stats)
            own = {str(item["entry"]): item["name_en"] for item in sets[name]}
            if config["set_weapons"].get(name):
                weapons[name] = build_weapons(config, name, held_calibrator, originals, looks, tiers,
                                              original_kind(config, name))
                check_items(weapons[name][0], max_stats)
                own.update((str(item["entry"]), item["name_en"]) for item in weapons[name][0])
            ranges.append(id_range)
            check_foreign_items(db, id_range, own)
    return sets, weapons, ranges, calibrator, originals


def main():
    arguments = parse_arguments()
    config = load_config()
    sets, weapons, ranges, calibrator, originals = calculate(
        config, arguments.sets or list(config["sets"]), arguments)

    items = [item for pieces in sets.values() for item in pieces]
    factors = {"Werte": ("budget", None), "Itemlevel": ("item_level", None)}
    factors.update({f"Rüstung {kind}": ("armor", ARMOR_SUBCLASS[kind]) for kind in dict.fromkeys(
        item["kind"] for item in items)})
    report = build_report(config, sets, calibrator, factors, originals, weapons)
    if arguments.check:
        print(report)
        return

    items += [item for pieces, _ in weapons.values() for item in pieces]
    templates = [template_row(item) for item in items]
    tier_rows = [{"entry": item["entry"], "set_id": item["set_id"], "slot": item["slot_index"],
                  "tier_level": item["tier"]} for item in items]
    set_rows = [{"set_id": config["sets"][name]["id_index"], "name": name,
                 "class_mask": config["classes"][config["sets"][name]["class"]]["mask"]} for name in sets]
    output = os.path.join(TOOLS, "output")
    os.makedirs(output, exist_ok=True)

    dbc = os.path.join(output, "Item.dbc")
    before, after = write_dbc(arguments.base_dbc, dbc, templates)
    patches = [os.path.join(output, f"patch-{locale}-4.MPQ") for locale in ("enUS", "deDE")]
    for patch in patches:
        write_mpq(dbc, patch)

    sql = os.path.join(output, "mod_custom_heirloom_items.sql")
    write_sql(sql, templates, tier_rows, {item["entry"]: item["name_de"] for item in items}, ranges, set_rows)
    report_path = os.path.join(output, "bericht.md")
    with open(report_path, "w", encoding="utf-8") as target:
        target.write(report)

    print(f"{len(items)} Items, Item.dbc {before} -> {after} Einträge")
    for path in (sql, dbc, *patches, report_path):
        print(path)


if __name__ == "__main__":
    main()
