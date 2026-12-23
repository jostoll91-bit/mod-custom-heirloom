"""The heirloom quartermaster: tools/npcs.yaml -> rows for creature_template, npc_text and creature."""

import os
import re

import yaml

NPCS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "npcs.yaml")
SCRIPT = "npc_heirloom_quartermaster"
UNIT_NPC_FLAG_GOSSIP = 1
UNIT_FLAG_NON_ATTACKABLE = 0x2
UNIT_FLAG_IMMUNE_TO_NPC = 0x200
FRIENDLY_TO_ALL = 35
HUMANOID = 7
POSITION_LINE = re.compile(r"^    position: \[.*\]$")


def load_npcs(path=NPCS):
    with open(path, encoding="utf-8") as source:
        return yaml.safe_load(source)


def format_position(position):
    """The position line of a spawn in npcs.yaml, so that export_npcs.py can replace exactly this line."""
    return "    position: [" + ", ".join(f"{value:.2f}" for value in position) + "]"


def validate(npcs):
    npc = npcs["quartermaster"]
    first, last = npc["guid_range"]
    guids = [spawn["guid"] for spawn in npcs["spawns"]]
    if len(set(guids)) != len(guids):
        raise SystemExit("npcs.yaml: guid doppelt vergeben")
    outside = [guid for guid in guids if not first <= guid <= last]
    if outside:
        raise SystemExit(f"npcs.yaml: guid {outside} außerhalb von guid_range")
    for spawn in npcs["spawns"]:
        position = spawn.get("position") or []
        if not isinstance(spawn.get("map"), int) or len(position) != 4 or not all(
                isinstance(value, (int, float)) for value in position):
            raise SystemExit(f"npcs.yaml: Position von guid {spawn['guid']} unvollständig")


def build_npc_rows(npcs):
    """table -> (key column, ranges to delete, rows)."""
    validate(npcs)
    npc = npcs["quartermaster"]
    entry = npc["entry"]
    texts = [(npc["text_id"], npc["greeting_en"], npc["greeting_de"]),
             (npc["variant_text_id"], npc["variant_en"], npc["variant_de"])]
    text_ranges = [(text_id, text_id) for text_id, _, _ in texts]
    template = {
        "entry": entry, "name": npc["name_en"], "subname": "", "gossip_menu_id": 0, "minlevel": 80, "maxlevel": 80,
        "exp": 2, "faction": FRIENDLY_TO_ALL, "npcflag": UNIT_NPC_FLAG_GOSSIP, "unit_class": 1,
        "unit_flags": UNIT_FLAG_NON_ATTACKABLE | UNIT_FLAG_IMMUNE_TO_NPC, "type": HUMANOID, "RegenHealth": 1,
        "ScriptName": SCRIPT, "VerifiedBuild": 0,
    }
    columns = ("position_x", "position_y", "position_z", "orientation")
    spawns = [{"guid": spawn["guid"], "id": entry, "map": spawn["map"], "zoneId": 0, "areaId": 0, "spawnMask": 1,
               "phaseMask": 1, "equipment_id": 0, **dict(zip(columns, spawn["position"])), "spawntimesecs": 300,
               "wander_distance": 0, "MovementType": 0,
               "Comment": f"mod-custom-heirloom: {spawn['place']}, near {spawn['near']}"}
              for spawn in npcs["spawns"]]
    return [
        ("creature_template", "entry", [(entry, entry)], [template]),
        ("creature_template_locale", "entry", [(entry, entry)],
         [{"entry": entry, "locale": "deDE", "Name": npc["name_de"], "Title": "", "VerifiedBuild": 0}]),
        ("creature_template_model", "CreatureID", [(entry, entry)],
         [{"CreatureID": entry, "Idx": 0, "CreatureDisplayID": npc["display_id"], "DisplayScale": 1,
           "Probability": 1, "VerifiedBuild": 0}]),
        ("npc_text", "ID", text_ranges,
         [{"ID": text_id, "text0_0": english, "text0_1": english, "Probability0": 1, "VerifiedBuild": 0}
          for text_id, english, _ in texts]),
        ("npc_text_locale", "ID", text_ranges,
         [{"ID": text_id, "Locale": "deDE", "Text0_0": german, "Text0_1": german} for text_id, _, german in texts]),
        ("creature", "guid", [tuple(npc["guid_range"])], spawns),
    ]


def check_foreign_npcs(db, npcs):
    """Our IDs may only hold what an earlier release of this module wrote."""
    npc = npcs["quartermaster"]
    first, last = npc["guid_range"]
    ours = db.query(f"SELECT entry FROM creature_template WHERE entry = {npc['entry']} AND ScriptName = '{SCRIPT}'")
    checks = [
        (f"SELECT entry FROM creature_template WHERE entry = {npc['entry']} AND ScriptName <> '{SCRIPT}'",
         "creature_template"),
        (f"SELECT guid FROM creature WHERE guid BETWEEN {first} AND {last} AND id <> {npc['entry']}", "creature"),
    ]
    if not ours:
        # Before the first release nothing may use the text either
        checks.append((f"SELECT ID FROM npc_text WHERE ID IN ({npc['text_id']}, {npc['variant_text_id']})", "npc_text"))
    for sql, table in checks:
        if db.query(sql):
            raise SystemExit(f"{table}: Nummer aus npcs.yaml ist schon von etwas anderem belegt")
