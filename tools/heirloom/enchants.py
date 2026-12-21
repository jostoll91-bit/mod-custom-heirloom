"""Enchantment scrolls of the quartermaster: tools/enchants.yaml checked against the client DBCs and item_template."""

import os
import re
import struct

ENCHANTING = 333                       # SkillLine of the profession
ENCHANT_ITEM = 53                      # SPELL_EFFECT_ENCHANT_ITEM
ITEM_CLASS_CONSUMABLE, ITEM_SUBCLASS_ITEM_ENHANCEMENT = 0, 6
ITEM_CLASS_WEAPON, ITEM_CLASS_ARMOR = 2, 4
TWO_HANDED = {1, 5, 6, 8, 10}          # axe, mace, polearm, sword, staff
SHIELD = 6

# Spell.dbc columns of 3.3.5a (same order as spell_dbc)
SPELL_ID, BASE_LEVEL, ITEM_CLASS, ITEM_SUBCLASS, ITEM_INVENTORY_TYPES, EFFECT = 0, 38, 68, 69, 70, 71
EFFECT_MISC_VALUE, SPELL_NAME = 110, 136
# SpellItemEnchantment.dbc
ENCHANT_NAME, ENCHANT_MIN_LEVEL = 14, 37
LOCALES = 16


def _bits(mask):
    return {bit for bit in range(32) if mask & (1 << bit)}


def _armor(*inventory_types):
    return lambda spell: spell[ITEM_CLASS] == ITEM_CLASS_ARMOR and bool(_bits(spell[ITEM_INVENTORY_TYPES])
                                                                        & set(inventory_types))


def _two_handed_only(spell):
    return bool(_bits(spell[ITEM_SUBCLASS])) and _bits(spell[ITEM_SUBCLASS]) <= TWO_HANDED


# The fixed slot groups of the menu and which spells fit into them
GROUPS = {
    "cloak": _armor(16),
    "chest": _armor(5, 20),
    "wrists": _armor(9),
    "hands": _armor(10),
    "feet": _armor(8),
    "shield": lambda spell: spell[ITEM_CLASS] == ITEM_CLASS_ARMOR and (
        SHIELD in _bits(spell[ITEM_SUBCLASS]) or 14 in _bits(spell[ITEM_INVENTORY_TYPES])),
    "weapon": lambda spell: spell[ITEM_CLASS] == ITEM_CLASS_WEAPON and not _two_handed_only(spell),
    "two_hand": lambda spell: spell[ITEM_CLASS] == ITEM_CLASS_WEAPON and _two_handed_only(spell),
}


def read_dbc_strings(path):
    """Rows as tuples of uint32 and a function that reads a string by its offset."""
    with open(path, "rb") as dbc:
        data = dbc.read()
    _, records, fields, size, _ = struct.unpack_from("<4s4I", data)
    strings = 20 + records * size
    rows = [struct.unpack_from(f"<{fields}I", data, 20 + i * size) for i in range(records)]

    def text(offset):
        return data[strings + offset:data.index(b"\0", strings + offset)].decode("utf-8")
    return rows, text


def localized(row, text, column):
    """A localized client has its texts in the column of its own locale: the first one that is set."""
    return next((text(row[column + i]) for i in range(LOCALES) if row[column + i]), "")


def load_dbcs(dbc_dir, dbc_dir_de):
    """spell id -> (row, name_de), enchantment id -> (name_en, name_de, min level), spells of the profession."""
    spells, text = read_dbc_strings(os.path.join(dbc_dir, "Spell.dbc"))
    rows_de, text_de = read_dbc_strings(os.path.join(dbc_dir_de, "Spell.dbc"))
    names_de = {row[SPELL_ID]: localized(row, text_de, SPELL_NAME) for row in rows_de}
    enchantments, text = read_dbc_strings(os.path.join(dbc_dir, "SpellItemEnchantment.dbc"))
    enchantments_de, text_de_enchant = read_dbc_strings(os.path.join(dbc_dir_de, "SpellItemEnchantment.dbc"))
    german = {row[0]: localized(row, text_de_enchant, ENCHANT_NAME) for row in enchantments_de}
    texts = {row[0]: (localized(row, text, ENCHANT_NAME), german.get(row[0], ""), row[ENCHANT_MIN_LEVEL])
             for row in enchantments}
    abilities, _ = read_dbc_strings(os.path.join(dbc_dir, "SkillLineAbility.dbc"))
    profession = {row[2] for row in abilities if row[1] == ENCHANTING}
    return {row[SPELL_ID]: (row, names_de.get(row[SPELL_ID], "")) for row in spells}, texts, profession


def load_scrolls(db):
    """spell id -> item rows of the enchantment scrolls that cast it."""
    rows = db.query("SELECT entry, spellid_1, RequiredLevel, RequiredSkill, AllowableClass, name FROM item_template "
                    f"WHERE class = {ITEM_CLASS_CONSUMABLE} AND subclass = {ITEM_SUBCLASS_ITEM_ENHANCEMENT} "
                    "AND spellid_1 > 0")
    scrolls = {}
    for row in rows:
        scrolls.setdefault(int(row["spellid_1"]), []).append(row)
    return scrolls


def build_enchants(selection, spells, texts, profession, scrolls):
    """Rows of mod_custom_heirloom_enchant in menu order. Stops at the first spell that breaks a rule."""
    unknown = set(selection["groups"]) - set(GROUPS)
    if unknown:
        raise SystemExit(f"enchants.yaml: unbekannte Slots {sorted(unknown)}, erlaubt sind {list(GROUPS)}")
    rows, seen = [], set()
    for group_id, (key, group) in enumerate(selection["groups"].items()):
        for position, spell_id in enumerate(group.get("spells") or []):
            where = f"enchants.yaml, {key}, Zauber {spell_id}"
            if spell_id not in spells:
                raise SystemExit(f"{where}: nicht in Spell.dbc")
            spell, _ = spells[spell_id]
            effects = [i for i in range(3) if spell[EFFECT + i] == ENCHANT_ITEM]
            if not effects or spell_id not in profession:
                raise SystemExit(f"{where}: keine Verzauberung des Berufs Verzaubern")
            if spell[BASE_LEVEL] != 0:
                raise SystemExit(f"{where}: BaseLevel {spell[BASE_LEVEL]}, erlaubt ist nur 0")
            if not GROUPS[key](spell):
                raise SystemExit(f"{where}: passt nicht zum Slot {key}")
            candidates = scrolls.get(spell_id, [])
            if len(candidates) != 1:
                raise SystemExit(f"{where}: {len(candidates)} Rollen statt genau einer")
            scroll = candidates[0]
            if int(scroll["RequiredLevel"]) or int(scroll["RequiredSkill"]) or int(scroll["AllowableClass"]) != -1:
                raise SystemExit(f"{where}: Rolle {scroll['entry']} ist nicht für alle Charaktere benutzbar")
            entry = int(scroll["entry"])
            if entry in seen:
                raise SystemExit(f"{where}: Rolle {entry} steht doppelt in der Liste")
            seen.add(entry)
            name_en, name_de, min_level = texts[spell[EFFECT_MISC_VALUE + effects[0]]]
            rows.append({"item": entry, "group_id": group_id, "position": position,
                         "group_en": group["name_en"], "group_de": group["name_de"],
                         "text_en": re.sub(r"\s+", " ", name_en), "text_de": re.sub(r"\s+", " ", name_de),
                         "min_level": min_level, "spell": spell_id})
    return rows
