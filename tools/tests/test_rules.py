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
    sets, weapons, *_ = calculated()[1]
    return all_items(sets, weapons)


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
    first, slots = config["global"]["item_id_start"], {**config["slots"], **config["weapon_types"]}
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
    """Players own the released items: each ID has to stay with the same set, slot and tier."""
    with open(release.RELEASED, encoding="utf-8") as sql:
        rows = release.parse(sql.read())[0]
    slots = {slot["index"]: name for name, slot in {**config["slots"], **config["weapon_types"]}.items()}
    released = {(int(row["set_id"]), slots[int(row["slot"])], int(row["tier_level"])): int(row["entry"])
                for (table, _), row in rows.items() if table == "mod_custom_heirloom_tier"}
    assert released
    current = ids(items)
    assert {key: current.get(key) for key in released} == released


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
               "HeirloomScripts.cpp": {"Chat.h", "CommandScript.h", "Log.h", "Player.h", "PlayerScript.h",
                                       "WorldScript.h"},
               "mod_custom_heirloom_loader.cpp": set()}
    source = os.path.join(generate.MODULE, "src")
    own = {name for name in os.listdir(source) if name.endswith(".h")} | {"Define.h"}
    for name in os.listdir(source):
        if not name.startswith("HeirloomCore."):
            with open(os.path.join(source, name), encoding="utf-8") as code:
                used = set(re.findall(r'#include "([^"]+)"', code.read()))
            assert used - own <= allowed[name], name
