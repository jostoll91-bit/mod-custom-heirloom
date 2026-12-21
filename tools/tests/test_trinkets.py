"""Trinkets of phase C: items, spells, the client Spell.dbc of both locales and the rules from docs/PLAN.md.

python3 -m pytest tools/tests
"""

import copy
import os
import struct
import tempfile

import pytest
from common import DBC, DBC_DE, calculated, generate, read_dbc

from heirloom import trinkets as spells_module
from heirloom.output import write_spell_dbc

UNIQUE_EQUIPPED = 0x80000
SHARED_ON_USE_CATEGORY = 1141


@pytest.fixture(scope="module")
def config():
    return calculated()[0]


@pytest.fixture(scope="module")
def trinkets():
    return calculated()[1][-1]


def groups(trinkets):
    return trinkets["groups"]


def all_spells(trinkets):
    return [spell for _, new_spells in groups(trinkets).values() for spell in new_spells]


def test_prototype_str_dps_only(config, trinkets):
    """Phase C starts with str_dps, the other categories follow after its test in the game."""
    assert list(groups(trinkets)) == ["str_dps"]
    assert config["trinkets"]["groups"]["str_dps"]["id_index"] == 25
    assert 25 not in config["reserved"]["id_index"]


def test_from_level_20_on_every_tier(config, trinkets):
    tiers = [tier for tier in config["global"]["tiers"] if tier >= 20]
    assert config["trinkets"]["min_level"] == 20 and len(tiers) == 16
    for items, _ in groups(trinkets).values():
        for slot in ("trinket_proc", "trinket_use"):
            assert [item["tier"] for item in items if item["slot"] == slot] == tiers


def test_item_rows(config, trinkets):
    for name, (items, _) in groups(trinkets).items():
        for item in items:
            row = generate.template_row(item)
            assert (row["class"], row["subclass"], row["InventoryType"], row["armor"]) == (4, 0, 12, 0)
            assert row["Flags"] & UNIQUE_EQUIPPED and row["Flags"] & generate.ITEM_FLAG_IS_BOUND_TO_ACCOUNT
            assert row["AllowableClass"] == generate.category_mask(config, name)
            assert len(item["stats"]) == 1, "genau ein passiver Wert"
            assert row["RequiredLevel"] == item["tier"]
            if item["slot"] == "trinket_proc":
                assert (row["spelltrigger_1"], row["spellcooldown_1"], row["spellcategory_1"]) == (1, -1, 0)
            else:
                assert (row["spelltrigger_1"], row["spellcategory_1"], row["spellcategorycooldown_1"]) == (
                    0, SHARED_ON_USE_CATEGORY, 20000)
                assert row["spellcooldown_1"] == 120000


def test_proc_and_on_use_do_not_block_each_other(trinkets):
    """Different spells, and only the on-use has the shared category: /use 13 and /use 14 both work."""
    for items, new_spells in groups(trinkets).values():
        kinds = {spell["id"]: spell["kind"] for spell in new_spells}
        for item in items:
            assert kinds[item["spell"]["id"]] == ("proc_aura" if item["slot"] == "trinket_proc" else "use_buff")
        assert all(spell["numbers"][1] == 0 for spell in new_spells), "keine Spell-Kategorie"


def test_on_use_is_a_quarter_stronger_than_the_proc(config, trinkets):
    """On average, in points. Rounding the peak to whole numbers may move it a little on low tiers."""
    factor = config["trinkets"]["use_factor"]
    assert factor == 1.25
    for items, _ in groups(trinkets).values():
        for tier in {item["tier"] for item in items}:
            proc, use = (next(item for item in items if item["tier"] == tier and item["slot"] == slot)["effect"]
                         for slot in ("trinket_proc", "trinket_use"))
            assert use["average"] / proc["average"] == pytest.approx(factor, rel=0.03), tier


def test_str_dps_effects(trinkets):
    items, _ = groups(trinkets)["str_dps"]
    for item in items:
        if item["slot"] == "trinket_proc":
            assert item["effect"]["stat"] == "strength"
        else:
            assert item["effect"]["stat"] == ("attack_power" if item["tier"] < 50 else "armor_penetration")


def test_values_never_fall(trinkets):
    """Passive value and average effect rise with the tier, also where attack power turns into armor penetration."""
    for items, _ in groups(trinkets).values():
        for slot in ("trinket_proc", "trinket_use"):
            pieces = [item for item in items if item["slot"] == slot]
            for low, high in zip(pieces, pieces[1:]):
                assert list(high["stats"].values())[0] >= list(low["stats"].values())[0]
                assert high["effect"]["average"] >= low["effect"]["average"] * 0.99, high["entry"]


def test_spell_ids(config, trinkets):
    """Fixed scheme inside 81000-81999, not used by the client, one per kind and tier."""
    settings = config["trinkets"]
    taken = {row[0] for row in read_dbc("Spell.dbc")}
    ids = [spell["id"] for spell in all_spells(trinkets)]
    assert len(set(ids)) == len(ids) and not set(ids) & taken
    assert all(settings["spell_id_start"] <= spell <= settings["spell_id_end"] for spell in ids)
    tiers = config["global"]["tiers"]
    for spell in all_spells(trinkets):
        expected = (settings["spell_id_start"] + settings["groups"][spell["group"]]["spell_index"] * 100
                    + spells_module.KINDS[spell["kind"]] * 20 + tiers.index(spell["tier"]))
        assert spell["id"] == expected


def test_proc_aura_triggers_the_buff_of_its_tier(trinkets):
    for _, new_spells in groups(trinkets).values():
        by_id = {spell["id"]: spell for spell in new_spells}
        for spell in new_spells:
            if spell["kind"] != "proc_aura":
                continue
            buff = by_id[spell["numbers"][spells_module.TRIGGER_SPELL]]
            assert (buff["kind"], buff["tier"]) == ("proc_buff", spell["tier"])
            text = spell["texts"][spells_module.DESCRIPTION]
            assert f"${buff['id']}s1" in text["enUS"] and f"${buff['id']}d" in text["deDE"]


def test_buff_values_are_in_the_spell(trinkets):
    for items, new_spells in groups(trinkets).values():
        for spell in new_spells:
            if spell["kind"] == "proc_aura":
                continue
            numbers = spell["numbers"]
            values = [struct.unpack("<i", struct.pack("<I", numbers[spells_module.BASE_POINTS + i]))[0] + 1
                      for i in range(3) if numbers[spells_module.EFFECT + i]]
            assert set(values) == {spell["value"]}, spell["id"]
            assert numbers[spells_module.CUMULATIVE_AURA] == 0
            assert all(numbers[column] == 0 for column in spells_module.SPELL_LEVELS)


def test_internal_cooldown_from_the_template(trinkets):
    row = trinkets["mechanics"]["proc_row"]
    assert row["Cooldown"] == 45000 and trinkets["mechanics"]["proc_chance"] == 15


def test_measurement_uses_only_plain_stat_buffs(trinkets):
    effects = trinkets["effects"]
    assert sum(effect.kind == "proc" for effect in effects) >= 10
    assert 37723 not in {effect.entry for effect in effects}, "Incisor Fragment stapelt und zählt nicht"
    assert all(0 < effect.uptime <= 1 for effect in effects)


@pytest.mark.parametrize("locale, directory", [("enUS", DBC), ("deDE", DBC_DE)])
def test_spell_dbc_of_each_locale(trinkets, locale, directory):
    """The new rows with the texts of the locale in its own column, every original row unchanged."""
    new_spells = all_spells(trinkets)
    with tempfile.TemporaryDirectory() as work:
        path = os.path.join(work, "Spell.dbc")
        write_spell_dbc(os.path.join(directory, "Spell.dbc"), path, new_spells, locale)
        rows, text = spells_module.read_dbc_strings(path)
    original = read_dbc("Spell.dbc", directory)
    assert rows[:len(original)] == original
    added = {row[0]: row for row in rows[len(original):]}
    assert sorted(added) == sorted(spell["id"] for spell in new_spells)
    column = spells_module.LOCALE_COLUMN[locale]
    for spell in new_spells:
        row = added[spell["id"]]
        assert text(row[spells_module.NAME + column]) == spell["texts"][spells_module.NAME][locale]
        assert all(not row[spells_module.NAME + i] for i in range(16) if i != column)
        for i, value in enumerate(spell["numbers"]):
            if not any(start <= i < start + 16 for start in spells_module.TEXT_COLUMNS):
                assert row[i] == value, (spell["id"], i)


def test_spell_dbc_refuses_taken_ids(trinkets):
    spell = copy.deepcopy(all_spells(trinkets)[0])
    spell["id"] = 60436
    with tempfile.TemporaryDirectory() as work, pytest.raises(SystemExit, match="schon"):
        write_spell_dbc(os.path.join(DBC, "Spell.dbc"), os.path.join(work, "Spell.dbc"), [spell], "enUS")


def test_wrong_trinket_config_stops_the_generator():
    for change, message in [
            (lambda trinkets: trinkets["groups"]["str_dps"].update(spell_index=10), "Spell-IDs"),
            (lambda trinkets: trinkets["groups"]["str_dps"]["proc"].update(buff="agility"), "trinkets.buffs"),
            (lambda trinkets: trinkets.update(min_level=21), "min_level"),
            (lambda trinkets: trinkets["groups"]["str_dps"]["use"]["buffs"].reverse(), "use.buffs")]:
        config = generate.load_config()
        change(config["trinkets"])
        with pytest.raises(SystemExit, match=message):
            generate.validate(config, [])


def test_menu_text_of_the_trinkets(config):
    assert generate.menu_texts(config, "str_dps_trinkets") == (
        "Strength, damage: trinkets of the Vanguard", "Stärke, Schaden: Schmuckstücke der Vorhut")


def source(name):
    with open(os.path.join(generate.MODULE, "src", name), encoding="utf-8") as code:
        return code.read()


def body(code, signature):
    """The function body that follows the signature, up to the next function at column 0."""
    start = code.index(signature)
    end = code.find("\n}\n", start)
    return code[start:end]


def test_every_conversion_moves_the_cooldowns():
    """Inventory and mail: level change, login, new item and mail all go through these two functions."""
    code = source("HeirloomCore.cpp")
    for function in ("void HeirloomCore::ConvertInventoryItem(", "uint32 HeirloomCore::ConvertMailItems("):
        assert "TransferItemCooldowns(player, oldEntry, newEntry)" in body(code, function), function
    assert "TestCooldownTransfer(player, results)" in body(source("HeirloomMgr.cpp"), "void HeirloomMgr::SelfTest(")


def test_equip_hook_is_registered():
    code = source("HeirloomScripts.cpp")
    assert "PLAYERHOOK_CAN_EQUIP_ITEM" in code and "sHeirloomMgr->CanEquip(" in code
    check = body(source("HeirloomMgr.cpp"), "bool HeirloomMgr::CanEquip(")
    assert "IsOneHandWeapon" in check and "Ihr tragt bereits" in check and "You are already wearing" in check
