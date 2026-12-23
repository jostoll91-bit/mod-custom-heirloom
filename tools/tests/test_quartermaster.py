"""Phase B: enchantment scrolls (tools/enchants.yaml), the quartermaster NPC (tools/npcs.yaml) and its menu."""

import copy
import os
import re
from functools import cache

import pytest
from common import ARGUMENTS, generate

import export_npcs
from heirloom import npcs as npc_module
from heirloom.enchants import GROUPS

SOURCE = os.path.join(generate.MODULE, "src")
EXCLUDED = re.compile(r"Herbalism|Mining|Skinning|Fishing|Mount Speed|slay|Slayer|"
                      r"^\+\d+ (Fire|Frost|Nature|Shadow|Arcane) Resistance$", re.I)


@cache
def quartermaster():
    return generate.calculate_quartermaster(ARGUMENTS)


def source(name):
    with open(os.path.join(SOURCE, name), encoding="utf-8") as code:
        return code.read()


def value_of(text):
    """'+15 Agility' -> ('Agility', 15), 'Crusader' -> ('Crusader', 0)."""
    match = re.match(r"^\+?(\d+)%?\s+(.*)$", text) or re.match(r"^(.*)\((\d+)\)$", text)
    if not match:
        return text, 0
    number, name = (match.group(1), match.group(2)) if text[0] in "+0123456789" else (match.group(2), match.group(1))
    return name.strip(), int(number)


def test_selection_follows_the_rules():
    enchants, _ = quartermaster()
    assert len(enchants) == 50
    assert not [row["text_en"] for row in enchants if EXCLUDED.search(row["text_en"])]
    seen = {}
    for row in enchants:
        key = row["group_id"], value_of(row["text_en"])[0]
        assert key not in seen, f"{row['text_en']} doppelt im Slot {row['group_en']}"
        seen[key] = row
    groups = {row["group_en"] for row in enchants}
    assert len(groups) == len(GROUPS)
    assert all(row["text_de"] and row["text_en"] for row in enchants)


def test_weapon_effects_and_level_75():
    enchants, _ = quartermaster()
    texts = {row["text_en"]: row for row in enchants}
    for name in ("Crusader", "Fiery Weapon", "Icy Weapon", "Lifestealing", "Unholy Weapon", "Minor Speed Increase",
                 "+2% Threat", "2% Reduced Threat", "+5 All Resistances"):
        assert name in texts
    assert {texts["Blade Ward"]["min_level"], texts["Blood Draining"]["min_level"]} == {75}
    assert [row["text_en"] for row in enchants if row["min_level"]] == ["Blade Ward", "Blood Draining"]


@pytest.mark.parametrize("group, spell, message", [
    ("wrists", 13882, "passt nicht zum Slot"),          # cloak agility
    ("weapon", 44633, "BaseLevel"),                     # Exceptional Agility, WotLK
    ("cloak", 7418, "passt nicht zum Slot"),            # bracer health
    ("feet", 1, "keine Verzauberung"),
])
def test_wrong_selection_stops_the_generator(group, spell, message):
    selection = {"groups": {group: {"name_en": "x", "name_de": "x", "spells": [spell]}}}
    with pytest.raises(SystemExit, match=message):
        generate.calculate_quartermaster(ARGUMENTS, selection=selection)


def test_unknown_group_stops_the_generator():
    selection = {"groups": {"head": {"name_en": "x", "name_de": "x", "spells": [13882]}}}
    with pytest.raises(SystemExit, match="unbekannte Slots"):
        generate.calculate_quartermaster(ARGUMENTS, selection=selection)


def test_eleven_quartermasters():
    _, tables = quartermaster()
    tables = {table: rows for table, _, _, rows in tables}
    spawns = tables["creature"]
    assert len(spawns) == 11
    assert len({row["guid"] for row in spawns}) == 11
    assert sorted(row["map"] for row in spawns) == [0, 0, 0, 0, 1, 1, 1, 530, 530, 530, 571]
    template = tables["creature_template"][0]
    assert template["ScriptName"] == npc_module.SCRIPT and template["npcflag"] == npc_module.UNIT_NPC_FLAG_GOSSIP
    assert tables["creature_template_locale"][0]["Name"] == "Erbstück-Quartiermeister"


def test_cpp_matches_npcs_yaml():
    npcs = npc_module.load_npcs()
    header = source("HeirloomMgr.h")
    assert re.search(rf"QUARTERMASTER_TEXT = {npcs['quartermaster']['text_id']};", header)
    assert re.search(rf"VARIANT_TEXT = {npcs['quartermaster']['variant_text_id']};", header)
    assert f'CreatureScript("{npc_module.SCRIPT}")' in source("HeirloomScripts.cpp")
    # Scrolls of one page plus previous, next and back have to fit into the 32 options of a menu
    per_page = int(re.search(r"SCROLLS_PER_PAGE = (\d+);", header).group(1))
    assert per_page + 3 <= 32


def test_variants_of_the_hunter():
    """Bow, rifle or crossbow, the bow without a choice. No other set has variants."""
    config = generate.load_config()
    rows = generate.variant_rows(config, config["sets"])
    hunter = config["sets"]["hunter"]["id_index"]
    assert [(row["set_id"], row["position"], row["slot"], row["name"]) for row in rows] == [
        (hunter, 0, 21, "bow"), (hunter, 1, 30, "gun"), (hunter, 2, 31, "crossbow")]
    assert [row["menu_de"] for row in rows] == ["Bogen", "Gewehr", "Armbrust"]
    assert len({row["id"] for row in rows}) == len(rows)
    # The menu packs set id and index of the variant into one number
    factor = int(re.search(r"VARIANT_FACTOR = (\d+);", source("HeirloomMgr.h")).group(1))
    assert all(row["position"] < factor for row in rows)


@pytest.mark.parametrize("variants", [["bow"], ["bow", "bow"], ["bow", "wand"]])
def test_wrong_variants_stop_the_generator(variants):
    config = generate.load_config()
    config["set_weapons"]["hunter"]["variants"] = variants
    with pytest.raises(SystemExit, match="variants"):
        generate.validate(config, ["hunter"])


def test_question_for_the_variant():
    _, tables = quartermaster()
    tables = {table: rows for table, _, _, rows in tables}
    assert [row["ID"] for row in tables["npc_text"]] == [950000, 950001]
    assert [row["ID"] for row in tables["npc_text_locale"]] == [950000, 950001]
    assert all("$N" in row["Text0_0"] for row in tables["npc_text_locale"])


def test_wrong_npcs_yaml_is_refused():
    npcs = npc_module.load_npcs()
    broken = copy.deepcopy(npcs)
    broken["spawns"][1]["guid"] = broken["spawns"][0]["guid"]
    with pytest.raises(SystemExit, match="doppelt"):
        npc_module.build_npc_rows(broken)
    broken = copy.deepcopy(npcs)
    broken["spawns"][0]["guid"] = npcs["quartermaster"]["guid_range"][1] + 1
    with pytest.raises(SystemExit, match="außerhalb"):
        npc_module.build_npc_rows(broken)


def test_menu_texts_of_every_set_and_category():
    config = generate.load_config()
    assert generate.menu_texts(config, "warrior_tank") == ("Tank: armor and weapons of the Bulwark",
                                                          "Tank: Rüstung und Waffen des Bollwerks")
    assert generate.menu_texts(config, "str_dps") == ("Strength, damage: neck and rings of the Vanguard",
                                                     "Stärke, Schaden: Hals und Ringe der Vorhut")
    for name in generate.groups_by_name(config):
        assert all(len(text) <= 150 for text in generate.menu_texts(config, name))


def test_export_rewrites_only_moved_positions():
    npcs = npc_module.load_npcs()
    with open(npc_module.NPCS, encoding="utf-8") as text:
        original = text.read()
    first, second = npcs["spawns"][:2]
    positions = {spawn["guid"]: (spawn["map"], list(spawn["position"])) for spawn in npcs["spawns"]}
    positions[first["guid"]] = (first["map"], [1.5, 2.25, 3.0, 0.5])
    positions[second["guid"]] = (second["map"], [value + 0.01 for value in second["position"]])  # within tolerance
    positions[999999] = (0, [0, 0, 0, 0])
    moved, problems = export_npcs.changes(npcs, positions)
    assert [guid for guid, _, _ in moved] == [first["guid"]]
    assert len(problems) == 1 and "999999" in problems[0]
    rewritten = export_npcs.rewrite(original, moved)
    changed = [(old, new) for old, new in zip(original.split("\n"), rewritten.split("\n")) if old != new]
    assert changed == [(npc_module.format_position(first["position"]), "    position: [1.50, 2.25, 3.00, 0.50]")]


def test_marks_in_the_enchantment_list_match_the_selection():
    with open(os.path.join(generate.MODULE, "docs/VERZAUBERUNGEN.md"), encoding="utf-8") as text:
        rows = [line.split("|") for line in text.read().split("\n") if re.match(r"^\| (\*\*ja\*\*)? +\| ", line)]
    marked = {int(row[4]) for row in rows if "ja" in row[1]}
    selection = generate.load_enchants()
    assert marked == {spell for group in selection["groups"].values() for spell in group["spells"]}
