#!/usr/bin/env python3
"""Checks the generated items of every set. Reads the world database and the DBCs, writes nothing to the module.

python3 tools/tests/test_generator.py
"""

import copy
import os
import struct
import sys
import tempfile
import unittest
from argparse import Namespace
from unittest import mock

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)

import generate  # noqa: E402
import release  # noqa: E402
from heirloom.calibrate import STAT_COLUMNS, make_reference  # noqa: E402
from heirloom.db import WorldDB  # noqa: E402
from heirloom.output import write_sql  # noqa: E402
from heirloom.stats import norm  # noqa: E402
from heirloom.weapons import dps_of  # noqa: E402

DBC = "/root/client-enUS/DBFilesClient"
ARGUMENTS = Namespace(conf=os.path.join(generate.CORE, "env/dist/etc/worldserver.conf"), base_dbc=f"{DBC}/Item.dbc")
ARMOR_INDEX = {"head": 0, "shoulders": 1, "chest": 2, "waist": 3, "legs": 4, "feet": 5, "wrists": 6, "hands": 7,
               "back": 8}
ITEM_FLAG_UNIQUE_EQUIPPED = 0x80000
SPELL_EFFECT_PROFICIENCY = 60
# ItemTemplate::GetSkill
WEAPON_SKILL = {0: 44, 1: 172, 2: 45, 4: 54, 5: 160, 6: 229, 7: 43, 8: 55, 10: 136, 15: 173, 19: 228}
SHIELD_SKILL = 433


def sql_rows(items):
    """Rows of the SQL that the generator writes for the items, read back like release.py does."""
    with tempfile.TemporaryDirectory() as work:
        path = os.path.join(work, "items.sql")
        write_sql(path, [generate.template_row(item) for item in items],
                  [{"entry": item["entry"], "set_id": item["set_id"], "slot": item["slot_index"],
                    "tier_level": item["tier"]} for item in items],
                  {item["entry"]: item["name_de"] for item in items}, [(950000, 999999)])
        with open(path, encoding="utf-8") as sql:
            return release.parse(sql.read())[0]


def read_dbc(name):
    with open(os.path.join(DBC, name), "rb") as dbc:
        data = dbc.read()
    _, records, fields, size, _ = struct.unpack_from("<4s4I", data)
    return [struct.unpack_from(f"<{fields}I", data, 20 + i * size) for i in range(records)]


class GeneratorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = generate.load_config()
        cls.names = list(cls.config["sets"])
        cls.sets, cls.weapons, _, _, cls.originals = generate.calculate(cls.config, cls.names, ARGUMENTS)

    def all_weapons(self):
        return [item for items, _ in self.weapons.values() for item in items]

    def test_armor_does_not_depend_on_weapons(self):
        config = copy.deepcopy(self.config)
        config["set_weapons"] = {}
        # Released weapons are already in the database and would count as foreign items here
        with mock.patch.object(generate, "check_foreign_items"):
            sets, weapons, *_ = generate.calculate(config, self.names, ARGUMENTS)
        self.assertEqual(weapons, {})
        self.assertEqual(sets, self.sets)

    def test_armor_matches_released_sql(self):
        """Fails after an intended change of the armor, until that is released."""
        with open(release.RELEASED, encoding="utf-8") as sql:
            released = release.parse(sql.read())[0]
        first = 950000
        armor = {key: row for key, row in released.items() if int(key[1]) < first + 9 * 20}
        self.assertEqual(len(armor), 4 * 153)
        name = self.config["prototype_set"]
        rows = sql_rows(self.sets[name] + self.weapons[name][0])
        self.assertEqual({key: row for key, row in rows.items() if int(key[1]) < first + 9 * 20}, armor)

    def test_fixed_ids(self):
        self.assertEqual({name: slot["index"] for name, slot in self.config["slots"].items()}, ARMOR_INDEX)
        types = self.config["weapon_types"]
        self.assertEqual([types["sword_1h"]["index"], types["shield"]["index"]], [9, 10])
        tank = self.weapons["warrior_tank"][0]
        self.assertEqual([item["entry"] for item in tank], [*range(950180, 950197), *range(950200, 950217)])
        entries = [item["entry"] for items in self.sets.values() for item in items]
        entries += [item["entry"] for item in self.all_weapons()]
        self.assertEqual(len(set(entries)), len(entries))

    def test_weapon_kind_is_the_same_on_all_tiers(self):
        kinds = {}
        for item in self.all_weapons():
            row = generate.template_row(item)
            kinds.setdefault((item["set_id"], item["slot"]), set()).add(tuple(row[column] for column in (
                "class", "subclass", "InventoryType", "delay", "sheath", "dmg_type1", "ammo_type", "name")))
        self.assertTrue(all(len(kind) == 1 for kind in kinds.values()), kinds)

    def test_damage_matches_original_heirlooms(self):
        for item in self.all_weapons():
            if item["original"]:
                dps = self.config["weapon_types"][item["slot"]].get("dps")
                expected = self.originals.weapon_at(item["original"], item["tier"], dps).dps
                # Damage is rounded to whole numbers
                self.assertAlmostEqual(dps_of(item), expected, delta=0.5001 / (item["delay"] / 1000), msg=item["entry"])
                self.assertLess(item["dmg_min"], item["dmg_max"])

    def test_shields(self):
        shields = [item for item in self.all_weapons() if item["slot"] == "shield"]
        self.assertTrue(shields)
        for item in shields:
            self.assertTrue(item["armor"] > 0 and item["block"] > 0 and item["dmg_max"] == 0, item["entry"])

    def test_tank_shield_follows_original_chest(self):
        """No step is larger than that of the original chest, apart from rounding to whole numbers.

        Armor only from the change to plate on, below it follows blue shields."""
        chest = self.originals.for_slot("chest", *generate.original_kind(self.config, "warrior_tank"))
        costs, exponent = self.config["budget"]["stat_costs"], self.config["budget"]["stat_exponent"]
        shields = [item for item in self.weapons["warrior_tank"][0] if item["slot"] == "shield"]
        for low, high in zip(shields, shields[1:]):
            (low_armor, low_stats), (high_armor, high_stats) = (
                self.originals.at(chest, item["tier"]) for item in (low, high))
            budget_step = norm(generate.points_of(high_stats, costs), exponent) / norm(
                generate.points_of(low_stats, costs), exponent)
            steps = [("block", budget_step)] + ([("armor", high_armor / low_armor)] if low["tier"] >= 40 else [])
            for field, step in steps:
                self.assertLessEqual(high[field] - 0.5, (low[field] + 0.5) * step, (field, high["tier"]))
            if low["budget"] > 1:
                self.assertLessEqual(high["budget"] / low["budget"], budget_step + 1e-9, high["tier"])

    def test_shields_do_not_jump_with_the_armor_class(self):
        """Holds for every set with a shield: they all change their armor class at 40."""
        sets = [name for name in self.weapons if "shield" in self.config["set_weapons"][name]["types"]]
        self.assertEqual(len(sets), 5)
        for name in sets:
            shields = {item["tier"]: item for item in self.weapons[name][0] if item["slot"] == "shield"}
            for tier in range(10, 41, 5):
                self.assertAlmostEqual(shields[tier]["armor"] / shields[tier]["blue_armor"], 1, delta=0.05,
                                       msg=(name, tier))
            self.assertLessEqual(shields[40]["armor"] / shields[35]["armor"],
                                 shields[40]["blue_armor"] / shields[35]["blue_armor"], name)

    def test_tank_shield_is_below_blue_shields_of_item_level_200(self):
        with WorldDB(ARGUMENTS.conf) as db:
            blue = [{key: int(value) for key, value in row.items()} for row in db.query(
                "SELECT entry, Quality, subclass, RequiredLevel, ItemLevel, armor, block, displayid, itemset, "
                f"RandomProperty, RandomSuffix, spellid_1, ROUND(ArmorDamageModifier) AS bonus_armor, {STAT_COLUMNS} "
                "FROM item_template WHERE class = 4 AND subclass = 6 AND Quality = 3 AND ItemLevel = 200")]
        item = next(item for item in self.weapons["warrior_tank"][0]
                    if item["slot"] == "shield" and item["tier"] == 80)
        budgets = [make_reference(row, "shield", self.config["budget"]).budget for row in blue]
        budgets = [budget for budget in budgets if budget]
        self.assertTrue(budgets)
        self.assertLess(item["armor"], min(row["armor"] for row in blue))
        self.assertLess(item["block"], min(row["block"] for row in blue))
        self.assertLess(norm(generate.points_of(item["stats"], self.config["budget"]["stat_costs"]),
                             self.config["budget"]["stat_exponent"]), min(budgets))

    def test_two_of_the_same_weapon(self):
        for item in self.all_weapons():
            if item["slot"] in ("sword_1h", "axe_1h", "mace_1h", "dagger"):
                row = generate.template_row(item)
                self.assertEqual(row["InventoryType"], 13)
                self.assertFalse(row["Flags"] & ITEM_FLAG_UNIQUE_EQUIPPED)
                self.assertNotIn("maxcount", row)

    def test_looks(self):
        for name, (_, candidates) in self.weapons.items():
            for (weapon, start), looks in candidates.items():
                self.assertEqual(len(looks), 5, (name, weapon, start))
                self.assertEqual(len({look.display for look in looks}), 5)
                if not self.config["set_weapons"][name].get("candidates", {}).get(start, {}).get(weapon):
                    named = {choice.get(weapon) for choice in
                             self.config["set_weapons"][name].get("items", {}).values()}
                    self.assertTrue(all(look.level >= start and (look.quality in (3, 4) or look.entry in named)
                                        for look in looks), (name, weapon, start))

    def test_tank_armor_looks(self):
        """Every look range shows its own original items, and looks never change the values."""
        items = self.sets["warrior_tank"]
        looks = self.config["sets"]["warrior_tank"]["looks"]
        for look in looks:
            for item in items:
                if generate.at_level(looks, item["tier"]) is look and item["slot"] in look.get("items", {}):
                    self.assertEqual(item["display_source"], look["items"][item["slot"]])
        for slot in self.config["slots"]:
            self.assertEqual(len({item["display"] for item in items if item["slot"] == slot}), len(looks), slot)

        config = copy.deepcopy(self.config)
        config["sets"]["warrior_tank"]["looks"] = [{"from": 1, "display": None}, {"from": 40, "display": None}]
        config["set_weapons"] = {}
        with mock.patch.object(generate, "check_foreign_items"):
            plain = generate.calculate(config, ["warrior_tank"], ARGUMENTS)[0]["warrior_tank"]

        def values(pieces):
            return [{key: value for key, value in item.items() if not key.startswith("display")} for item in pieces]
        self.assertEqual(values(items), values(plain))

    def test_chosen_look(self):
        config = copy.deepcopy(self.config)
        wanted = self.weapons["warrior_tank"][1]["sword_1h", 40][2]
        config["set_weapons"]["warrior_tank"]["items"][40]["sword_1h"] = wanted.entry
        items = generate.calculate(config, ["warrior_tank"], ARGUMENTS)[1]["warrior_tank"][0]
        for item, old in zip(items, self.weapons["warrior_tank"][0]):
            changed = item["slot"] == "sword_1h" and 40 <= item["tier"] < 60
            self.assertEqual(item["look"], wanted if changed else old["look"])

    def test_every_class_can_learn_its_weapons(self):
        """HeirloomMgr::TeachWeaponSkill relies on one proficiency spell per skill that the class may have."""
        spells = {row[0] for row in read_dbc("Spell.dbc") if SPELL_EFFECT_PROFICIENCY in row[71:74]}
        abilities = [row for row in read_dbc("SkillLineAbility.dbc") if row[2] in spells]
        race_classes = read_dbc("SkillRaceClassInfo.dbc")
        for name in self.weapons:
            mask = self.config["classes"][self.config["sets"][name]["class"]]["mask"]
            for weapon in self.config["set_weapons"][name]["types"]:
                kind = self.config["weapon_types"][weapon]
                if weapon == "offhand":
                    continue
                skill = SHIELD_SKILL if weapon == "shield" else WEAPON_SKILL[kind["subclass"]]
                taught = [row[2] for row in abilities if row[1] == skill and (not row[4] or row[4] & mask)]
                self.assertEqual(len(taught), 1, (name, weapon))
                self.assertTrue(any(row[1] == skill and (not row[3] or row[3] & mask) for row in race_classes),
                                (name, weapon))


if __name__ == "__main__":
    unittest.main()
