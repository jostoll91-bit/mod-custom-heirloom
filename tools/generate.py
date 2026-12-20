#!/usr/bin/env python3
"""Builds SQL, client Item.dbc, client patches and a report from sets.yaml.

Reads the world database, never writes to it. The worldserver imports the SQL at its next start.
"""

import argparse
import os

import yaml

from heirloom.calibrate import (ARMOR_SUBCLASS, STAT_TYPE, Calibrator, choose_displays, distribute,
                                load_references)
from heirloom.db import WorldDB
from heirloom.output import write_dbc, write_mpq, write_sql

TOOLS = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(TOOLS)
CORE = os.path.dirname(os.path.dirname(MODULE))

IDS_PER_SET = 1000
IDS_PER_SLOT = 20
ITEM_FLAG_IS_BOUND_TO_ACCOUNT = 0x08000000
BIND_WHEN_PICKED_UP = 1
MATERIAL = {"cloth": 7, "leather": 8, "mail": 5, "plate": 6}


def parse_arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", action="append", dest="sets",
                        help="Set-Name, mehrfach möglich (Standard: prototype_set)")
    parser.add_argument("--check", action="store_true",
                        help="nur rechnen und Bericht ausgeben, keine Dateien schreiben")
    parser.add_argument("--conf", default=os.path.join(CORE, "env/dist/etc/worldserver.conf"))
    parser.add_argument("--base-dbc", default="/root/client-enUS/DBFilesClient/Item.dbc")
    return parser.parse_args()


def validate(config, names):
    indexes = [definition.get("id_index") for definition in config["sets"].values()]
    if None in indexes or len(set(indexes)) != len(indexes):
        raise SystemExit("Jedes Set braucht ein eigenes id_index")
    if len(config["slots"]) * IDS_PER_SLOT > IDS_PER_SET:
        raise SystemExit("Zu viele Slots für den ID-Bereich eines Sets")
    for name in names:
        if name not in config["sets"]:
            raise SystemExit(f"Unbekanntes Set: {name}")
        definition = config["sets"][name]
        unknown = set(definition["weights"]) - set(STAT_TYPE)
        if unknown:
            raise SystemExit(f"{name}: unbekannte Werte {sorted(unknown)}")
        if len(definition["weights"]) > 10:
            raise SystemExit(f"{name}: ein Item kann höchstens 10 Werte haben")


def at_level(entries, level):
    """Last entry whose 'from' is not above the level."""
    return [entry for entry in entries if entry["from"] <= level][-1]


def all_tiers(settings):
    interval = settings["tier_interval"]
    return sorted({settings["min_level"], settings["max_level"],
                   *range(interval, settings["max_level"] + 1, interval)})


def build_set(config, name, calibrator, references, tiers):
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
            looks[look["from"]] = {slot: (look["display"][slot], None) for slot in config["slots"]}
        else:
            chosen = choose_displays(references, config["slots"], ARMOR_SUBCLASS[armor_class[max(
                tier for tier in tiers if tier <= last)]], look["from"], last, budget["reference_quality"])
            looks[look["from"]] = {slot: (ref.display, ref.entry) for slot, ref in chosen.items()}

    items = []
    for slot_index, (slot, slot_definition) in enumerate(config["slots"].items()):
        classes = {tier: "cloth" if slot == "back" else armor_class[tier] for tier in tiers}
        subclasses = {tier: ARMOR_SUBCLASS[classes[tier]] for tier in tiers}
        stats = calibrator.curve("budget", slot, subclasses)
        armor = calibrator.curve("armor", slot, subclasses)
        level = calibrator.curve("item_level", slot, subclasses)

        for tier_index, tier in enumerate(tiers):
            if tier < player_class["start_level"]:
                continue
            kind = classes[tier]
            names_en, names_de = (config[key]["back"] if slot == "back" else config[key][kind][slot]
                                  for key in ("slot_names_en", "slot_names_de"))
            display, display_source = looks[at_level(definition["looks"], tier)["from"]][slot]
            items.append({
                "entry": first_id + slot_index * IDS_PER_SLOT + tier_index, "set_id": definition["id_index"],
                "slot": slot, "slot_index": slot_index, "tier": tier, "kind": kind,
                "name_en": f"{names_en} {definition['name_en']}", "name_de": f"{names_de} {definition['name_de']}",
                "display": display, "display_source": display_source, "class_mask": player_class["mask"],
                "inventory_type": slot_definition["inventory_type"], "quality": settings["quality"],
                "account_bound": settings["account_bound"],
                "item_level": max(1, round(level[tier_index].value)),
                "armor": max(1, round(armor[tier_index].value * factor)),
                "stats": distribute(stats[tier_index].value * factor, definition["weights"], budget["stat_costs"],
                                    tier, budget["stat_min_level"]),
                "budget": stats[tier_index].value * factor,
                "sources": (stats[tier_index], armor[tier_index], level[tier_index]),
            })
    return items, (first_id, first_id + IDS_PER_SET - 1)


def template_row(item):
    """Only columns whose table default does not fit."""
    row = {
        "entry": item["entry"], "class": 4, "subclass": ARMOR_SUBCLASS[item["kind"]], "SoundOverrideSubclass": -1,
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
    row.update({"armor": item["armor"], "delay": 0, "bonding": BIND_WHEN_PICKED_UP,
                "Material": MATERIAL[item["kind"]], "sheath": 0, "MaxDurability": 0, "VerifiedBuild": 0})
    return row


def build_report(sets, calibrator, used_factors):
    lines = [
        "# Generator-Bericht", "",
        "Quellen (Werte / Rüstung / Itemlevel), in Klammern die Zahl der Referenz-Items:", "",
        "- `blau`: Median blauer Items, gleicher Slot und gleiche Rüstungsklasse",
        "- `blau/alle`: wie oben, aber über alle Rüstungsklassen (nur Werte und Itemlevel)",
        "- `grün`: Median grüner Items x gemessener Faktor blau/grün",
        "- `andere Slots`: keine Items so niedriger Stufe für diesen Slot; aus anderen Slots derselben Stufe, "
        "skaliert mit dem Verhältnis der Slots (in Klammern die Zahl der Slots)",
        "- `interpoliert`: aus den Nachbarstufen berechnet",
        "- `*`: geglättet, damit die Kurve nie fällt", "",
        "Faktoren blau/grün: " + ", ".join(
            f"{label} {calibrator.green_factor(*key).value:.2f} ({calibrator.green_factor(*key).count} Vergleiche)"
            for label, key in used_factors.items()), "",
    ]

    def source(point):
        return f"{point.source} ({point.count})" if point.count else point.source

    for name, items in sets.items():
        lines += [f"## {name}: {len(items)} Items, ID {items[0]['entry']} bis {items[-1]['entry']}", ""]
        for slot in dict.fromkeys(item["slot"] for item in items):
            pieces = [item for item in items if item["slot"] == slot]
            displays = dict.fromkeys((item["display"], item["display_source"], item["kind"]) for item in pieces)
            lines += [f"### {slot}", "", "Namen: " + ", ".join(dict.fromkeys(
                f"{item['name_en']} / {item['name_de']}" for item in pieces)), "",
                "DisplayIDs: " + ", ".join(f"{display} ({kind}, " + (f"von Item {entry})" if entry else "aus YAML)")
                                            for display, entry, kind in displays), "",
                "| ID | Stufe | Art | Itemlevel | Rüstung | Werte | Quellen |", "|---|---|---|---|---|---|---|"]
            for item in pieces:
                stats = ", ".join(f"{stat} {value}" for stat, value in item["stats"].items())
                lines.append(f"| {item['entry']} | {item['tier']} | {item['kind']} | {item['item_level']} | "
                             f"{item['armor']} | {stats} | {' / '.join(map(source, item['sources']))} |")
            lines.append("")

        drops = []
        for low, high in zip(items, items[1:]):
            if low["slot"] == high["slot"]:
                drops += [f"- {low['slot']} {low['tier']} -> {high['tier']}: {stat} {value} -> "
                          f"{high['stats'].get(stat, 0)}"
                          for stat, value in low["stats"].items() if high["stats"].get(stat, 0) < value]
        lines += ["### Einzelwerte, die beim Aufstieg sinken", "", *(drops or ["- keine"]), ""]
    return "\n".join(lines)


def main():
    arguments = parse_arguments()
    with open(os.path.join(TOOLS, "sets.yaml"), encoding="utf-8") as source:
        config = yaml.safe_load(source)
    names = arguments.sets or [config["prototype_set"]]
    validate(config, names)
    tiers = all_tiers(config["global"])
    if len(tiers) > IDS_PER_SLOT:
        raise SystemExit("Zu viele Stufen für den ID-Bereich eines Slots")

    with WorldDB(arguments.conf) as db:
        references = load_references(db, config)
        calibrator = Calibrator(references, config, tiers)
        sets, ranges = {}, []
        for name in names:
            sets[name], id_range = build_set(config, name, calibrator, references, tiers)
            ranges.append(id_range)
            foreign = db.query(f"SELECT entry, name FROM item_template WHERE entry BETWEEN {id_range[0]} AND "
                               f"{id_range[1]}")
            own = {str(item["entry"]): item["name_en"] for item in sets[name]}
            foreign = [row for row in foreign if own.get(row["entry"]) != row["name"]]
            if foreign:
                raise SystemExit(f"ID-Bereich {id_range} enthält fremde Items: {foreign[:3]}")

    items = [item for pieces in sets.values() for item in pieces]
    factors = {"Werte": ("budget", None), "Itemlevel": ("item_level", None)}
    factors.update({f"Rüstung {kind}": ("armor", ARMOR_SUBCLASS[kind]) for kind in dict.fromkeys(
        item["kind"] for item in items)})
    report = build_report(sets, calibrator, factors)
    if arguments.check:
        print(report)
        return

    templates = [template_row(item) for item in items]
    tier_rows = [{"entry": item["entry"], "set_id": item["set_id"], "slot": item["slot_index"],
                  "tier_level": item["tier"]} for item in items]
    output = os.path.join(TOOLS, "output")
    os.makedirs(output, exist_ok=True)

    dbc = os.path.join(output, "Item.dbc")
    before, after = write_dbc(arguments.base_dbc, dbc, templates)
    patches = [os.path.join(output, f"patch-{locale}-4.MPQ") for locale in ("enUS", "deDE")]
    for patch in patches:
        write_mpq(dbc, patch)

    sql = os.path.join(MODULE, "data/sql/db-world/mod_custom_heirloom_items.sql")
    write_sql(sql, templates, tier_rows, {item["entry"]: item["name_de"] for item in items}, ranges)
    report_path = os.path.join(output, "bericht.md")
    with open(report_path, "w", encoding="utf-8") as target:
        target.write(report)

    print(f"{len(items)} Items, Item.dbc {before} -> {after} Einträge")
    for path in (sql, dbc, *patches, report_path):
        print(path)


if __name__ == "__main__":
    main()
