"""Trinkets: passive value, proc and on-use measured on real trinkets, and the spells they need.

The spells go into the client Spell.dbc (one per locale, Spell.dbc has texts) and into spell_dbc on the server, the
internal cooldown of the proc into spell_proc. Every spell is a copy of a template spell of the original game: only
the ID, the amount, the triggered spell and the texts change.
"""

import os
import re
import struct
from collections import namedtuple
from statistics import median

from .calibrate import JEWELRY_SUBCLASS, STAT_COLUMNS, STAT_NAME, make_reference
from .enchants import read_dbc_strings

# Spell.dbc columns of 3.3.5a (same order as spell_dbc)
SPELL_ID, PROC_CHANCE, SPELL_LEVELS, DURATION_INDEX, CUMULATIVE_AURA = 0, 35, (37, 38, 39), 40, 49
EFFECT, DIE_SIDES, BASE_POINTS, APPLY_AURA, MISC_VALUE, TRIGGER_SPELL = 71, 74, 80, 95, 110, 116
NAME, RANK, DESCRIPTION, TOOLTIP = 136, 153, 170, 187
TEXT_COLUMNS = (NAME, RANK, DESCRIPTION, TOOLTIP)
SPELL_FIELDS = 234
FLOAT_COLUMNS = {47, 77, 78, 79, 101, 102, 103, 119, 120, 121, 216, 217, 218, 229, 230, 231}
# Index of the locale in the 16 text columns of a 3.3.5a DBC. spell_dbc names its columns after a different
# order (deDE would be the fifth), the server reads them by position like the DBC: German goes into the fourth.
LOCALE_COLUMN = {"enUS": 0, "deDE": 3}

SPELL_EFFECT_APPLY_AURA = 6
AURA_PROC_TRIGGER_SPELL = 42
AURA_MOD_STAT, AURA_MOD_ATTACK_POWER, AURA_MOD_RANGED_ATTACK_POWER = 29, 99, 124
AURA_MOD_DAMAGE_DONE, AURA_MOD_HEALING_DONE, AURA_MOD_RATING = 13, 135, 189
AURA_MOD_RESISTANCE, SPELL_SCHOOL_MASK_NORMAL = 22, 1       # resistance of the physical school = armor
MOD_STAT = {0: "strength", 1: "agility", 2: "stamina", 3: "intellect", 4: "spirit"}
# Ratings that a buff of a template may carry, as bits of CombatRating
RATING_BIT = {"armor_penetration": 24, "crit": 8, "haste": 18, "hit": 5, "expertise": 23, "dodge": 2, "parry": 3,
              "defense": 1}
TRIGGER_ON_USE, TRIGGER_ON_EQUIP = 0, 1
TRINKET = 12                                   # InventoryType
KINDS = {"proc_aura": 0, "proc_buff": 1, "use_buff": 2}
IDS_PER_KIND = 20
IDS_PER_GROUP = 100

Effect = namedtuple("Effect", "entry name quality level kind passive passive_points stat peak duration cooldown chance "
                              "uptime average ratio")


def _signed(value):
    return struct.unpack("<i", struct.pack("<I", value))[0]


def _float(value):
    return struct.unpack("<f", struct.pack("<I", value))[0]


def amount(spell, index):
    """Value of an effect: base points plus the mean of the die."""
    return _signed(spell[BASE_POINTS + index]) + (max(_signed(spell[DIE_SIDES + index]), 1) + 1) / 2


class SpellData:
    """Spell.dbc of both clients and SpellDuration.dbc. The numbers are the same in both, the texts are not."""

    def __init__(self, dbc_dir, dbc_dir_de):
        self.paths = {"enUS": os.path.join(dbc_dir, "Spell.dbc"), "deDE": os.path.join(dbc_dir_de, "Spell.dbc")}
        rows, self.text = read_dbc_strings(self.paths["enUS"])
        self.spells = {row[SPELL_ID]: row for row in rows}
        durations, _ = read_dbc_strings(os.path.join(dbc_dir, "SpellDuration.dbc"))
        self.durations = {row[0]: _signed(row[1]) for row in durations}

    def duration(self, spell_id):
        """Seconds, None for spells without a duration."""
        value = self.durations.get(self.spells[spell_id][DURATION_INDEX])
        return value / 1000 if value and value > 0 else None

    def name(self, spell_id):
        return self.text(self.spells[spell_id][NAME])

    def buff_points(self, spell_id, costs, template=False):
        """(stat, value, points) of a buff that only raises stats, None if it does anything else. Buffs that may
        stack are left out of the measurement, a template may stack: its copies do not (see build_spell)."""
        spell = self.spells.get(spell_id)
        if not spell or (spell[CUMULATIVE_AURA] > 1 and not template):
            return None
        found, auras = [], {spell[APPLY_AURA + i] for i in range(3) if spell[EFFECT + i]}
        for i in range(3):
            if not spell[EFFECT + i]:
                continue
            aura, misc = spell[APPLY_AURA + i], _signed(spell[MISC_VALUE + i])
            if spell[EFFECT + i] != SPELL_EFFECT_APPLY_AURA:
                return None
            if aura == AURA_MOD_STAT and misc in MOD_STAT:
                stat = MOD_STAT[misc]
            elif aura == AURA_MOD_ATTACK_POWER:
                stat = "attack_power"
            elif aura == AURA_MOD_DAMAGE_DONE and misc & 126:
                stat = "spell_power"
            elif aura == AURA_MOD_RESISTANCE and misc == SPELL_SCHOOL_MASK_NORMAL:
                stat = "armor"
            elif aura == AURA_MOD_RATING and misc > 0:
                stat = next((name for name, bit in RATING_BIT.items() if misc & (1 << bit)), "rating")
            elif (aura == AURA_MOD_RANGED_ATTACK_POWER and AURA_MOD_ATTACK_POWER in auras) or (
                    aura == AURA_MOD_HEALING_DONE and AURA_MOD_DAMAGE_DONE in auras):
                continue                                    # the same value once more for ranged or healing
            else:
                return None
            found.append((stat, amount(spell, i)))
        if len(found) != 1:
            return None
        stat, value = found[0]
        return stat, value, value * costs.get(stat, costs["default"])


def uptime(duration, cooldown, chance, interval):
    """Share of the time a proc is active: duration / (internal cooldown + expected wait for the proc), at most all
    of it (a buff that lasts longer than the internal cooldown is renewed before it ends)."""
    return min(duration / (cooldown + interval / (chance / 100)), 1)


def load_trinket_references(db, config):
    """Green and blue trinkets with their passive stats as budget. The spell of a trinket is its other half and
    does not count here, unlike make_reference does for armor."""
    budget = config["budget"]
    rows = db.query(
        "SELECT entry, Quality, subclass, InventoryType, RequiredLevel, ItemLevel, armor, displayid, itemset, "
        "RandomProperty, RandomSuffix, 0 AS spellid_1, 0 AS bonus_armor, "
        f"{STAT_COLUMNS} FROM item_template WHERE class = 4 AND subclass = {JEWELRY_SUBCLASS} "
        f"AND InventoryType = {TRINKET} AND Quality IN (2, {budget['reference_quality']}) AND RequiredLevel > 0 "
        "AND stat_value1 > 0 ORDER BY entry")
    references = []
    for row in rows:
        values = {key: int(value) for key, value in row.items()}
        references.append(make_reference(values, "trinket", budget)._replace(armor=None))
    return references


def measure_effects(db, spells, config):
    """Every real trinket with exactly one passive stat and one spell that only raises a stat, on use or by a proc
    with an internal cooldown. The ratio is the average of the effect / the passive value, both in points."""
    settings, costs = config["trinkets"], config["budget"]["stat_costs"]
    spell_columns = ", ".join(f"spellid_{i}, spelltrigger_{i}, spellcooldown_{i}" for i in (1, 2))
    rows = db.query(
        f"SELECT entry, name, Quality, RequiredLevel, {STAT_COLUMNS}, {spell_columns} FROM item_template "
        f"WHERE InventoryType = {TRINKET} AND Quality IN ({', '.join(map(str, settings['measure']['qualities']))}) "
        f"AND RequiredLevel >= {settings['measure']['min_level']} AND spellid_1 > 0 AND spellid_2 = 0 "
        "AND stat_value1 > 0 AND stat_value2 = 0 ORDER BY RequiredLevel, entry")
    auras = sorted({int(row["spellid_1"]) for row in rows if int(row["spelltrigger_1"]) == TRIGGER_ON_EQUIP})
    procs = {int(row["SpellId"]): row for row in db.query(
        f"SELECT SpellId, Chance, Cooldown, ProcsPerMinute FROM spell_proc WHERE SpellId IN "
        f"({', '.join(map(str, auras or [0]))})")}

    effects = []
    for row in rows:
        passive = STAT_NAME.get(int(row["stat_type1"]), "rating")
        passive_points = int(row["stat_value1"]) * costs.get(passive, costs["default"])
        spell_id, trigger = int(row["spellid_1"]), int(row["spelltrigger_1"])
        spell = spells.spells.get(spell_id)
        if not spell:
            continue
        if trigger == TRIGGER_ON_USE:
            buff, kind = spell_id, "use"
            cooldown = int(row["spellcooldown_1"]) / 1000
            chance = None
        elif trigger == TRIGGER_ON_EQUIP:
            proc = procs.get(spell_id)
            effects_of = [i for i in range(3) if spell[APPLY_AURA + i] == AURA_PROC_TRIGGER_SPELL]
            if not proc or len(effects_of) != 1 or float(proc["ProcsPerMinute"]) or not int(proc["Cooldown"]):
                continue
            buff, kind = spell[TRIGGER_SPELL + effects_of[0]], "proc"
            cooldown = int(proc["Cooldown"]) / 1000
            chance = float(proc["Chance"]) or spell[PROC_CHANCE]
        else:
            continue
        found = spells.buff_points(buff, costs)
        if found and found[0] == "armor":
            continue                                        # armor has no stat cost, see measure_armor
        duration = spells.duration(buff) if buff in spells.spells else None
        if not found or not duration or cooldown <= 0 or (chance is not None and not 0 < chance <= 100):
            continue
        stat, peak, points = found
        share = min(duration / cooldown, 1) if kind == "use" else uptime(duration, cooldown, chance,
                                                                          settings["attack_interval"])
        effects.append(Effect(int(row["entry"]), row["name"], int(row["Quality"]), int(row["RequiredLevel"]), kind,
                              f"{passive} {row['stat_value1']}", passive_points, stat, peak, duration, cooldown, chance,
                              share, points * share, points * share / passive_points))
    return effects


def proc_ratio(effects):
    """Median of average / passive over all measured procs."""
    ratios = [effect.ratio for effect in effects if effect.kind == "proc"]
    if len(ratios) < 3:
        raise SystemExit("Zu wenige echte Schmuckstücke mit Proc für die Messung")
    return median(ratios)


ArmorPair = namedtuple("ArmorPair", "entry name item_level armor duration cooldown others points ratio")


def measure_armor(db, spells, config):
    """Armor per point: every real on-use trinket that only raises armor, against the on-use trinkets of the same item
    level with the same duration and cooldown that raise one stat. Ratio = armor / median points of the others, the
    cost of one point of armor is 1 / median ratio."""
    costs = config["budget"]["stat_costs"]
    rows = db.query(
        "SELECT entry, name, ItemLevel, spellid_1, spellcooldown_1 FROM item_template "
        f"WHERE InventoryType = {TRINKET} AND spelltrigger_1 = {TRIGGER_ON_USE} AND spellid_1 > 0 "
        "AND spellcooldown_1 > 0 ORDER BY ItemLevel, entry")
    found = []
    for row in rows:
        spell_id = int(row["spellid_1"])
        buff = spells.buff_points(spell_id, costs) if spell_id in spells.spells else None
        if buff and spells.duration(spell_id):
            found.append((row, buff, spells.duration(spell_id)))
    pairs = []
    for row, (stat, value, _), duration in found:
        if stat != "armor":
            continue
        others = [(other, points) for other, (other_stat, _, points), other_duration in found
                  if other_stat not in ("armor", "rating") and other["ItemLevel"] == row["ItemLevel"]
                  and other_duration == duration and other["spellcooldown_1"] == row["spellcooldown_1"]]
        if not others:
            continue
        points = median(points for _, points in others)
        pairs.append(ArmorPair(int(row["entry"]), row["name"], int(row["ItemLevel"]), value, duration,
                               int(row["spellcooldown_1"]) / 1000,
                               ", ".join(f"{other['entry']} {other['name']} ({points:.0f} P.)"
                                         for other, points in others), points, value / points))
    if len(pairs) < 2:
        raise SystemExit("Zu wenige echte On-Use-Schmuckstücke mit Rüstung für die Umrechnung")
    return pairs, median(pair.ratio for pair in pairs)


def spell_id(config, group, kind, tier_index):
    settings = config["trinkets"]
    return (settings["spell_id_start"] + config["trinkets"]["groups"][group]["spell_index"] * IDS_PER_GROUP
            + KINDS[kind] * IDS_PER_KIND + tier_index)


def build_spell(spells, template, spell, value=None, trigger=None):
    """Numbers of a new Spell.dbc row: the template with a new ID, amount and triggered spell. Texts come later."""
    row = list(spells.spells[template])
    row[SPELL_ID] = spell
    row[CUMULATIVE_AURA] = 0                                # one use, one buff: no stacks
    for column in SPELL_LEVELS:
        row[column] = 0                                     # no level scaling, the tier sets the value
    for i in range(3):
        if trigger and row[APPLY_AURA + i] == AURA_PROC_TRIGGER_SPELL:
            row[TRIGGER_SPELL + i] = trigger
        elif value is not None and row[APPLY_AURA + i] in (AURA_MOD_STAT, AURA_MOD_ATTACK_POWER,
                                                           AURA_MOD_RANGED_ATTACK_POWER, AURA_MOD_RATING,
                                                           AURA_MOD_DAMAGE_DONE, AURA_MOD_HEALING_DONE,
                                                           AURA_MOD_RESISTANCE):
            if _signed(row[DIE_SIDES + i]) > 1:
                raise SystemExit(f"Vorlage {template}: Wert mit Zufallsbereich, nicht als Vorlage geeignet")
            row[BASE_POINTS + i] = struct.unpack("<I", struct.pack("<i", value - 1))[0]
    return row


def refer_to(text, spell):
    """Proc texts name the values of the triggered spell: $s1 -> $<id>s1."""
    return re.sub(r"\$(s1|d)", rf"${spell}\1", text)


def check_free(spells, db, first, last):
    taken = [spell for spell in spells.spells if first <= spell <= last]
    rows = db.query(f"SELECT ID FROM spell_dbc WHERE ID BETWEEN {first} AND {last}")
    return taken, [int(row["ID"]) for row in rows]


def proc_row(db, template, spell):
    rows = db.query(f"SELECT * FROM spell_proc WHERE SpellId = {template}")
    if len(rows) != 1:
        raise SystemExit(f"Vorlage {template} hat keine Zeile in spell_proc (interne Abklingzeit)")
    row = {column: float(value) if column in ("ProcsPerMinute", "Chance") else int(value)
           for column, value in rows[0].items()}
    row["SpellId"] = spell
    return row


def spell_dbc_columns(db):
    """Column names of spell_dbc in their order, and which of them are unsigned."""
    rows = db.query("SELECT COLUMN_NAME, COLUMN_TYPE FROM information_schema.columns WHERE table_schema = DATABASE() "
                    "AND table_name = 'spell_dbc' ORDER BY ORDINAL_POSITION")
    if len(rows) != SPELL_FIELDS:
        raise SystemExit(f"spell_dbc hat {len(rows)} statt {SPELL_FIELDS} Spalten")
    return [row["COLUMN_NAME"] for row in rows], {i for i, row in enumerate(rows) if "unsigned" in row["COLUMN_TYPE"]}


def spell_dbc_row(numbers, texts, columns, unsigned):
    """One row of spell_dbc: floats as floats, texts per locale like in the DBC, all other columns as integers."""
    row = {}
    for i, name in enumerate(columns):
        if i in FLOAT_COLUMNS:
            row[name] = float(f"{_float(numbers[i]):.9g}")  # enough digits to give back the same float
        elif any(start <= i < start + 16 for start in TEXT_COLUMNS):
            start = next(start for start in TEXT_COLUMNS if start <= i < start + 16)
            row[name] = next((text for locale, text in texts.get(start, {}).items()
                              if LOCALE_COLUMN[locale] == i - start), "")
        else:
            row[name] = numbers[i] if i in unsigned else _signed(numbers[i])
    return row


def buff_stat(config, buff):
    """The stat a buff of trinkets.buffs raises: its name, unless it names one with 'stat'."""
    return config["trinkets"]["buffs"][buff].get("stat", buff)


def load_mechanics(db, spells, config, armor_cost):
    """Chance, internal cooldown and spell_proc row of every proc template, cooldown and category of the on-use
    template. armor_cost: points per armor (measure_armor), checked here for the buff templates."""
    settings = config["trinkets"]
    procs = {}
    for name, trigger in settings["procs"].items():
        aura = trigger["aura"]
        if aura not in spells.spells or [spells.spells[aura][APPLY_AURA + i] for i in range(3)].count(
                AURA_PROC_TRIGGER_SPELL) != 1:
            raise SystemExit(f"trinkets.procs.{name} {aura}: keine Proc-Aura mit genau einem ausgelösten Zauber")
        proc = proc_row(db, aura, aura)
        if not proc["Cooldown"] or proc["ProcsPerMinute"]:
            raise SystemExit(f"trinkets.procs.{name} {aura}: braucht eine interne Abklingzeit und keine Procs pro "
                             "Minute")
        scripts = db.query(f"SELECT ScriptName FROM spell_script_names WHERE spell_id = {aura}")
        if scripts:
            raise SystemExit(f"trinkets.procs.{name} {aura}: hat ein Skript ({scripts[0]['ScriptName']}), das die "
                             "Kopie nicht hätte")
        procs[name] = {"cooldown": proc["Cooldown"] / 1000,
                       "chance": proc["Chance"] or spells.spells[aura][PROC_CHANCE], "row": proc}
    rows = db.query("SELECT spelltrigger_1, spellcooldown_1, spellcategory_1, spellcategorycooldown_1 "
                    f"FROM item_template WHERE entry = {settings['use']['item']}")
    if len(rows) != 1 or int(rows[0]["spelltrigger_1"]) != TRIGGER_ON_USE or int(rows[0]["spellcooldown_1"]) <= 0:
        raise SystemExit(f"trinkets.use.item {settings['use']['item']}: kein Item mit On-Use und Abklingzeit")
    item = {key: int(value) for key, value in rows[0].items()}
    costs = {**config["budget"]["stat_costs"], "armor": armor_cost}
    for name, buff in settings["buffs"].items():
        found = spells.buff_points(buff["template"], costs, template=True)
        if not found or found[0] != buff_stat(config, name) or not spells.duration(buff["template"]):
            raise SystemExit(f"trinkets.buffs.{name}: Vorlage {buff['template']} erhöht nicht genau "
                             f"{buff_stat(config, name)}")
    return {"procs": procs, "use_cooldown": item["spellcooldown_1"] / 1000,
            "use_item": {"cooldown": item["spellcooldown_1"], "category": item["spellcategory_1"],
                         "category_cooldown": item["spellcategorycooldown_1"]}}
