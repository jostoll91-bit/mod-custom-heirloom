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
#include <limits>
#include <numeric>
#include <unordered_map>

namespace
{
    // GossipOptionIcon of the core
    constexpr uint32 ICON_CHAT = 0;
    constexpr uint32 ICON_VENDOR = 1;
    constexpr uint32 ICON_TRAINER = 3;
}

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
    _setCost = ReadCost("CustomHeirloom.Vendor");
    _scrollCost = ReadCost("CustomHeirloom.Scrolls");
}

HeirloomCore::Cost HeirloomMgr::ReadCost(std::string const& prefix)
{
    HeirloomCore::Cost cost;
    uint32 const type = sConfigMgr->GetOption<uint32>(prefix + ".CostType", 0);
    cost.Amount = sConfigMgr->GetOption<uint32>(prefix + ".CostAmount", 0);
    cost.Item = sConfigMgr->GetOption<uint32>(prefix + ".CostItem", 0);
    if (type > uint32(HeirloomCore::CostType::Item))
    {
        LOG_ERROR("module.customheirloom", "mod-custom-heirloom: {}.CostType = {} is invalid (0, 1 or 2), the "
            "quartermaster sells nothing of this kind.", prefix, type);
        cost.Valid = false;
        return cost;
    }

    cost.Type = HeirloomCore::CostType(type);
    if (!cost.Amount)
        cost.Type = HeirloomCore::CostType::None;

    return cost;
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

    _setNames.clear();
    for (HeirloomCore::SetRow const& row : HeirloomCore::LoadSetRows())
    {
        _sets[row.Name] = { row.SetId, row.ClassMask, row.MenuEn, row.MenuDe };
        _setNames[row.SetId] = row.Name;
    }

    _variants.clear();
    for (HeirloomCore::VariantRow const& row : HeirloomCore::LoadVariantRows())
    {
        if (!_entriesBySlot.contains(MakeKey(row.SetId, row.Slot)))
        {
            LOG_ERROR("module.customheirloom", "mod-custom-heirloom: variant {} of set {} has no items, left out.",
                row.Name, row.SetId);
            continue;
        }

        _variants[row.SetId].push_back({ row.Slot, row.Name, row.MenuEn, row.MenuDe });
    }

    _enchantGroups.clear();
    std::map<uint32, EnchantGroup> groups;
    for (HeirloomCore::EnchantRow const& row : HeirloomCore::LoadEnchantRows())
    {
        if (!HeirloomCore::HasItemTemplate(row.Item))
        {
            LOG_ERROR("module.customheirloom", "mod-custom-heirloom: scroll {} has no `item_template` row, the "
                "quartermaster leaves it out.", row.Item);
            continue;
        }

        EnchantGroup& group = groups[row.GroupId];
        group.NameEn = row.GroupEn;
        group.NameDe = row.GroupDe;
        group.Scrolls.push_back({ row.Item, row.TextEn, row.TextDe, row.MinLevel });
    }

    for (auto& [groupId, group] : groups)
        _enchantGroups.push_back(std::move(group));

    for (HeirloomCore::Cost const& cost : { _setCost, _scrollCost })
        if (cost.Type == HeirloomCore::CostType::Item && !HeirloomCore::HasItemTemplate(cost.Item))
            LOG_ERROR("module.customheirloom", "mod-custom-heirloom: price item {} does not exist, the quartermaster "
                "cannot sell anything for it.", cost.Item);

    _tiersValid = true;
    LOG_INFO("module.customheirloom", ">> Loaded {} custom heirloom tiers for {} set slots and {} enchantment "
        "scrolls in {} ms", _tierByEntry.size(), _entriesBySlot.size(),
        std::accumulate(_enchantGroups.begin(), _enchantGroups.end(), std::size_t(0),
            [](std::size_t sum, EnchantGroup const& group) { return sum + group.Scrolls.size(); }),
        GetMSTimeDiffToNow(oldMSTime));
}

bool HeirloomMgr::CanEquip(Player* player, Item* item, uint8 slot, bool swap, bool loading) const
{
    if (!IsActive())
        return true;

    uint32 const entry = HeirloomCore::GetEntry(item);
    auto const info = _tierByEntry.find(entry);
    if (info == _tierByEntry.end() || HeirloomCore::IsOneHandWeapon(entry))
        return true;

    Item const* replaced = HeirloomCore::GetEquippedItem(player, HeirloomCore::GetEquipSlot(player, item, slot, swap));
    uint32 worn = 0;
    HeirloomCore::ForEachEquippedItem(player, [&](Item* other, uint8 /*otherSlot*/)
    {
        if (other == item || other == replaced)
            return;

        auto const otherInfo = _tierByEntry.find(HeirloomCore::GetEntry(other));
        if (otherInfo != _tierByEntry.end() && otherInfo->second.SetId == info->second.SetId
            && otherInfo->second.Slot == info->second.Slot)
            worn = HeirloomCore::GetEntry(other);
    });

    if (!worn)
        return true;

    if (!loading)
        HeirloomCore::SendMessage(player,
            Acore::StringFormat("You are already wearing {}. Two pieces of the same heirloom cannot be worn at the same "
                "time.", HeirloomCore::GetItemName(worn, false)),
            Acore::StringFormat("Ihr tragt bereits {}. Zwei Teile desselben Erbstücks können nicht gleichzeitig "
                "angelegt sein.", HeirloomCore::GetItemName(worn, true)));

    return false;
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

    std::size_t scrolls = 0;
    for (EnchantGroup const& group : _enchantGroups)
        scrolls += group.Scrolls.size();

    results.push_back({ scrolls == HeirloomCore::LoadEnchantRows().size(), Acore::StringFormat(
        "Verzauberungsrollen des Quartiermeisters: {} geladen in {} Slots", scrolls, _enchantGroups.size()) });
    for (auto const& [label, cost] : { std::pair{ "Vendor", _setCost }, std::pair{ "Scrolls", _scrollCost } })
        results.push_back({ cost.Valid && (cost.Type != HeirloomCore::CostType::Item
            || HeirloomCore::HasItemTemplate(cost.Item)), Acore::StringFormat("Preis CustomHeirloom.{}: {}", label,
            !cost.Valid ? "CostType ungültig" : cost.Type == HeirloomCore::CostType::None ? "kostenlos"
            : DescribeCost(cost, 1, true) + " je Stück") });
    results.push_back({ IsActive(), IsActive() ? "Modul ist aktiv" : _enabled
        ? "Modul ist inaktiv: Daten waren beim Serverstart ungültig, siehe Log"
        : "Modul ist inaktiv: CustomHeirloom.Enable = 0" });
    return results;
}

HeirloomMgr::CheckResult HeirloomMgr::GiveSet(Player* player, std::string const& name,
    std::string const& variant) const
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

    std::vector<Variant> const& variants = GetVariants(set->second.SetId);
    std::size_t chosen = 0;
    if (!variant.empty())
    {
        while (chosen < variants.size() && variants[chosen].Name != variant)
            ++chosen;

        if (chosen == variants.size())
        {
            if (variants.empty())
                return { false, Acore::StringFormat("{} hat keine Varianten zur Auswahl.", name) };

            std::string text = Acore::StringFormat("Diese Variante gibt es nicht. Varianten für {}:", name);
            for (Variant const& other : variants)
                text += " " + other.Name;

            return { false, text };
        }
    }

    uint32 given = 0;
    uint32 missing = 0;
    for (auto const& [entry, count] : GetSetEntries(set->second.SetId, HeirloomCore::GetLevel(player),
        uint32(chosen)))
    {
        TeachWeaponSkill(player, entry);

        for (uint32 i = 0; i < count; ++i)
            ++(HeirloomCore::GiveItem(player, entry) ? given : missing);
    }

    if (missing)
        return { false, Acore::StringFormat("{}: {} Items erhalten, für {} war kein Platz im Rucksack", name, given,
            missing) };

    return { true, Acore::StringFormat("{}: {} Items erhalten. Was nicht angelegt ist, liegt im Rucksack.", name,
        given) };
}

std::vector<HeirloomMgr::Variant> const& HeirloomMgr::GetVariants(uint32 setId) const
{
    static std::vector<Variant> const none;
    auto const itr = _variants.find(setId);
    return itr != _variants.end() ? itr->second : none;
}

uint32 HeirloomMgr::GetOwnedSlot(uint32 setId, uint32 slot) const
{
    std::vector<Variant> const& variants = GetVariants(setId);
    bool const isVariant = std::any_of(variants.begin(), variants.end(),
        [slot](Variant const& variant) { return variant.Slot == slot; });
    return isVariant ? variants.front().Slot : slot;
}

std::vector<std::pair<uint32, uint32>> HeirloomMgr::GetSetEntries(uint32 setId, uint8 level, uint32 variant) const
{
    std::vector<Variant> const& variants = GetVariants(setId);
    std::map<uint64, uint32> entries;                       // sorted, so that armor comes before the weapons
    bool hasShield = false;
    for (auto const& [key, tiers] : _entriesBySlot)
    {
        if (uint32(key >> 32) != setId)
            continue;

        uint32 const slot = uint32(key);
        if (std::any_of(variants.begin(), variants.end(), [slot](Variant const& other) { return other.Slot == slot; })
            && (variant >= variants.size() || variants[variant].Slot != slot))
            continue;

        uint32 const entry = GetTier(tiers, level).second;
        entries.emplace(key, entry);
        hasShield = hasShield || HeirloomCore::IsShield(entry);
    }

    std::vector<std::pair<uint32, uint32>> result;
    for (auto const& [key, entry] : entries)
        result.emplace_back(entry, !hasShield && HeirloomCore::IsOneHandWeapon(entry) ? 2 : 1);

    return result;
}

std::vector<uint32> HeirloomMgr::GetMissingEntries(Player* player, uint32 setId, uint32 variant) const
{
    std::unordered_map<uint32 /*slot*/, uint32> owned;
    auto const count = [&](uint32 entry)
    {
        auto const itr = _tierByEntry.find(entry);
        if (itr != _tierByEntry.end() && itr->second.SetId == setId)
            ++owned[GetOwnedSlot(setId, itr->second.Slot)];
    };

    HeirloomCore::ForEachInventoryItem(player, [&](Item* item) { count(HeirloomCore::GetEntry(item)); });
    for (uint32 entry : HeirloomCore::GetMailedEntries(player))
        count(entry);

    std::vector<uint32> missing;
    for (auto const& [entry, wanted] : GetSetEntries(setId, HeirloomCore::GetLevel(player), variant))
        for (uint32 i = owned[GetOwnedSlot(setId, _tierByEntry.at(entry).Slot)]; i < wanted; ++i)
            missing.push_back(entry);

    return missing;
}

bool HeirloomMgr::NeedsVariant(uint32 setId, std::vector<uint32> const& missing) const
{
    std::vector<Variant> const& variants = GetVariants(setId);
    return !variants.empty() && std::any_of(missing.begin(), missing.end(), [&](uint32 entry)
    {
        return GetOwnedSlot(setId, _tierByEntry.at(entry).Slot) == variants.front().Slot;
    });
}

std::pair<std::string, uint32> HeirloomMgr::GetSetConfirm(uint32 missing, bool german) const
{
    return GetConfirm(_setCost, missing, german
        ? Acore::StringFormat("{} fehlende Teile anfordern?", missing)
        : Acore::StringFormat("Request {} missing pieces?", missing), german);
}

std::string HeirloomMgr::DescribeCost(HeirloomCore::Cost const& cost, uint32 count, bool german)
{
    uint64 const total = uint64(cost.Amount) * count;
    if (cost.Type == HeirloomCore::CostType::Item)
    {
        std::string const name = HeirloomCore::GetItemName(cost.Item, german);
        return Acore::StringFormat("{}x {}", total, name.empty() ? std::to_string(cost.Item) : name);
    }

    std::string text;
    uint64 const parts[] = { total / 10000, total / 100 % 100, total % 100 };
    char const* const names[2][3] = { { "gold", "silver", "copper" }, { "Gold", "Silber", "Kupfer" } };
    for (std::size_t i = 0; i < std::size(parts); ++i)
        if (parts[i])
            text += Acore::StringFormat("{}{} {}", text.empty() ? "" : " ", parts[i], names[german][i]);

    return text;
}

std::pair<std::string, uint32> HeirloomMgr::GetConfirm(HeirloomCore::Cost const& cost, uint32 count,
    std::string const& question, bool german)
{
    if (cost.Type == HeirloomCore::CostType::None || !count)
        return {};

    // The client shows the money in the box itself and greys out the button if the player has too little
    uint64 const money = cost.Type == HeirloomCore::CostType::Gold ? uint64(cost.Amount) * count : 0;
    std::string const price = Acore::StringFormat(german ? "Preis: {}" : "Price: {}",
        DescribeCost(cost, count, german));
    return { question + "\n" + price, uint32(std::min<uint64>(money, std::numeric_limits<uint32>::max())) };
}

void HeirloomMgr::RefusePayment(Player* player, HeirloomCore::Cost const& cost, uint32 count)
{
    if (!cost.Valid || (cost.Type == HeirloomCore::CostType::Item && !HeirloomCore::HasItemTemplate(cost.Item)))
    {
        HeirloomCore::SendMessage(player, "The price of the quartermaster is set wrong, please tell a game master.",
            "Der Preis beim Quartiermeister ist falsch eingestellt, bitte einem GM Bescheid sagen.");
        return;
    }

    HeirloomCore::SendMessage(player,
        Acore::StringFormat("Not enough to pay: {} needed.", DescribeCost(cost, count, false)),
        Acore::StringFormat("Das reicht nicht: {} nötig.", DescribeCost(cost, count, true)));
}

void HeirloomMgr::ShowQuartermaster(Player* player, Creature* creature) const
{
    HeirloomCore::ClearMenu(player);
    if (!IsActive())
    {
        HeirloomCore::SendMessage(player, "The quartermaster has nothing to give right now.",
            "Der Quartiermeister hat gerade nichts auszugeben.");
        HeirloomCore::CloseMenu(player);
        return;
    }

    bool const german = HeirloomCore::IsGerman(player);
    for (auto const& [setId, name] : _setNames)
    {
        SetInfo const& info = _sets.at(name);
        if (!HeirloomCore::MatchesClass(player, info.ClassMask))
            continue;

        std::vector<uint32> const entries = GetMissingEntries(player, setId, 0);
        uint32 const missing = uint32(entries.size());
        std::string text = german ? info.MenuDe : info.MenuEn;
        if (!missing)
            text += german ? " (vollständig)" : " (complete)";
        else if (german)
            text += Acore::StringFormat(missing == 1 ? " (1 Teil fehlt)" : " ({} Teile fehlen)", missing);
        else
            text += Acore::StringFormat(missing == 1 ? " (1 piece missing)" : " ({} pieces missing)", missing);

        // With a variant to choose the next menu asks for it and shows the price
        auto const [confirm, money] = GetSetConfirm(NeedsVariant(setId, entries) ? 0 : missing, german);
        HeirloomCore::AddMenuItem(player, ICON_VENDOR, text, MENU_SET, setId, confirm, money);
    }

    if (!_enchantGroups.empty())
        HeirloomCore::AddMenuItem(player, ICON_TRAINER, german ? "Verzauberungsrollen" : "Enchantment scrolls",
            MENU_GROUPS, 0);

    HeirloomCore::SendMenu(player, creature, QUARTERMASTER_TEXT);
}

void HeirloomMgr::ShowVariants(Player* player, Creature* creature, uint32 setId) const
{
    HeirloomCore::ClearMenu(player);
    bool const german = HeirloomCore::IsGerman(player);
    std::vector<Variant> const& variants = GetVariants(setId);
    auto const [confirm, money] = GetSetConfirm(uint32(GetMissingEntries(player, setId, 0).size()), german);
    for (std::size_t i = 0; i < variants.size(); ++i)
        HeirloomCore::AddMenuItem(player, ICON_VENDOR, german ? variants[i].MenuDe : variants[i].MenuEn, MENU_VARIANT,
            setId * VARIANT_FACTOR + uint32(i), confirm, money);

    HeirloomCore::AddMenuItem(player, ICON_CHAT, german ? "Zurück" : "Back", MENU_MAIN, 0);
    HeirloomCore::SendMenu(player, creature, VARIANT_TEXT);
}

void HeirloomMgr::ShowEnchantGroups(Player* player, Creature* creature) const
{
    HeirloomCore::ClearMenu(player);
    bool const german = HeirloomCore::IsGerman(player);
    for (std::size_t group = 0; group < _enchantGroups.size(); ++group)
        HeirloomCore::AddMenuItem(player, ICON_TRAINER, german ? _enchantGroups[group].NameDe
            : _enchantGroups[group].NameEn, MENU_PAGE, uint32(group) * PAGE_FACTOR);

    HeirloomCore::AddMenuItem(player, ICON_CHAT, german ? "Zurück" : "Back", MENU_MAIN, 0);
    HeirloomCore::SendMenu(player, creature, QUARTERMASTER_TEXT);
}

void HeirloomMgr::ShowEnchantPage(Player* player, Creature* creature, uint32 group, uint32 page) const
{
    if (group >= _enchantGroups.size())
        return ShowEnchantGroups(player, creature);

    std::vector<Scroll> const& scrolls = _enchantGroups[group].Scrolls;
    uint32 const pages = std::max<uint32>(1, uint32(scrolls.size() + SCROLLS_PER_PAGE - 1) / SCROLLS_PER_PAGE);
    page = std::min(page, pages - 1);

    HeirloomCore::ClearMenu(player);
    bool const german = HeirloomCore::IsGerman(player);
    for (std::size_t i = page * SCROLLS_PER_PAGE; i < std::min<std::size_t>(scrolls.size(),
        (page + 1) * SCROLLS_PER_PAGE); ++i)
    {
        Scroll const& scroll = scrolls[i];
        std::string text = german ? scroll.TextDe : scroll.TextEn;
        if (scroll.MinLevel)
            text += Acore::StringFormat(german ? " (ab Level {})" : " (from level {})", scroll.MinLevel);

        auto const [confirm, money] = GetConfirm(_scrollCost, 1, german
            ? Acore::StringFormat("Rolle kaufen: {}?", text) : Acore::StringFormat("Buy the scroll: {}?", text),
            german);
        HeirloomCore::AddMenuItem(player, ICON_VENDOR, text, MENU_SCROLL, scroll.Item, confirm, money);
    }

    if (page > 0)
        HeirloomCore::AddMenuItem(player, ICON_CHAT, german ? "Vorherige Seite" : "Previous page", MENU_PAGE,
            group * PAGE_FACTOR + page - 1);

    if (page + 1 < pages)
        HeirloomCore::AddMenuItem(player, ICON_CHAT, german ? "Nächste Seite" : "Next page", MENU_PAGE,
            group * PAGE_FACTOR + page + 1);

    HeirloomCore::AddMenuItem(player, ICON_CHAT, german ? "Zurück" : "Back", MENU_GROUPS, 0);
    HeirloomCore::SendMenu(player, creature, QUARTERMASTER_TEXT);
}

void HeirloomMgr::DeliverSet(Player* player, Creature* creature, uint32 setId, Optional<uint32> variant) const
{
    auto const name = _setNames.find(setId);
    if (name == _setNames.end() || !HeirloomCore::MatchesClass(player, _sets.at(name->second).ClassMask))
        return ShowQuartermaster(player, creature);

    if (variant && *variant >= GetVariants(setId).size())
        return ShowQuartermaster(player, creature);

    SetInfo const& info = _sets.at(name->second);
    bool const german = HeirloomCore::IsGerman(player);
    std::string const& menu = german ? info.MenuDe : info.MenuEn;
    std::vector<uint32> const missing = GetMissingEntries(player, setId, variant.value_or(0));
    if (missing.empty())
    {
        HeirloomCore::SendMessage(player, Acore::StringFormat("{}: nothing is missing.", info.MenuEn),
            Acore::StringFormat("{}: Es fehlt nichts.", info.MenuDe));
        return ShowQuartermaster(player, creature);
    }

    if (!variant && NeedsVariant(setId, missing))
        return ShowVariants(player, creature, setId);

    uint32 const count = uint32(missing.size());
    if (!HeirloomCore::CanPay(player, _setCost, count))
    {
        RefusePayment(player, _setCost, count);
        return HeirloomCore::CloseMenu(player);
    }

    for (uint32 entry : missing)
        TeachWeaponSkill(player, entry);

    ObjectGuid const playerGuid = HeirloomCore::GetGuid(player);
    HeirloomCore::Delivery const delivery = HeirloomCore::GiveOrMail(player, creature, missing,
        german ? "Eure Erbstücke" : "Your heirlooms", menu, [playerGuid](bool saved)
        {
            if (!saved)
                LOG_ERROR("module.customheirloom", "mod-custom-heirloom: quartermaster mail to {} was not saved",
                    playerGuid.ToString());
        });
    HeirloomCore::Pay(player, _setCost, count);

    if (delivery.Mailed)
        HeirloomCore::SendMessage(player, Acore::StringFormat("{}: {} pieces received, {} of them by mail "
            "(no room in the backpack).", info.MenuEn, delivery.Given + delivery.Mailed, delivery.Mailed),
            Acore::StringFormat("{}: {} Teile erhalten, {} davon per Post (kein Platz im Rucksack).", info.MenuDe,
                delivery.Given + delivery.Mailed, delivery.Mailed));
    else
        HeirloomCore::SendMessage(player, Acore::StringFormat("{}: {} pieces received.", info.MenuEn, delivery.Given),
            Acore::StringFormat("{}: {} Teile erhalten.", info.MenuDe, delivery.Given));

    HeirloomCore::CloseMenu(player);
}

void HeirloomMgr::SellScroll(Player* player, Creature* creature, uint32 item) const
{
    for (std::size_t group = 0; group < _enchantGroups.size(); ++group)
    {
        std::vector<Scroll> const& scrolls = _enchantGroups[group].Scrolls;
        auto const scroll = std::find_if(scrolls.begin(), scrolls.end(),
            [item](Scroll const& candidate) { return candidate.Item == item; });
        if (scroll == scrolls.end())
            continue;

        uint32 const page = uint32(std::distance(scrolls.begin(), scroll)) / SCROLLS_PER_PAGE;
        if (!HeirloomCore::CanPay(player, _scrollCost, 1))
        {
            RefusePayment(player, _scrollCost, 1);
            return ShowEnchantPage(player, creature, uint32(group), page);
        }

        bool const german = HeirloomCore::IsGerman(player);
        ObjectGuid const playerGuid = HeirloomCore::GetGuid(player);
        HeirloomCore::Delivery const delivery = HeirloomCore::GiveOrMail(player, creature, { item },
            german ? "Eure Verzauberungsrolle" : "Your enchantment scroll", german ? scroll->TextDe : scroll->TextEn,
            [playerGuid](bool saved)
            {
                if (!saved)
                    LOG_ERROR("module.customheirloom", "mod-custom-heirloom: quartermaster mail to {} was not saved",
                        playerGuid.ToString());
            });
        HeirloomCore::Pay(player, _scrollCost, 1);

        if (delivery.Mailed)
            HeirloomCore::SendMessage(player, Acore::StringFormat("Scroll sent by mail (no room in the backpack): {}",
                scroll->TextEn), Acore::StringFormat("Rolle per Post verschickt (kein Platz im Rucksack): {}",
                scroll->TextDe));
        else
            HeirloomCore::SendMessage(player, Acore::StringFormat("Scroll received: {}", scroll->TextEn),
                Acore::StringFormat("Rolle erhalten: {}", scroll->TextDe));

        return ShowEnchantPage(player, creature, uint32(group), page);
    }

    ShowEnchantGroups(player, creature);
}

void HeirloomMgr::SelectQuartermaster(Player* player, Creature* creature, uint32 sender, uint32 action) const
{
    if (!IsActive())
        return ShowQuartermaster(player, creature);

    switch (sender)
    {
        case MENU_SET:
            return DeliverSet(player, creature, action, {});
        case MENU_VARIANT:
            return DeliverSet(player, creature, action / VARIANT_FACTOR, action % VARIANT_FACTOR);
        case MENU_GROUPS:
            return ShowEnchantGroups(player, creature);
        case MENU_PAGE:
            return ShowEnchantPage(player, creature, action / PAGE_FACTOR, action % PAGE_FACTOR);
        case MENU_SCROLL:
            return SellScroll(player, creature, action);
        default:
            return ShowQuartermaster(player, creature);
    }
}

void HeirloomMgr::Update()
{
    HeirloomCore::ProcessCommitCallbacks();
}

void HeirloomMgr::TestCooldownTransfer(Player* player, std::vector<CheckResult>& results) const
{
    TierList const* tiers = nullptr;
    for (auto const& [key, list] : _entriesBySlot)
    {
        if (list.size() >= 2 && HeirloomCore::GetUseSpell(list.front().second)
            && HeirloomCore::GetUseSpell(list.back().second))
        {
            tiers = &list;
            break;
        }
    }

    if (!tiers)
    {
        results.push_back({ true, "Abklingzeit beim Stufenwechsel: übersprungen, kein Teil mit On-Use" });
        return;
    }

    uint32 const oldEntry = tiers->front().second;
    uint32 const newEntry = tiers->back().second;
    uint32 const oldSpell = HeirloomCore::GetUseSpell(oldEntry);
    uint32 const newSpell = HeirloomCore::GetUseSpell(newEntry);
    if (!HeirloomCore::IsUseSpellReady(player, oldEntry) || !HeirloomCore::IsUseSpellReady(player, newEntry))
    {
        results.push_back({ true, "Abklingzeit beim Stufenwechsel: übersprungen, ein On-Use-Schmuckstück klingt "
            "gerade ab (auch die 20-s-Sperre). Nach dem Ablauf wiederholen." });
        return;
    }

    if (!HeirloomCore::StartUseCooldown(player, oldEntry))
    {
        results.push_back({ false, Acore::StringFormat("Abklingzeit von {} ließ sich nicht starten", oldEntry) });
        return;
    }

    HeirloomCore::Cooldown const before = HeirloomCore::GetCooldown(player, oldSpell);
    HeirloomCore::TransferItemCooldowns(player, oldEntry, newEntry);
    HeirloomCore::Cooldown const after = HeirloomCore::GetCooldown(player, newSpell);
    HeirloomCore::Cooldown const left = HeirloomCore::GetCooldown(player, oldSpell);

    // Both values are read within the same world update, a second is plenty
    bool const moved = before.Remaining && after.Remaining <= before.Remaining
        && after.Remaining + 1000 >= before.Remaining && !left.Remaining;
    bool const category = !before.CategoryId || (after.CategoryId == before.CategoryId && after.CategoryRemaining
        && after.CategoryRemaining + 1000 >= before.CategoryRemaining);
    results.push_back({ moved && category, Acore::StringFormat("Abklingzeit beim Stufenwechsel: Zauber {} ({} ms, "
        "Kategorie {} {} ms) -> Zauber {} ({} ms, Kategorie {} {} ms), beim alten Zauber {} ms übrig", oldSpell,
        before.Remaining, before.CategoryId, before.CategoryRemaining, newSpell, after.Remaining, after.CategoryId,
        after.CategoryRemaining, left.Remaining) });

    HeirloomCore::ClearCooldown(player, newSpell);
    HeirloomCore::ClearCooldown(player, oldSpell);
    results.push_back({ HeirloomCore::IsUseSpellReady(player, oldEntry)
        && HeirloomCore::IsUseSpellReady(player, newEntry), "Test-Abklingzeiten wieder entfernt" });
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

    TestCooldownTransfer(player, results);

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
