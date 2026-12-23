#!/usr/bin/env python3
"""Checks the generated items of every set. Reads the world database and the DBCs, writes nothing to the module.

python3 -m pytest tools/tests
"""

import copy
import itertools
import os
import re
import tempfile
import unittest
from unittest import mock

from common import ARGUMENTS, all_items, calculated, generate, read_dbc, read_displays

import release
from heirloom.calibrate import STAT_COLUMNS, make_reference
from heirloom.db import WorldDB
from heirloom.output import write_sql
from heirloom.stats import norm
from heirloom.weapons import dps_of

ARMOR_INDEX = {"head": 0, "shoulders": 1, "chest": 2, "waist": 3, "legs": 4, "feet": 5, "wrists": 6, "hands": 7,
               "back": 8}
ITEM_FLAG_UNIQUE_EQUIPPED = 0x80000
SPELL_EFFECT_PROFICIENCY = 60
# ItemTemplate::GetSkill
WEAPON_SKILL = {0: 44, 1: 172, 2: 45, 3: 46, 4: 54, 5: 160, 6: 229, 7: 43, 8: 55, 10: 136, 15: 173, 16: 176,
                18: 226, 19: 228}
SHIELD_SKILL = 433
FACTION = re.compile("pvp|stormpike|frostwolf|arathi|warsong", re.I)


def sql_rows(items):
    """Rows of the SQL that the generator writes for the items, read back like release.py does."""
    with tempfile.TemporaryDirectory() as work:
        path = os.path.join(work, "items.sql")
        write_sql(path, [generate.template_row(item) for item in items],
                  [{"entry": item["entry"], "set_id": item["set_id"], "slot": item["slot_index"],
                    "tier_level": item["tier"]} for item in items],
                  {item["entry"]: item["name_de"] for item in items}, [(950000, 999999)], [])
        with open(path, encoding="utf-8") as sql:
            return release.parse(sql.read())[0]


class GeneratorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config, (cls.sets, cls.weapons, _, _, cls.originals, cls.jewelry, cls.trinkets) = calculated()
        cls.names = list(cls.config["sets"])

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

    def test_tank_matches_released_sql(self):
        """Fails after an intended change of the first released set, until that is released."""
        with open(release.RELEASED, encoding="utf-8") as sql:
            released = release.parse(sql.read())[0]
        # The quartermaster (creature, npc_text) uses the same numbers, only the item tables count here
        tables = {"mod_custom_heirloom_tier", "item_dbc", "item_template", "item_template_locale"}
        released = {key: row for key, row in released.items() if key[0] in tables and 950000 <= int(key[1]) < 951000}
        self.assertEqual(len(released), 4 * (9 + 3) * 20)
        self.assertEqual(sql_rows(self.sets["warrior_tank"] + self.weapons["warrior_tank"][0]), released)

    def test_fixed_ids(self):
        self.assertEqual({name: slot["index"] for name, slot in self.config["slots"].items()}, ARMOR_INDEX)
        types = self.config["weapon_types"]
        self.assertEqual([types["sword_1h"]["index"], types["shield"]["index"]], [9, 10])
        tank = self.weapons["warrior_tank"][0]
        self.assertEqual([item["entry"] for item in tank], [*range(950180, 950200), *range(950200, 950220),
                                                          *range(950560, 950580)])
        self.assertEqual({name: slot["index"] for name, slot in self.config["jewelry_slots"].items()},
                         {"neck": 23, "ring_a": 24, "ring_b": 25})
        self.assertEqual([item["entry"] for item in self.jewelry["str_dps"]],
                         [*range(969460, 969480), *range(969480, 969500), *range(969500, 969520)])
        entries = [item["entry"] for item in all_items(self.sets, self.weapons, self.jewelry)]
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
        self.assertGreaterEqual(len(sets), 5)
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

    def test_weapon_speed_of_the_set(self):
        """Tempo from set_weapons.<Set>.delay on every tier, the damage follows (DPS: see the test above)."""
        wanted = {("rogue", "sword_1h"): 2600, ("rogue", "dagger"): 1400, ("warrior_dps", "axe_1h"): 2600,
                  ("shaman_enhancement", "axe_1h"): 2600, ("deathknight_dps", "sword_1h"): 2600}
        for (name, weapon), delay in wanted.items():
            self.assertEqual(self.config["set_weapons"][name]["delay"][weapon], delay)
            pieces = [item for item in self.weapons[name][0] if item["slot"] == weapon]
            self.assertTrue(pieces)
            self.assertEqual({item["delay"] for item in pieces}, {delay}, (name, weapon))
        # Without the override the weapon type keeps the tempo of its original
        sword = next(item for item in self.weapons["warrior_tank"][0] if item["slot"] == "sword_1h")
        self.assertEqual(sword["delay"], sword["original"].delay)

    def test_same_tier_same_item_level(self):
        """One item level per tier over all slots and sets: armor, weapons, shields, off-hands, neck, rings and
        trinkets."""
        levels = {}
        for item in all_items(self.sets, self.weapons, self.jewelry, self.trinkets):
            levels.setdefault(item["tier"], set()).add(item["item_level"])
        self.assertEqual({tier: len(found) for tier, found in levels.items() if len(found) > 1}, {}, levels)
        curve = {tier: min(found) for tier, found in levels.items()}
        rising = [curve[tier] for tier in sorted(curve)]
        self.assertEqual(rising, sorted(rising))
        self.assertEqual((curve[60], curve[80]), (65, 200))

    def test_jewelry_class_masks(self):
        masks = {name: 0 for name in self.config["categories"]}
        for name, category in self.config["categories"].items():
            for member in category["sets"]:
                masks[name] |= self.config["classes"][self.config["sets"][member]["class"]]["mask"]
            self.assertEqual({item["class_mask"] for item in self.jewelry[name]}, {masks[name]}, name)
        # Every set has its categories, feral druids two of them
        members = [member for category in self.config["categories"].values() for member in category["sets"]]
        self.assertEqual(sorted(set(members)), sorted(self.config["sets"]))
        self.assertEqual(members.count("druid_feral"), 2)
        self.assertEqual(masks["agi_tank"], 1024)

    def test_jewelry_rows(self):
        for name, items in self.jewelry.items():
            self.assertEqual(len(items), 3 * len(self.config["global"]["tiers"]), name)
            for item in items:
                row = generate.template_row(item)
                self.assertEqual((row["class"], row["subclass"], row["armor"]), (4, 0, 0), item["entry"])
                self.assertEqual(row["InventoryType"], 2 if item["slot"] == "neck" else 11, item["entry"])
                self.assertEqual(bool(row["Flags"] & ITEM_FLAG_UNIQUE_EQUIPPED), item["slot"] != "neck", item["entry"])
                self.assertTrue(row["Flags"] & generate.ITEM_FLAG_IS_BOUND_TO_ACCOUNT, item["entry"])
                self.assertLessEqual(len(item["stats"]), self.config["budget"]["max_stats_per_item"])

    def test_rings_differ(self):
        """Two different rings: different entries, so both can be worn, and from 20 on different secondary stats."""
        for name, items in self.jewelry.items():
            rings = {(item["slot"], item["tier"]): item for item in items if item["slot"] != "neck"}
            for tier in self.config["global"]["tiers"]:
                first, second = rings["ring_a", tier], rings["ring_b", tier]
                self.assertNotEqual(first["entry"], second["entry"])
                if tier >= 20:
                    self.assertNotEqual(set(first["stats"]), set(second["stats"]), (name, tier))

    def test_jewelry_follows_original_chest(self):
        """No step is larger than that of the original chest between the same tiers, like the shield."""
        costs, exponent = self.config["budget"]["stat_costs"], self.config["budget"]["stat_exponent"]
        for name, items in self.jewelry.items():
            chest_kind = self.config["categories"][name]["chest"]
            chest = self.originals.for_slot("chest", chest_kind["armor"],
                                            generate.STAT_TYPE[chest_kind["stat"]])
            for slot in self.config["jewelry_slots"]:
                pieces = [item for item in items if item["slot"] == slot]
                for low, high in zip(pieces, pieces[1:]):
                    step = norm(generate.points_of(self.originals.at(chest, high["tier"])[1], costs), exponent) / norm(
                        generate.points_of(self.originals.at(chest, low["tier"])[1], costs), exponent)
                    self.assertLessEqual(high["budget"] / low["budget"], step + 1e-9, (name, slot, high["tier"]))

    def test_tank_jewelry_is_mostly_stamina(self):
        """Tank necks and rings: stamina is the highest value, no other value above 60 % of it.

        On the lowest tiers every value is at its minimum of 1, there stamina may only tie."""
        tanks = [name for name in self.config["categories"] if name.endswith("_tank")]
        self.assertEqual(sorted(tanks), ["agi_tank", "str_tank"])
        for name in tanks:
            for item in self.jewelry[name]:
                stamina = item["stats"]["stamina"]
                others = {stat: value for stat, value in item["stats"].items() if stat != "stamina"}
                self.assertTrue(all(value <= stamina for value in others.values()), item["entry"])
                if stamina > 1:
                    self.assertTrue(all(value <= 0.6 * stamina for value in others.values()),
                                    (item["entry"], item["stats"]))

    def test_jewelry_step_check_falls_back_to_the_ratio_of_each_tier(self):
        from heirloom.calibrate import Point, steps_within
        chest = [Point(value, "", 0) for value in (10, 20, 30)]
        self.assertTrue(steps_within([Point(value, "", 0) for value in (5, 10, 15)], chest))
        self.assertFalse(steps_within([Point(value, "", 0) for value in (5, 12, 15)], chest))

    def test_thrown_weapons(self):
        """Warriors and rogues: budget = original chest x one ratio on all tiers, no durability to lose."""
        costs, exponent = self.config["budget"]["stat_costs"], self.config["budget"]["stat_exponent"]
        for name, weapon in (("warrior_tank", "throwing_axe"), ("warrior_dps", "throwing_axe"),
                             ("rogue", "throwing_knife")):
            chest = self.originals.for_slot("chest", *generate.original_kind(self.config, name))
            pieces = [item for item in self.weapons[name][0] if item["slot"] == weapon]
            self.assertEqual(len(pieces), len(self.config["global"]["tiers"]), name)
            ratios = set()
            for item in pieces:
                row = generate.template_row(item)
                self.assertEqual((row["class"], row["subclass"], row["InventoryType"], row["ammo_type"],
                                  row["MaxDurability"]), (2, 16, 25, 0, 0), item["entry"])
                budget = norm(generate.points_of(self.originals.at(chest, item["tier"])[1], costs), exponent)
                if item["budget"] > 1:
                    ratios.add(round(item["budget"] / budget, 6))
            self.assertEqual(len(ratios), 1, name)
            self.assertTrue(0.25 < ratios.pop() < 0.45, name)

    def test_hunter_ranged_variants_are_equal(self):
        """Bow, rifle and crossbow only differ in kind, ammunition, name and look."""
        variants = [[(item["tier"], item["stats"], item["dmg_min"], item["dmg_max"], item["delay"])
                     for item in self.weapons["hunter"][0] if item["slot"] == weapon]
                    for weapon in ("bow", "gun", "crossbow")]
        self.assertEqual(variants[0], variants[1])
        self.assertEqual(variants[0], variants[2])

    def test_two_of_the_same_weapon(self):
        for item in self.all_weapons():
            if item["slot"] in ("sword_1h", "axe_1h", "mace_1h", "dagger"):
                row = generate.template_row(item)
                self.assertEqual(row["InventoryType"], 13)
                self.assertFalse(row["Flags"] & ITEM_FLAG_UNIQUE_EQUIPPED)
                self.assertNotIn("maxcount", row)

    def test_looks(self):
        named = {entry for weapons in self.config["set_weapons"].values()
                 for choice in weapons.get("items", {}).values() for entry in choice.values()}
        for name, (_, candidates) in self.weapons.items():
            for (weapon, start), looks in candidates.items():
                # There are few polearms and held items
                self.assertTrue(1 <= len(looks) <= 5, (name, weapon, start))
                self.assertEqual(len({look.display for look in looks}), len(looks), (name, weapon, start))
                if not self.config["set_weapons"][name].get("candidates", {}).get(start, {}).get(weapon):
                    self.assertTrue(all(look.entry in named or look.level >= start and look.quality in (3, 4)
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

    def test_looks_are_complete(self):
        """Every range of every set names its weapons, shows them, and differs from the range before it."""
        for name, definition in self.config["sets"].items():
            starts = [look["from"] for look in definition["looks"]]
            self.assertEqual(starts, [55, 60, 70] if definition["class"] == "deathknight" else [1, 20, 40, 60, 70])
            weapons = self.config["set_weapons"][name]
            for items in (self.sets[name], self.weapons[name][0]):
                for slot in dict.fromkeys(item["slot"] for item in items):
                    shown = [next(item for item in items if item["slot"] == slot and item["tier"] >= start)
                             for start in starts]
                    if slot in weapons["types"]:
                        self.assertEqual([item["look"].entry for item in shown],
                                         [weapons["items"][start][slot] for start in starts], (name, slot))
                    if (name, slot) != ("warrior_tank", "sword_1h"):
                        for low, high in zip(shown, shown[1:]):
                            self.assertNotEqual(low["display"], high["display"], (name, slot, high["tier"]))

    def test_looks_exist_without_faction_crests(self):
        displays = read_displays()
        for item in all_items(self.sets, self.weapons, self.jewelry):
            self.assertIn(item["display"], displays, item["entry"])
            self.assertIsNone(FACTION.search(" ".join(displays[item["display"]])), item["entry"])

    def test_robes(self):
        """A robe needs its own inventory type, or the client draws it as a short shirt."""
        with WorldDB(ARGUMENTS.conf) as db:
            robes = {int(row["entry"]) for row in db.query("SELECT entry FROM item_template WHERE InventoryType = 20")}
        armor = [item for items in self.sets.values() for item in items]
        self.assertTrue(any(item["inventory_type"] == 20 for item in armor))
        for item in armor:
            self.assertEqual(item["inventory_type"] == 20, item["display_source"] in robes, item["entry"])

    def test_specs_of_a_class_look_different(self):
        """Death knights share the starting equipment of Acherus until 60 and differ there by cloak and weapons."""
        for first, second in itertools.combinations(self.config["sets"], 2):
            if self.config["sets"][first]["class"] != self.config["sets"][second]["class"]:
                continue
            for look in self.config["sets"][first]["looks"]:
                pieces = [{item["display"] for item in self.sets[name] if item["slot"] in ("head", "shoulders", "chest")
                           and item["tier"] == max(look["from"], 1)} for name in (first, second)]
                if look["from"] == 55:
                    continue
                self.assertFalse(pieces[0] & pieces[1], (first, second, look["from"]))

    def test_chosen_look(self):
        config = copy.deepcopy(self.config)
        wanted = self.weapons["warrior_tank"][1]["sword_1h", 40][2]
        config["set_weapons"]["warrior_tank"]["items"][40]["sword_1h"] = wanted.entry
        items = generate.calculate(config, ["warrior_tank"], ARGUMENTS)[1]["warrior_tank"][0]
        for item, old in zip(items, self.weapons["warrior_tank"][0]):
            changed = item["slot"] == "sword_1h" and 40 <= item["tier"] < 60
            self.assertEqual(item["look"], wanted if changed else old["look"])

    def test_every_class_can_learn_its_weapons(self):
        """HeirloomCore::LearnWeaponSkill relies on one proficiency spell per skill that the class may have."""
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
