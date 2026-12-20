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
#include "Bag.h"
#include "Chat.h"
#include "Config.h"
#include "DBCStores.h"
#include "DatabaseEnv.h"
#include "Item.h"
#include "Log.h"
#include "Mail.h"
#include "ObjectMgr.h"
#include "Player.h"
#include "SpellInfo.h"
#include "SpellMgr.h"
#include "Timer.h"
#include "WorldSession.h"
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

    QueryResult result = WorldDatabase.Query("SELECT `entry`, `set_id`, `slot`, `tier_level` "
        "FROM `mod_custom_heirloom_tier` ORDER BY `set_id`, `slot`, `tier_level`");
    if (!result)
    {
        LOG_ERROR("module.customheirloom", "mod-custom-heirloom: table `mod_custom_heirloom_tier` is empty or missing, "
            "the module stays inactive.");
        return;
    }

    bool valid = true;
    do
    {
        Field* fields = result->Fetch();
        uint32 entry = fields[0].Get<uint32>();

        TierInfo info;
        info.SetId = fields[1].Get<uint32>();
        info.Slot = fields[2].Get<uint8>();
        info.TierLevel = fields[3].Get<uint8>();

        if (!sObjectMgr->GetItemTemplate(entry))
        {
            LOG_ERROR("module.customheirloom", "mod-custom-heirloom: item {} has no `item_template` row.", entry);
            valid = false;
        }

        if (!sItemStore.LookupEntry(entry))
        {
            LOG_ERROR("module.customheirloom", "mod-custom-heirloom: item {} has no `item_dbc` row.", entry);
            valid = false;
        }

        _entriesBySlot[MakeKey(info.SetId, info.Slot)].emplace_back(info.TierLevel, entry);
        _tierByEntry.emplace(entry, info);
    } while (result->NextRow());

    if (!valid)
    {
        LOG_ERROR("module.customheirloom", "mod-custom-heirloom: invalid data, the module stays inactive.");
        return;
    }

    _tiersValid = true;
    LOG_INFO("module.customheirloom", ">> Loaded {} custom heirloom tiers for {} set slots in {} ms",
        _tierByEntry.size(), _entriesBySlot.size(), GetMSTimeDiffToNow(oldMSTime));
}

uint32 HeirloomMgr::GetNewEntry(uint32 entry, uint8 level) const
{
    auto const current = _tierByEntry.find(entry);
    if (current == _tierByEntry.end())
        return 0;

    TierInfo const& info = current->second;
    TierList const& tiers = _entriesBySlot.at(MakeKey(info.SetId, info.Slot));

    // Highest tier that is not above the level. Below the first tier the item stays on the first one.
    auto itr = std::upper_bound(tiers.begin(), tiers.end(), level,
        [](uint8 value, TierList::value_type const& tier) { return value < tier.first; });
    if (itr != tiers.begin())
        --itr;

    if (itr->second == entry || (itr->first < info.TierLevel && !_allowDowngrade))
        return 0;

    return itr->second;
}

// The item keeps its guid, so enchantments, gems, binding and everything else stored by guid stays untouched.
// The core does the same when it wraps and unwraps gifts.
void HeirloomMgr::Convert(Item* item, uint32 newEntry)
{
    uint32 const oldMaxDurability = item->GetUInt32Value(ITEM_FIELD_MAXDURABILITY);
    uint32 const oldDurability = item->GetUInt32Value(ITEM_FIELD_DURABILITY);

    item->SetEntry(newEntry);

    uint32 const maxDurability = item->GetTemplate()->MaxDurability;
    uint32 const durability = oldMaxDurability ? maxDurability * oldDurability / oldMaxDurability : maxDurability;
    item->SetUInt32Value(ITEM_FIELD_MAXDURABILITY, maxDurability);
    item->SetUInt32Value(ITEM_FIELD_DURABILITY, durability);
}

void HeirloomMgr::ConvertInventoryItem(Player* player, Item* item, uint32 newEntry) const
{
    if (_debug)
        LOG_INFO("module.customheirloom", "mod-custom-heirloom: {} ({}) level {}: item {} {} -> {} (bag {}, slot {})",
            player->GetName(), player->GetGUID().ToString(), player->GetLevel(), item->GetGUID().ToString(),
            item->GetEntry(), newEntry, item->GetBagSlot(), item->GetSlot());

    // The old bonuses have to be removed while the item still has its old entry
    bool const equipped = item->IsEquipped();
    if (equipped)
        player->_ApplyItemMods(item, item->GetSlot(), false);

    Convert(item, newEntry);

    if (equipped)
    {
        player->_ApplyItemMods(item, item->GetSlot(), true);
        player->SetVisibleItemSlot(item->GetSlot(), item);
    }

    item->SetState(ITEM_CHANGED, player);

    if (player->IsInWorld())
        item->SendUpdateToPlayer(player);
}

template<typename Function>
void HeirloomMgr::ForEachInventoryItem(Player* player, Function&& function)
{
    // Equipment, backpack, bank and the bag slots of both are contiguous and end where the buyback slots start
    for (uint8 slot = EQUIPMENT_SLOT_START; slot < BUYBACK_SLOT_START; ++slot)
    {
        Item* item = player->GetItemByPos(INVENTORY_SLOT_BAG_0, slot);
        if (!item)
            continue;

        function(item);

        if (Bag* bag = item->ToBag())
            for (uint32 bagSlot = 0; bagSlot < bag->GetBagSize(); ++bagSlot)
                if (Item* bagItem = bag->GetItemByPos(uint8(bagSlot)))
                    function(bagItem);
    }
}

uint32 HeirloomMgr::UpdateInventory(Player* player) const
{
    uint8 const level = player->GetLevel();
    uint32 changed = 0;

    ForEachInventoryItem(player, [&](Item* item)
    {
        if (uint32 newEntry = GetNewEntry(item->GetEntry(), level))
        {
            ConvertInventoryItem(player, item, newEntry);
            ++changed;
        }
    });

    return changed;
}

uint32 HeirloomMgr::UpdateMail(Player* player) const
{
    uint8 const level = player->GetLevel();
    uint32 changed = 0;

    CharacterDatabaseTransaction trans = CharacterDatabase.BeginTransaction();
    for (Mail* mail : player->GetMails())
    {
        if (mail->state == MAIL_STATE_DELETED)
            continue;

        for (MailItemInfo& info : mail->items)
        {
            Item* item = player->GetMItem(info.item_guid);
            if (!item)
                continue;

            uint32 newEntry = GetNewEntry(item->GetEntry(), level);
            if (!newEntry)
                continue;

            if (_debug)
                LOG_INFO("module.customheirloom", "mod-custom-heirloom: {} ({}) level {}: item {} {} -> {} (mail {})",
                    player->GetName(), player->GetGUID().ToString(), level, item->GetGUID().ToString(),
                    item->GetEntry(), newEntry, mail->messageID);

            Convert(item, newEntry);
            info.item_template = newEntry;

            // Mailed items are outside the inventory save queue and may still carry the sender as owner in memory
            item->SetOwnerGUID(player->GetGUID());
            item->SetState(ITEM_CHANGED);
            item->SaveToDB(trans);
            ++changed;
        }
    }

    if (changed)
        CharacterDatabase.CommitTransaction(trans);

    return changed;
}

void HeirloomMgr::UpdatePlayer(Player* player)
{
    // Removing the old bonuses lowers the maximum for a moment and would cut current health and mana
    bool const restore = player->IsAlive();
    bool const fullHealth = player->IsFullHealth();
    bool const fullMana = player->GetPower(POWER_MANA) == player->GetMaxPower(POWER_MANA);
    uint32 const health = player->GetHealth();
    uint32 const mana = player->GetPower(POWER_MANA);

    uint32 changed = UpdateInventory(player);
    if (changed)
    {
        if (restore)
        {
            player->SetHealth(fullHealth ? player->GetMaxHealth() : std::min(health, player->GetMaxHealth()));
            player->SetPower(POWER_MANA,
                fullMana ? player->GetMaxPower(POWER_MANA) : std::min(mana, player->GetMaxPower(POWER_MANA)));
        }

        CharacterDatabaseTransaction trans = CharacterDatabase.BeginTransaction();
        player->SaveInventoryAndGoldToDB(trans);
        CharacterDatabase.CommitTransaction(trans);
    }

    if (_includeMail)
        changed += UpdateMail(player);

    if (!changed || !_announce)
        return;

    ChatHandler handler(player->GetSession());
    if (player->GetSession()->GetSessionDbLocaleIndex() == LOCALE_deDE)
        handler.PSendSysMessage("Erbstücke an Stufe {} angepasst: {}", player->GetLevel(), changed);
    else
        handler.PSendSysMessage("Heirlooms adjusted to level {}: {}", player->GetLevel(), changed);
}

void HeirloomMgr::UpdateInventoryItem(Player* player, Item* item)
{
    if (!item)
        return;

    if (uint32 newEntry = GetNewEntry(item->GetEntry(), player->GetLevel()))
        ConvertInventoryItem(player, item, newEntry);
}

void HeirloomMgr::TeachWeaponSkill(Player* player, Item const* item) const
{
    if (!_teachWeaponSkill || !item || !_tierByEntry.contains(item->GetEntry()))
        return;

    ItemTemplate const* proto = item->GetTemplate();
    if (!proto->IsWeapon() && (proto->Class != ITEM_CLASS_ARMOR || proto->SubClass != ITEM_SUBCLASS_ARMOR_SHIELD))
        return;

    if (!(proto->AllowableClass & player->getClassMask()))
        return;

    uint32 const skill = proto->GetSkill();
    if (!skill || player->HasSkill(skill) || !GetSkillRaceClassInfo(skill, player->getRace(), player->getClass()))
        return;

    // Every weapon skill has exactly one proficiency spell. Learning it also adds the skill.
    for (SkillLineAbilityEntry const* ability : GetSkillLineAbilitiesBySkillLine(skill))
    {
        if (ability->ClassMask && !(ability->ClassMask & player->getClassMask()))
            continue;

        SpellInfo const* spellInfo = sSpellMgr->GetSpellInfo(ability->Spell);
        if (!spellInfo || !spellInfo->HasEffect(SPELL_EFFECT_PROFICIENCY))
            continue;

        player->learnSpell(spellInfo->Id);

        if (_debug)
            LOG_INFO("module.customheirloom", "mod-custom-heirloom: {} ({}) learned spell {} (skill {}) for item {}",
                player->GetName(), player->GetGUID().ToString(), spellInfo->Id, skill, item->GetEntry());

        return;
    }
}

void HeirloomMgr::TeachWeaponSkills(Player* player) const
{
    if (_teachWeaponSkill)
        ForEachInventoryItem(player, [&](Item* item) { TeachWeaponSkill(player, item); });
}
