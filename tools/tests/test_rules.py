"""The rules that every generated item has to follow, whatever sets.yaml says.

python3 -m pytest tools/tests
"""

import os
import re
from collections import defaultdict

import pytest
from common import ARGUMENTS, DBC, DBC_DE, all_items, calculated, generate, read_dbc

import release
from heirloom.calibrate import IDS_PER_SET, IDS_PER_SLOT

RISING = ("armor", "block", "dmg_min1", "dmg_max1")


@pytest.fixture(scope="module")
def config():
    return calculated()[0]


@pytest.fixture(scope="module")
def items():
    sets, weapons, *_, jewelry, trinkets = calculated()[1]
    return all_items(sets, weapons, jewelry, trinkets)


def stats_of(row):
    return {row[f"stat_type{i}"]: row[f"stat_value{i}"] for i in range(1, 11) if row[f"stat_value{i}"]}


def ids(items):
    return {(item["set_id"], item["slot"], item["tier"]): item["entry"] for item in items}


def test_no_falling_values(items):
    """Compares the rows that go into item_template, not the numbers in the generator."""
    chains = defaultdict(list)
    for item in items:
        chains[item["set_id"], item["slot"]].append((item["tier"], generate.template_row(item)))
    for chain, tiers in chains.items():
        tiers.sort(key=lambda entry: entry[0])
        for (_, low), (tier, high) in zip(tiers, tiers[1:]):
            for stat, value in stats_of(low).items():
                assert stats_of(high).get(stat, 0) >= value, (chain, tier, stat)
            for column in RISING:
                assert high.get(column, 0) >= low.get(column, 0), (chain, tier, column)


def test_ids_follow_the_scheme(config, items):
    first = config["global"]["item_id_start"]
    slots = {**config["slots"], **config["weapon_types"], **config["jewelry_slots"], **config["trinket_slots"]}
    tiers = generate.all_tiers(config["global"])
    for item in items:
        assert item["entry"] == (first + item["set_id"] * IDS_PER_SET + slots[item["slot"]]["index"] * IDS_PER_SLOT
                                 + tiers.index(item["tier"]))


def test_same_yaml_gives_same_ids(items):
    """Loads and calculates again, with the sets, slots and weapon types of the YAML in reverse order."""
    config = generate.load_config()
    for key in ("sets", "slots", "weapon_types"):
        config[key] = dict(reversed(config[key].items()))
    names = ["warrior_tank", "deathknight_dps", "priest_heal"]
    sets, weapons, *_ = generate.calculate(config, names, ARGUMENTS)
    again = ids(all_items(sets, weapons))
    numbers = {config["sets"][name]["id_index"] for name in names}
    assert again == {key: entry for key, entry in ids(items).items() if key[0] in numbers}


def test_released_ids_stay(config, items):
    """Players own the released items: each ID has to stay, with the same set, slot and tier index.

    The level of a tier may change (global.tiers), its index in the list is part of the ID and may not."""
    with open(release.RELEASED, encoding="utf-8") as sql:
        rows = release.parse(sql.read())[0]
    released = {int(row["entry"]): (int(row["set_id"]), int(row["slot"]))
                for (table, _), row in rows.items() if table == "mod_custom_heirloom_tier"}
    assert released
    current = {item["entry"]: (item["set_id"], item["slot_index"]) for item in items}
    assert {entry: current.get(entry) for entry in released} == released


def test_no_id_collisions(items):
    entries = [item["entry"] for item in items]
    assert len(set(entries)) == len(entries)
    assert not set(entries) & {row[0] for row in read_dbc("Item.dbc")}


def test_foreign_items_in_the_id_range_stop_the_generator():
    class Database:
        @staticmethod
        def query(_):
            return [{"entry": "950000", "name": "Helm"}, {"entry": "950001", "name": "Foreign"}]

    generate.check_foreign_items(Database, (950000, 950999), {"950000": "Helm", "950001": "Foreign"})
    with pytest.raises(SystemExit):
        generate.check_foreign_items(Database, (950000, 950999), {"950000": "Helm"})


def test_duplicate_numbers_in_the_yaml_stop_the_generator():
    for section, key in (("sets", "id_index"), ("slots", "index")):
        config = generate.load_config()
        first, second = list(config[section].values())[:2]
        second[key] = first[key]
        with pytest.raises(SystemExit):
            generate.validate(config, [])


@pytest.mark.parametrize("tiers", [list(range(1, 22)), [1, 5, 5, 10], [1, 10, 5], [0, 5], [1, 81], [], [1, 5.5]])
def test_wrong_tier_lists_stop_the_generator(tiers):
    with pytest.raises(SystemExit):
        generate.all_tiers({"tiers": tiers})


def test_tier_list(config):
    """At most 20 tiers, strictly rising: the index of a tier is part of the item ID."""
    tiers = generate.all_tiers(config["global"])
    assert 1 <= len(tiers) <= IDS_PER_SLOT
    assert all(low < high for low, high in zip(tiers, tiers[1:]))
    assert tiers[0] == 1 and tiers[-1] == 80
    assert all(config["classes"][definition["class"]]["start_level"] in tiers
               for definition in config["sets"].values())


def test_everything_fits_into_the_id_range(config, items):
    """Sets, categories and the numbers reserved for later phases, all between item_id_start and 999999."""
    groups = [*config["sets"].values(), *config["categories"].values(), *config["trinkets"]["groups"].values()]
    numbers = [group["id_index"] for group in groups] + config.get("reserved", {}).get("id_index", [])
    assert len(set(numbers)) == len(numbers)
    assert config["global"]["item_id_start"] + (max(numbers) + 1) * IDS_PER_SET - 1 <= 999999
    slots = [slot["index"] for slot in [*config["slots"].values(), *config["weapon_types"].values(),
                                        *config["jewelry_slots"].values(), *config["trinket_slots"].values()]
             ] + config.get("reserved", {}).get("index", [])
    assert len(set(slots)) == len(slots) and max(slots) < IDS_PER_SET // IDS_PER_SLOT
    assert all(config["global"]["item_id_start"] <= item["entry"] <= 999999 for item in items)


def test_max_stats_per_item(config, items):
    for item in items:
        assert 1 <= len(stats_of(generate.template_row(item))) <= config["budget"]["max_stats_per_item"], item["entry"]


@pytest.mark.parametrize("directory", [DBC, DBC_DE], ids=["enUS", "deDE"])
def test_displays_exist_in_the_client(items, directory):
    known = {row[0] for row in read_dbc("ItemDisplayInfo.dbc", directory)}
    used = {generate.template_row(item)["displayid"] for item in items}
    assert used and not used - known


def test_core_is_only_called_from_heirloom_core():
    """Keeps the C++ encapsulation: other files may use the hooks, commands, config and log, nothing else."""
    allowed = {"HeirloomMgr.h": set(), "HeirloomMgr.cpp": {"Config.h", "Log.h", "StringFormat.h", "Timer.h"},
               "HeirloomScripts.cpp": {"Chat.h", "CommandScript.h", "CreatureScript.h", "Log.h", "Player.h",
                                       "PlayerScript.h", "WorldScript.h"},
               "mod_custom_heirloom_loader.cpp": set()}
    source = os.path.join(generate.MODULE, "src")
    own = {name for name in os.listdir(source) if name.endswith(".h")} | {"Define.h", "Optional.h"}
    for name in os.listdir(source):
        if not name.startswith("HeirloomCore."):
            with open(os.path.join(source, name), encoding="utf-8") as code:
                used = set(re.findall(r'#include "([^"]+)"', code.read()))
            assert used - own <= allowed[name], name
