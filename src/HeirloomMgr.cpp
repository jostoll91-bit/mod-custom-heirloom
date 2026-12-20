/*
 * This file is part of the AzerothCore Project. See AUTHORS file for Copyright information
 *
 * This program is free software; you can redistribute it and/or modify it
 * under the terms of the GNU General Public License as published by the
 * Free Software Foundation; either version 2 of the License, or (at your
 * option) any later version.
 *
 * This program is distributed in the hope that it will be useful, but WITHOUT
 * ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
 * FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for
 * more details.
 *
 * You should have received a copy of the GNU General Public License along
 * with this program. If not, see <http://www.gnu.org/licenses/>.
 */

#include "HeirloomMgr.h"
#include "Config.h"
#include "HeirloomCore.h"
#include "Log.h"
#include "StringFormat.h"
#include "Timer.h"
#include <algorithm>

HeirloomMgr* HeirloomMgr::instance()
{
    static HeirloomMgr instance;
    return &instance;
}

void HeirloomMgr::LoadConfig()
{
    _enabled = sConfigMgr->GetOption<bool>("CustomHeirloom.Enable", true);
    _upgradeOnLevelChange = sConfigMgr->GetOption<bool>("CustomHeirloom.UpgradeOnLevelChange", true);
    _upgradeOnLogin = sConfigMgr->GetOption<bool>("CustomHeirloom.UpgradeOnLogin", true);
    _includeMail = sConfigMgr->GetOption<bool>("CustomHeirloom.IncludeMail", true);
    _allowDowngrade = sConfigMgr->GetOption<bool>("CustomHeirloom.AllowDowngrade", true);
    _announce = sConfigMgr->GetOption<bool>("CustomHeirloom.Announce", true);
    _teachWeaponSkill = sConfigMgr->GetOption<bool>("CustomHeirloom.TeachWeaponSkill", true);
    _debug = sConfigMgr->GetOption<bool>("CustomHeirloom.Debug", false);
}

void HeirloomMgr::LoadTiers()
{
    uint32 oldMSTime = getMSTime();

    _tiersValid = false;
    _tierByEntry.clear();
    _entriesBySlot.clear();
    _sets.clear();

    std::vector<HeirloomCore::TierRow> const rows = HeirloomCore::LoadTierRows();
    if (rows.empty())
    {
        LOG_ERROR("module.customheirloom", "mod-custom-heirloom: table `mod_custom_heirloom_tier` is empty or missing, "
            "the module stays inactive.");
        return;
    }

    bool valid = true;
    for (HeirloomCore::TierRow const& row : rows)
    {
        if (!HeirloomCore::HasItemTemplate(row.Entry))
        {
            LOG_ERROR("module.customheirloom", "mod-custom-heirloom: item {} has no `item_template` row.", row.Entry);
            valid = false;
        }

        if (!HeirloomCore::HasItemDbc(row.Entry))
        {
            LOG_ERROR("module.customheirloom", "mod-custom-heirloom: item {} has no `item_dbc` row.", row.Entry);
            valid = false;
        }

        TierInfo info;
        info.SetId = row.SetId;
        info.Slot = row.Slot;
        info.TierLevel = row.TierLevel;
        _entriesBySlot[MakeKey(info.SetId, info.Slot)].emplace_back(info.TierLevel, row.Entry);
        _tierByEntry.emplace(row.Entry, info);
    }

    if (!valid)
    {
        LOG_ERROR("module.customheirloom", "mod-custom-heirloom: invalid data, the module stays inactive.");
        return;
    }

    for (HeirloomCore::SetRow const& row : HeirloomCore::LoadSetRows())
        _sets[row.Name] = { row.SetId, row.ClassMask };

    _tiersValid = true;
    LOG_INFO("module.customheirloom", ">> Loaded {} custom heirloom tiers for {} set slots in {} ms",
        _tierByEntry.size(), _entriesBySlot.size(), GetMSTimeDiffToNow(oldMSTime));
}

HeirloomMgr::TierList::value_type const& HeirloomMgr::GetTier(TierList const& tiers, uint8 level)
{
    auto itr = std::upper_bound(tiers.begin(), tiers.end(), level,
        [](uint8 value, TierList::value_type const& tier) { return value < tier.first; });
    if (itr != tiers.begin())
        --itr;

    return *itr;
}

uint32 HeirloomMgr::GetNewEntry(uint32 entry, uint8 level) const
{
    auto const current = _tierByEntry.find(entry);
    if (current == _tierByEntry.end())
        return 0;

    TierInfo const& info = current->second;
    auto const& [tierLevel, tierEntry] = GetTier(_entriesBySlot.at(MakeKey(info.SetId, info.Slot)), level);
    if (tierEntry == entry || (tierLevel < info.TierLevel && !_allowDowngrade))
        return 0;

    return tierEntry;
}

void HeirloomMgr::ConvertInventoryItem(Player* player, Item* item, uint32 newEntry) const
{
    if (_debug)
        LOG_INFO("module.customheirloom", "mod-custom-heirloom: {} level {}: item {} {} -> {} (bag {}, slot {})",
            HeirloomCore::Describe(player), HeirloomCore::GetLevel(player), HeirloomCore::Describe(item),
            HeirloomCore::GetEntry(item), newEntry, HeirloomCore::GetBagSlot(item), HeirloomCore::GetSlot(item));

    HeirloomCore::ConvertInventoryItem(player, item, newEntry);
}

uint32 HeirloomMgr::UpdateInventory(Player* player) const
{
    uint8 const level = HeirloomCore::GetLevel(player);
    uint32 changed = 0;

    HeirloomCore::ForEachInventoryItem(player, [&](Item* item)
    {
        if (uint32 newEntry = GetNewEntry(HeirloomCore::GetEntry(item), level))
        {
            ConvertInventoryItem(player, item, newEntry);
            ++changed;
        }
    });

    return changed;
}

uint32 HeirloomMgr::UpdateMail(Player* player) const
{
    uint8 const level = HeirloomCore::GetLevel(player);

    return HeirloomCore::ConvertMailItems(player, [&](Item const* item, uint32 mailId)
    {
        uint32 const entry = HeirloomCore::GetEntry(item);
        uint32 const newEntry = GetNewEntry(entry, level);
        if (newEntry && _debug)
            LOG_INFO("module.customheirloom", "mod-custom-heirloom: {} level {}: item {} {} -> {} (mail {})",
                HeirloomCore::Describe(player), level, HeirloomCore::Describe(item), entry, newEntry, mailId);

        return newEntry;
    });
}

void HeirloomMgr::UpdatePlayer(Player* player)
{
    HeirloomCore::Vitals const vitals = HeirloomCore::GetVitals(player);

    uint32 changed = UpdateInventory(player);
    if (changed)
    {
        HeirloomCore::RestoreVitals(player, vitals);
        HeirloomCore::SaveInventory(player);
    }

    if (_includeMail)
        changed += UpdateMail(player);

    if (!changed || !_announce)
        return;

    uint8 const level = HeirloomCore::GetLevel(player);
    HeirloomCore::SendMessage(player, Acore::StringFormat("Heirlooms adjusted to level {}: {}", level, changed),
        Acore::StringFormat("Erbstücke an Stufe {} angepasst: {}", level, changed));
}

void HeirloomMgr::UpdateInventoryItem(Player* player, Item* item)
{
    if (!item)
        return;

    if (uint32 newEntry = GetNewEntry(HeirloomCore::GetEntry(item), HeirloomCore::GetLevel(player)))
        ConvertInventoryItem(player, item, newEntry);
}

void HeirloomMgr::TeachWeaponSkill(Player* player, Item const* item) const
{
    if (item)
        TeachWeaponSkill(player, HeirloomCore::GetEntry(item));
}

void HeirloomMgr::TeachWeaponSkill(Player* player, uint32 entry) const
{
    if (!_teachWeaponSkill || !_tierByEntry.contains(entry))
        return;

    HeirloomCore::LearnedSkill const learned = HeirloomCore::LearnWeaponSkill(player, entry);
    if (learned.SpellId && _debug)
        LOG_INFO("module.customheirloom", "mod-custom-heirloom: {} learned spell {} (skill {}) for item {}",
            HeirloomCore::Describe(player), learned.SpellId, learned.SkillId, entry);
}

void HeirloomMgr::TeachWeaponSkills(Player* player) const
{
    if (_teachWeaponSkill)
        HeirloomCore::ForEachInventoryItem(player, [&](Item* item) { TeachWeaponSkill(player, item); });
}

std::vector<HeirloomMgr::CheckResult> HeirloomMgr::Check() const
{
    std::vector<CheckResult> results;
    std::vector<HeirloomCore::TierRow> const rows = HeirloomCore::LoadTierRows();
    results.push_back({ !rows.empty(),
        Acore::StringFormat("Zuordnungstabelle mod_custom_heirloom_tier: {} Einträge", rows.size()) });
    if (rows.empty())
        return results;

    auto const report = [&results](std::string const& table, std::vector<uint32> const& missing)
    {
        std::string text = table + (missing.empty() ? ": vollständig" :
            Acore::StringFormat(": {} Einträge fehlen:", missing.size()));
        for (std::size_t i = 0; i < std::min<std::size_t>(missing.size(), 5); ++i)
            text += Acore::StringFormat(" {}", missing[i]);

        if (missing.size() > 5)
            text += " ...";

        results.push_back({ missing.empty(), text });
    };

    std::vector<uint32> noTemplate;
    std::vector<uint32> noDbc;
    std::vector<uint32> notLoaded;
    for (HeirloomCore::TierRow const& row : rows)
    {
        if (!HeirloomCore::HasItemTemplate(row.Entry))
            noTemplate.push_back(row.Entry);

        if (!HeirloomCore::HasItemDbc(row.Entry))
            noDbc.push_back(row.Entry);

        if (!_tierByEntry.contains(row.Entry))
            notLoaded.push_back(row.Entry);
    }

    report("item_template (Datenbank)", HeirloomCore::FindTiersWithoutItemTemplateRow());
    report("item_dbc (Datenbank)", HeirloomCore::FindTiersWithoutItemDbcRow());
    report("item_template (im Server geladen)", noTemplate);
    report("item_dbc (im Server geladen)", noDbc);
    report("Zuordnungstabelle (im Server geladen)", notLoaded);
    results.push_back({ IsActive(), IsActive() ? "Modul ist aktiv" : _enabled
        ? "Modul ist inaktiv: Daten waren beim Serverstart ungültig, siehe Log"
        : "Modul ist inaktiv: CustomHeirloom.Enable = 0" });
    return results;
}

HeirloomMgr::CheckResult HeirloomMgr::GiveSet(Player* player, std::string const& name) const
{
    if (!IsActive())
        return { false, "Modul ist inaktiv, siehe .heirloom check" };

    auto const set = _sets.find(name);
    if (set == _sets.end() || !HeirloomCore::MatchesClass(player, set->second.ClassMask))
    {
        std::string text = set != _sets.end() ? "Dieses Set ist für eine andere Klasse." :
            name.empty() ? "Bitte ein Set angeben." : "Dieses Set gibt es nicht.";
        text += " Sets für diese Klasse:";
        for (auto const& [other, info] : _sets)
            if (HeirloomCore::MatchesClass(player, info.ClassMask))
                text += " " + other;

        return { false, text };
    }

    uint8 const level = HeirloomCore::GetLevel(player);
    std::map<uint64, uint32> entries;                       // sorted, so that armor comes before the weapons
    bool hasShield = false;
    for (auto const& [key, tiers] : _entriesBySlot)
    {
        if (uint32(key >> 32) != set->second.SetId)
            continue;

        uint32 const entry = GetTier(tiers, level).second;
        entries.emplace(key, entry);
        hasShield = hasShield || HeirloomCore::IsShield(entry);
    }

    uint32 given = 0;
    uint32 missing = 0;
    for (auto const& [key, entry] : entries)
    {
        TeachWeaponSkill(player, entry);

        uint32 const count = !hasShield && HeirloomCore::IsOneHandWeapon(entry) ? 2 : 1;
        for (uint32 i = 0; i < count; ++i)
            ++(HeirloomCore::GiveItem(player, entry) ? given : missing);
    }

    if (missing)
        return { false, Acore::StringFormat("{}: {} Items erhalten, für {} war kein Platz im Rucksack", name, given,
            missing) };

    return { true, Acore::StringFormat("{}: {} Items erhalten. Was nicht angelegt ist, liegt im Rucksack.", name,
        given) };
}

void HeirloomMgr::Update()
{
    HeirloomCore::ProcessCommitCallbacks();
}

void HeirloomMgr::SelfTest(Player* player, SelfTestFunction const& finished)
{
    auto const refuse = [&](std::string const& reason) { finished(player, { { false, reason } }); };

    if (!_tiersValid)
        return refuse("Daten ungültig, zuerst .heirloom check ausführen");

    if (_selfTestRunning)
        return refuse("Nicht möglich: Es läuft schon ein Selbsttest");

    if (!HeirloomCore::CanSelfTest(player))
        return refuse("Nicht möglich: Der Charakter muss leben und außerhalb des Kampfes sein");

    // The first slot with an empty equipment slot, so that the worn gear stays untouched
    uint64 key = 0;
    TierList const* tiers = nullptr;
    for (auto const& [slotKey, list] : _entriesBySlot)
    {
        if (list.size() < 2 || (tiers && slotKey > key)
            || !HeirloomCore::HasFreeArmorSlot(player, list.front().second))
            continue;

        key = slotKey;
        tiers = &list;
    }

    if (!tiers)
        return refuse("Nicht möglich: Bitte ein Rüstungsteil ablegen (z. B. den Umhang) und erneut ausführen");

    uint8 const oldLevel = tiers->front().first;
    uint32 const oldEntry = tiers->front().second;
    uint8 const newLevel = tiers->back().first;
    uint32 const newEntry = tiers->back().second;

    HeirloomCore::Vitals const vitals = HeirloomCore::GetVitals(player);
    HeirloomCore::Bonuses const bonusesBefore = HeirloomCore::GetItemBonuses(player);
    int32 const staminaBefore = HeirloomCore::GetEnchantmentStamina(player);

    auto const bonusesMatch = [&](uint32 entry)
    {
        HeirloomCore::Bonuses expected = HeirloomCore::GetTemplateBonuses(entry);
        for (std::size_t i = 0; i < expected.size(); ++i)
            expected[i] += bonusesBefore[i];

        return HeirloomCore::GetItemBonuses(player) == expected;
    };

    Item* item = HeirloomCore::EquipTestItem(player, oldEntry);
    if (!item)
        return refuse(Acore::StringFormat("Test-Item {} konnte nicht erzeugt werden", oldEntry));

    std::vector<CheckResult> results;
    uint32 const itemGuid = HeirloomCore::GetGuidLow(item);
    results.push_back({ bonusesMatch(oldEntry),
        Acore::StringFormat("Test-Item {} (Stufe {}) erzeugt und angelegt", oldEntry, oldLevel) });

    // Saved before and after the conversion like a real item: first a new row, then an update of it
    CharacterDatabaseTransaction const saving = HeirloomCore::BeginTransaction();
    HeirloomCore::SaveTestItem(player, item, saving);

    auto const enchanted = [&]()
    {
        return HeirloomCore::HasTestEnchantment(item)
            && HeirloomCore::GetEnchantmentStamina(player) == staminaBefore + HeirloomCore::TEST_ENCHANTMENT_STAMINA;
    };

    HeirloomCore::EnchantTestItem(player, item);
    results.push_back({ enchanted(),
        Acore::StringFormat("Test-Item verzaubert (+{} Ausdauer)", HeirloomCore::TEST_ENCHANTMENT_STAMINA) });

    ConvertInventoryItem(player, item, newEntry);
    results.push_back({ HeirloomCore::GetEntry(item) == newEntry && bonusesMatch(newEntry),
        Acore::StringFormat("Auf {} (Stufe {}) umgewandelt, Werte der neuen Stufe sind angewendet", newEntry,
            newLevel) });
    results.push_back({ enchanted(), "Verzauberung ist nach der Umwandlung noch da und wirkt" });
    HeirloomCore::SaveTestItem(player, item, saving);

    uint32 owned = 0;
    HeirloomCore::ForEachInventoryItem(player, [&](Item* other)
    {
        if (HeirloomCore::GetGuidLow(other) == itemGuid)
            ++owned;
    });

    // Removed at once, so that the player cannot move, trade or mail it while the database works
    CharacterDatabaseTransaction const deleting = HeirloomCore::BeginTransaction();
    HeirloomCore::DestroyTestItem(player, item, deleting);
    HeirloomCore::RestoreVitals(player, vitals);
    results.push_back({ HeirloomCore::GetItemBonuses(player) == bonusesBefore
        && HeirloomCore::GetEnchantmentStamina(player) == staminaBefore,
        "Test-Item abgelegt, Werte des Charakters wie vorher" });

    _selfTestRunning = true;
    ObjectGuid const playerGuid = HeirloomCore::GetGuid(player);
    HeirloomCore::CommitTransaction(saving, [=, this](bool saved) mutable
    {
        uint32 const storedEntry = HeirloomCore::GetStoredEntry(itemGuid);
        results.push_back({ saved && storedEntry == newEntry,
            Acore::StringFormat("item_instance: Item {} hat den Eintrag {} (erwartet {})", itemGuid, storedEntry,
                newEntry) });

        uint32 const rows = HeirloomCore::CountStoredItems(playerGuid, itemGuid, oldEntry, newEntry);
        results.push_back({ owned == 1 && rows == 1,
            Acore::StringFormat("Keine Duplikate: {}x im Inventar, {}x in item_instance (erwartet 1 und 1)", owned,
                rows) });

        HeirloomCore::CommitTransaction(deleting, [=, this](bool deleted) mutable
        {
            results.push_back({ deleted && !HeirloomCore::GetStoredEntry(itemGuid),
                "Test-Item aus der Datenbank gelöscht" });
            _selfTestRunning = false;
            finished(HeirloomCore::FindPlayer(playerGuid), results);
        });
    });
}
