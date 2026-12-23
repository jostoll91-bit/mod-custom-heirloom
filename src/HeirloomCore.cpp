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

#include "HeirloomCore.h"
#include "AsyncCallbackProcessor.h"
#include "Bag.h"
#include "Chat.h"
#include "Creature.h"
#include "DBCStores.h"
#include "DatabaseEnv.h"
#include "GameTime.h"
#include "Item.h"
#include "Mail.h"
#include "ObjectAccessor.h"
#include "ObjectMgr.h"
#include "Player.h"
#include "ScriptedGossip.h"
#include "SpellHistory.h"
#include "SpellInfo.h"
#include "SpellMgr.h"
#include "StringFormat.h"
#include "WorldSession.h"
#include <algorithm>
#include <cmath>
#include <limits>
#include <utility>

namespace
{
    // SpellItemEnchantment.dbc: "+10 Stamina", no level, skill or condition
    constexpr uint32 TEST_ENCHANTMENT = 361;

    AsyncCallbackProcessor<TransactionCallback> commitCallbacks;

    // The item keeps its guid, so enchantments, gems, binding and everything else stored by guid stays untouched.
    // The core does the same when it wraps and unwraps gifts.
    void ChangeEntry(Item* item, uint32 newEntry)
    {
        uint32 const oldMaxDurability = item->GetUInt32Value(ITEM_FIELD_MAXDURABILITY);
        uint32 const oldDurability = item->GetUInt32Value(ITEM_FIELD_DURABILITY);

        item->SetEntry(newEntry);

        uint32 const maxDurability = item->GetTemplate()->MaxDurability;
        uint32 const durability = oldMaxDurability ? maxDurability * oldDurability / oldMaxDurability : maxDurability;
        item->SetUInt32Value(ITEM_FIELD_MAXDURABILITY, maxDurability);
        item->SetUInt32Value(ITEM_FIELD_DURABILITY, durability);
    }

    std::vector<uint32> ReadEntries(QueryResult result)
    {
        std::vector<uint32> entries;
        if (!result)
            return entries;

        do
            entries.push_back(result->Fetch()[0].Get<uint32>());
        while (result->NextRow());

        return entries;
    }
}

CharacterDatabaseTransaction HeirloomCore::BeginTransaction()
{
    return CharacterDatabase.BeginTransaction();
}

void HeirloomCore::CommitTransaction(CharacterDatabaseTransaction trans, CommitFunction afterCommit)
{
    commitCallbacks.AddCallback(CharacterDatabase.AsyncCommitTransaction(trans)).AfterComplete(std::move(afterCommit));
}

void HeirloomCore::ProcessCommitCallbacks()
{
    commitCallbacks.ProcessReadyCallbacks();
}

std::vector<HeirloomCore::TierRow> HeirloomCore::LoadTierRows()
{
    std::vector<TierRow> rows;
    QueryResult result = WorldDatabase.Query("SELECT `entry`, `set_id`, `slot`, `tier_level` "
        "FROM `mod_custom_heirloom_tier` ORDER BY `set_id`, `slot`, `tier_level`");
    if (!result)
        return rows;

    do
    {
        Field* fields = result->Fetch();
        TierRow row;
        row.Entry = fields[0].Get<uint32>();
        row.SetId = fields[1].Get<uint32>();
        row.Slot = fields[2].Get<uint8>();
        row.TierLevel = fields[3].Get<uint8>();
        rows.push_back(row);
    } while (result->NextRow());

    return rows;
}

std::vector<HeirloomCore::SetRow> HeirloomCore::LoadSetRows()
{
    std::vector<SetRow> rows;
    QueryResult result = WorldDatabase.Query("SELECT `set_id`, `name`, `class_mask`, `menu_en`, `menu_de` "
        "FROM `mod_custom_heirloom_set` ORDER BY `set_id`");
    if (!result)
        return rows;

    do
    {
        Field* fields = result->Fetch();
        SetRow row;
        row.SetId = fields[0].Get<uint32>();
        row.Name = fields[1].Get<std::string>();
        row.ClassMask = fields[2].Get<uint32>();
        row.MenuEn = fields[3].Get<std::string>();
        row.MenuDe = fields[4].Get<std::string>();
        rows.push_back(row);
    } while (result->NextRow());

    return rows;
}

std::vector<HeirloomCore::VariantRow> HeirloomCore::LoadVariantRows()
{
    std::vector<VariantRow> rows;
    QueryResult result = WorldDatabase.Query("SELECT `set_id`, `slot`, `name`, `menu_en`, `menu_de` "
        "FROM `mod_custom_heirloom_variant` ORDER BY `set_id`, `position`");
    if (!result)
        return rows;

    do
    {
        Field* fields = result->Fetch();
        VariantRow row;
        row.SetId = fields[0].Get<uint32>();
        row.Slot = fields[1].Get<uint32>();
        row.Name = fields[2].Get<std::string>();
        row.MenuEn = fields[3].Get<std::string>();
        row.MenuDe = fields[4].Get<std::string>();
        rows.push_back(row);
    } while (result->NextRow());

    return rows;
}

std::vector<HeirloomCore::EnchantRow> HeirloomCore::LoadEnchantRows()
{
    std::vector<EnchantRow> rows;
    QueryResult result = WorldDatabase.Query("SELECT `item`, `group_id`, `group_en`, `group_de`, `text_en`, `text_de`, "
        "`min_level` FROM `mod_custom_heirloom_enchant` ORDER BY `group_id`, `position`");
    if (!result)
        return rows;

    do
    {
        Field* fields = result->Fetch();
        EnchantRow row;
        row.Item = fields[0].Get<uint32>();
        row.GroupId = fields[1].Get<uint8>();
        row.GroupEn = fields[2].Get<std::string>();
        row.GroupDe = fields[3].Get<std::string>();
        row.TextEn = fields[4].Get<std::string>();
        row.TextDe = fields[5].Get<std::string>();
        row.MinLevel = fields[6].Get<uint8>();
        rows.push_back(row);
    } while (result->NextRow());

    return rows;
}

bool HeirloomCore::HasItemTemplate(uint32 entry)
{
    return sObjectMgr->GetItemTemplate(entry) != nullptr;
}

bool HeirloomCore::HasItemDbc(uint32 entry)
{
    return sItemStore.LookupEntry(entry) != nullptr;
}

bool HeirloomCore::IsShield(uint32 entry)
{
    ItemTemplate const* proto = sObjectMgr->GetItemTemplate(entry);
    return proto && proto->InventoryType == INVTYPE_SHIELD;
}

bool HeirloomCore::IsOneHandWeapon(uint32 entry)
{
    ItemTemplate const* proto = sObjectMgr->GetItemTemplate(entry);
    return proto && proto->InventoryType == INVTYPE_WEAPON;
}

std::vector<uint32> HeirloomCore::FindTiersWithoutItemTemplateRow()
{
    return ReadEntries(WorldDatabase.Query("SELECT t.`entry` FROM `mod_custom_heirloom_tier` t "
        "LEFT JOIN `item_template` i ON i.`entry` = t.`entry` WHERE i.`entry` IS NULL ORDER BY t.`entry`"));
}

std::vector<uint32> HeirloomCore::FindTiersWithoutItemDbcRow()
{
    return ReadEntries(WorldDatabase.Query("SELECT t.`entry` FROM `mod_custom_heirloom_tier` t "
        "LEFT JOIN `item_dbc` i ON i.`ID` = t.`entry` WHERE i.`ID` IS NULL ORDER BY t.`entry`"));
}

ObjectGuid HeirloomCore::GetGuid(Player const* player)
{
    return player->GetGUID();
}

Player* HeirloomCore::FindPlayer(ObjectGuid guid)
{
    return ObjectAccessor::FindConnectedPlayer(guid);
}

uint8 HeirloomCore::GetLevel(Player const* player)
{
    return player->GetLevel();
}

bool HeirloomCore::MatchesClass(Player const* player, uint32 classMask)
{
    return (player->getClassMask() & classMask) != 0;
}

std::string HeirloomCore::Describe(Player const* player)
{
    return Acore::StringFormat("{} ({})", player->GetName(), player->GetGUID().ToString());
}

std::string HeirloomCore::Describe(Item const* item)
{
    return item->GetGUID().ToString();
}

uint32 HeirloomCore::GetEntry(Item const* item)
{
    return item->GetEntry();
}

uint32 HeirloomCore::GetBagSlot(Item const* item)
{
    return item->GetBagSlot();
}

uint32 HeirloomCore::GetSlot(Item const* item)
{
    return item->GetSlot();
}

bool HeirloomCore::IsGerman(Player const* player)
{
    return player->GetSession()->GetSessionDbLocaleIndex() == LOCALE_deDE;
}

void HeirloomCore::SendMessage(Player* player, std::string const& english, std::string const& german)
{
    ChatHandler(player->GetSession()).SendSysMessage(IsGerman(player) ? german : english);
}

std::string HeirloomCore::GetItemName(uint32 entry, bool german)
{
    ItemTemplate const* proto = sObjectMgr->GetItemTemplate(entry);
    if (!proto)
        return {};

    std::string name = proto->Name1;
    if (german)
        if (ItemLocale const* locale = sObjectMgr->GetItemLocale(entry))
            ObjectMgr::GetLocaleString(locale->Name, LOCALE_deDE, name);

    return name;
}

void HeirloomCore::ForEachInventoryItem(Player* player, ItemFunction const& function)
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

void HeirloomCore::ConvertInventoryItem(Player* player, Item* item, uint32 newEntry)
{
    // The old bonuses have to be removed while the item still has its old entry
    bool const equipped = item->IsEquipped();
    if (equipped)
        player->_ApplyItemMods(item, item->GetSlot(), false);

    uint32 const oldEntry = item->GetEntry();
    ChangeEntry(item, newEntry);
    TransferItemCooldowns(player, oldEntry, newEntry);

    if (equipped)
    {
        player->_ApplyItemMods(item, item->GetSlot(), true);
        player->SetVisibleItemSlot(item->GetSlot(), item);
    }

    item->SetState(ITEM_CHANGED, player);

    if (player->IsInWorld())
        item->SendUpdateToPlayer(player);
}

std::vector<uint32> HeirloomCore::GetMailedEntries(Player const* player)
{
    std::vector<uint32> entries;
    for (Mail const* mail : player->GetMails())
    {
        if (mail->state == MAIL_STATE_DELETED)
            continue;

        for (MailItemInfo const& info : mail->items)
            entries.push_back(info.item_template);
    }

    return entries;
}

uint32 HeirloomCore::ConvertMailItems(Player* player, MailItemFunction const& getNewEntry)
{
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

            uint32 const newEntry = getNewEntry(item, mail->messageID);
            if (!newEntry)
                continue;

            uint32 const oldEntry = item->GetEntry();
            ChangeEntry(item, newEntry);
            TransferItemCooldowns(player, oldEntry, newEntry);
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

void HeirloomCore::TransferItemCooldowns(Player* player, uint32 oldEntry, uint32 newEntry)
{
    ItemTemplate const* oldProto = sObjectMgr->GetItemTemplate(oldEntry);
    ItemTemplate const* newProto = sObjectMgr->GetItemTemplate(newEntry);
    if (!oldProto || !newProto || oldEntry == newEntry)
        return;

    SpellHistory* history = player->GetSpellHistory();
    SpellHistory::Clock::time_point const now = GameTime::GetSystemTime();
    for (uint8 i = 0; i < MAX_ITEM_PROTO_SPELLS; ++i)
    {
        _Spell const& oldSpell = oldProto->Spells[i];
        _Spell const& newSpell = newProto->Spells[i];
        if (oldSpell.SpellId <= 0 || newSpell.SpellId <= 0 || oldSpell.SpellId == newSpell.SpellId
            || oldSpell.SpellTrigger != ITEM_SPELLTRIGGER_ON_USE || newSpell.SpellTrigger != ITEM_SPELLTRIGGER_ON_USE
            || !sSpellMgr->GetSpellInfo(newSpell.SpellId))
            continue;

        SpellHistory::CooldownStorageType const& cooldowns = history->GetSpellCooldowns();
        auto const old = cooldowns.find(uint32(oldSpell.SpellId));
        if (old == cooldowns.end() || old->second.CooldownEnd <= now)
            continue;

        // Copy: resetting the old spell erases the entry
        SpellHistory::CooldownEntry const entry = old->second;
        auto const current = cooldowns.find(uint32(newSpell.SpellId));
        if (current == cooldowns.end() || current->second.CooldownEnd < entry.CooldownEnd)
        {
            // An expired category is left out: linking it would take the category from another item that holds it
            bool const category = entry.CategoryId && newSpell.SpellCategory && entry.CategoryEnd > now;
            history->AddCooldown(uint32(newSpell.SpellId), newEntry, entry.CooldownEnd,
                category ? newSpell.SpellCategory : 0, category ? entry.CategoryEnd : now);

            if (player->IsInWorld())
            {
                WorldPacket data;
                player->BuildCooldownPacket(data, SPELL_COOLDOWN_FLAG_NONE, uint32(newSpell.SpellId), uint32(
                    std::chrono::duration_cast<std::chrono::milliseconds>(entry.CooldownEnd - now).count()));
                player->SendDirectMessage(&data);
            }
        }

        // Without telling the client: its record of the old spell keeps the category cooldown visible
        history->ResetCooldown(uint32(oldSpell.SpellId));
    }
}

void HeirloomCore::ForEachEquippedItem(Player* player, std::function<void(Item* item, uint8 slot)> const& function)
{
    for (uint8 slot = EQUIPMENT_SLOT_START; slot < EQUIPMENT_SLOT_END; ++slot)
        if (Item* item = player->GetItemByPos(INVENTORY_SLOT_BAG_0, slot))
            function(item, slot);
}

uint8 HeirloomCore::GetEquipSlot(Player const* player, Item const* item, uint8 slot, bool swap)
{
    if (slot < EQUIPMENT_SLOT_END)
        return slot;

    return player->FindEquipSlot(item->GetTemplate(), slot, swap);
}

Item* HeirloomCore::GetEquippedItem(Player const* player, uint8 slot)
{
    return slot < EQUIPMENT_SLOT_END ? player->GetItemByPos(INVENTORY_SLOT_BAG_0, slot) : nullptr;
}

void HeirloomCore::SaveInventory(Player* player)
{
    CharacterDatabaseTransaction trans = CharacterDatabase.BeginTransaction();
    player->SaveInventoryAndGoldToDB(trans);
    CharacterDatabase.CommitTransaction(trans);
}

HeirloomCore::Vitals HeirloomCore::GetVitals(Player const* player)
{
    Vitals vitals;
    vitals.Alive = player->IsAlive();
    vitals.FullHealth = player->IsFullHealth();
    vitals.FullMana = player->GetPower(POWER_MANA) == player->GetMaxPower(POWER_MANA);
    vitals.Health = player->GetHealth();
    vitals.Mana = player->GetPower(POWER_MANA);
    return vitals;
}

void HeirloomCore::RestoreVitals(Player* player, Vitals const& vitals)
{
    if (!vitals.Alive)
        return;

    uint32 const maxHealth = player->GetMaxHealth();
    uint32 const maxMana = player->GetMaxPower(POWER_MANA);
    player->SetHealth(vitals.FullHealth ? maxHealth : std::min(vitals.Health, maxHealth));
    player->SetPower(POWER_MANA, vitals.FullMana ? maxMana : std::min(vitals.Mana, maxMana));
}

HeirloomCore::LearnedSkill HeirloomCore::LearnWeaponSkill(Player* player, uint32 entry)
{
    ItemTemplate const* proto = sObjectMgr->GetItemTemplate(entry);
    if (!proto)
        return {};

    if (!proto->IsWeapon() && (proto->Class != ITEM_CLASS_ARMOR || proto->SubClass != ITEM_SUBCLASS_ARMOR_SHIELD))
        return {};

    if (!(proto->AllowableClass & player->getClassMask()))
        return {};

    uint32 const skill = proto->GetSkill();
    if (!skill || player->HasSkill(skill) || !GetSkillRaceClassInfo(skill, player->getRace(), player->getClass()))
        return {};

    // Every weapon skill has exactly one proficiency spell. Learning it also adds the skill.
    for (SkillLineAbilityEntry const* ability : GetSkillLineAbilitiesBySkillLine(skill))
    {
        if (ability->ClassMask && !(ability->ClassMask & player->getClassMask()))
            continue;

        SpellInfo const* spellInfo = sSpellMgr->GetSpellInfo(ability->Spell);
        if (!spellInfo || !spellInfo->HasEffect(SPELL_EFFECT_PROFICIENCY))
            continue;

        player->learnSpell(spellInfo->Id);
        return { spellInfo->Id, skill };
    }

    return {};
}

bool HeirloomCore::GiveItem(Player* player, uint32 entry)
{
    return player->StoreNewItemInBestSlots(entry, 1);
}

HeirloomCore::Delivery HeirloomCore::GiveOrMail(Player* player, Creature const* sender,
    std::vector<uint32> const& entries, std::string const& subject, std::string const& body, CommitFunction afterMail)
{
    Delivery delivery;
    std::vector<uint32> rest;
    for (uint32 entry : entries)
    {
        if (GiveItem(player, entry))
            ++delivery.Given;
        else
            rest.push_back(entry);
    }

    if (rest.empty())
        return delivery;

    // Like .send items: saved before they are attached, so that a failed mail cannot lose them
    CharacterDatabaseTransaction trans = CharacterDatabase.BeginTransaction();
    for (std::size_t first = 0; first < rest.size(); first += MAX_MAIL_ITEMS)
    {
        MailDraft draft(subject, body);
        for (std::size_t i = first; i < std::min(rest.size(), first + MAX_MAIL_ITEMS); ++i)
        {
            if (Item* item = Item::CreateItem(rest[i], 1, player))
            {
                item->SaveToDB(trans);
                draft.AddItem(item);
                ++delivery.Mailed;
            }
        }

        draft.SendMailTo(trans, MailReceiver(player), MailSender(MAIL_CREATURE, sender->GetEntry()),
            MAIL_CHECK_MASK_COPIED);
    }

    CommitTransaction(trans, std::move(afterMail));
    return delivery;
}

bool HeirloomCore::CanPay(Player const* player, Cost const& cost, uint32 count)
{
    if (!cost.Valid)
        return false;

    uint64 const total = uint64(cost.Amount) * count;
    switch (cost.Type)
    {
        case CostType::None:
            return true;
        case CostType::Gold:
            return total <= MAX_MONEY_AMOUNT && player->HasEnoughMoney(uint32(total));
        case CostType::Item:
            return total <= std::numeric_limits<uint32>::max() && sObjectMgr->GetItemTemplate(cost.Item)
                && player->HasItemCount(cost.Item, uint32(total));
    }

    return false;
}

void HeirloomCore::Pay(Player* player, Cost const& cost, uint32 count)
{
    uint32 const total = cost.Amount * count;
    if (!total)
        return;

    if (cost.Type == CostType::Gold)
        player->ModifyMoney(-int32(total));
    else if (cost.Type == CostType::Item)
        player->DestroyItemCount(cost.Item, total, true);
}

void HeirloomCore::ClearMenu(Player* player)
{
    ClearGossipMenuFor(player);
}

void HeirloomCore::AddMenuItem(Player* player, uint32 icon, std::string const& text, uint32 sender, uint32 action,
    std::string const& confirm, uint32 money)
{
    AddGossipItemFor(player, icon, text, sender, action, confirm, money, false);
}

void HeirloomCore::SendMenu(Player* player, Creature const* creature, uint32 textId)
{
    SendGossipMenuFor(player, textId, creature);
}

void HeirloomCore::CloseMenu(Player* player)
{
    CloseGossipMenuFor(player);
}

bool HeirloomCore::CanSelfTest(Player const* player)
{
    return player->IsInWorld() && !player->IsBeingTeleported() && player->IsAlive() && !player->IsInCombat();
}

bool HeirloomCore::HasFreeArmorSlot(Player const* player, uint32 entry)
{
    ItemTemplate const* proto = sObjectMgr->GetItemTemplate(entry);
    if (!proto || proto->Class != ITEM_CLASS_ARMOR || proto->SubClass < ITEM_SUBCLASS_ARMOR_CLOTH
        || proto->SubClass > ITEM_SUBCLASS_ARMOR_PLATE)
        return false;

    uint8 const slot = player->FindEquipSlot(proto, NULL_SLOT, false);
    return slot < EQUIPMENT_SLOT_END && !player->GetItemByPos(INVENTORY_SLOT_BAG_0, slot);
}

Item* HeirloomCore::EquipTestItem(Player* player, uint32 entry)
{
    if (!HasFreeArmorSlot(player, entry))
        return nullptr;

    Item* item = Item::CreateItem(entry, 1, player);
    if (!item)
        return nullptr;

    // What Player::EquipItem does, without its hooks and achievements: mod-transmog would collect the look for good
    uint8 const slot = player->FindEquipSlot(item->GetTemplate(), NULL_SLOT, false);
    player->VisualizeItem(slot, item);
    player->_ApplyItemMods(item, slot, true);
    item->AddToWorld();
    item->SendUpdateToPlayer(player);
    return item;
}

void HeirloomCore::EnchantTestItem(Player* player, Item* item)
{
    item->SetEnchantment(PERM_ENCHANTMENT_SLOT, TEST_ENCHANTMENT, 0, 0, player->GetGUID());
    player->ApplyEnchantment(item, PERM_ENCHANTMENT_SLOT, true);
}

bool HeirloomCore::HasTestEnchantment(Item const* item)
{
    return item->GetEnchantmentId(PERM_ENCHANTMENT_SLOT) == TEST_ENCHANTMENT;
}

int32 HeirloomCore::GetEnchantmentStamina(Player const* player)
{
    return int32(std::lround(player->GetFlatModifierValue(UNIT_MOD_STAT_STAMINA, TOTAL_VALUE)));
}

void HeirloomCore::SaveTestItem(Player* player, Item* item, CharacterDatabaseTransaction trans)
{
    // Item::SaveToDB marks the item as not queued, a pointer left in the queue would dangle later
    item->RemoveFromUpdateQueueOf(player);
    item->SaveToDB(trans);
}

void HeirloomCore::DestroyTestItem(Player* player, Item* item, CharacterDatabaseTransaction trans)
{
    // A new item that was never saved would already be freed by DestroyItem
    if (item->GetState() == ITEM_NEW)
        SaveTestItem(player, item, trans);

    player->DestroyItem(item->GetBagSlot(), item->GetSlot(), true);

    // Saving a removed item deletes its row and frees it
    SaveTestItem(player, item, trans);
}

uint32 HeirloomCore::GetGuidLow(Item const* item)
{
    return item->GetGUID().GetCounter();
}

HeirloomCore::Bonuses HeirloomCore::GetItemBonuses(Player const* player)
{
    Bonuses bonuses{};
    UnitMods const mods[] = { UNIT_MOD_STAT_STRENGTH, UNIT_MOD_STAT_AGILITY, UNIT_MOD_STAT_STAMINA,
        UNIT_MOD_STAT_INTELLECT, UNIT_MOD_STAT_SPIRIT, UNIT_MOD_ARMOR };
    for (std::size_t i = 0; i < bonuses.size(); ++i)
        bonuses[i] = int32(std::lround(player->GetFlatModifierValue(mods[i], BASE_VALUE)));

    return bonuses;
}

HeirloomCore::Bonuses HeirloomCore::GetTemplateBonuses(uint32 entry)
{
    Bonuses bonuses{};
    ItemTemplate const* proto = sObjectMgr->GetItemTemplate(entry);
    if (!proto)
        return bonuses;

    uint32 const types[] = { ITEM_MOD_STRENGTH, ITEM_MOD_AGILITY, ITEM_MOD_STAMINA, ITEM_MOD_INTELLECT,
        ITEM_MOD_SPIRIT };
    for (uint32 stat = 0; stat < proto->StatsCount; ++stat)
        for (std::size_t i = 0; i < std::size(types); ++i)
            if (proto->ItemStat[stat].ItemStatType == types[i])
                bonuses[i] += proto->ItemStat[stat].ItemStatValue;

    bonuses.back() = int32(proto->Armor);
    return bonuses;
}

uint32 HeirloomCore::GetStoredEntry(uint32 guidLow)
{
    QueryResult result = CharacterDatabase.Query("SELECT `itemEntry` FROM `item_instance` WHERE `guid` = {}", guidLow);
    return result ? result->Fetch()[0].Get<uint32>() : 0;
}

uint32 HeirloomCore::CountStoredItems(ObjectGuid owner, uint32 firstGuidLow, uint32 entry, uint32 otherEntry)
{
    QueryResult result = CharacterDatabase.Query("SELECT COUNT(*) FROM `item_instance` "
        "WHERE `owner_guid` = {} AND `guid` >= {} AND `itemEntry` IN ({}, {})", owner.GetCounter(), firstGuidLow, entry,
        otherEntry);
    return result ? uint32(result->Fetch()[0].Get<uint64>()) : 0;
}

uint32 HeirloomCore::GetUseSpell(uint32 entry)
{
    if (ItemTemplate const* proto = sObjectMgr->GetItemTemplate(entry))
        for (_Spell const& spell : proto->Spells)
            if (spell.SpellId > 0 && spell.SpellTrigger == ITEM_SPELLTRIGGER_ON_USE)
                return uint32(spell.SpellId);

    return 0;
}

bool HeirloomCore::IsUseSpellReady(Player const* player, uint32 entry)
{
    SpellInfo const* spellInfo = sSpellMgr->GetSpellInfo(GetUseSpell(entry));
    return spellInfo && !player->GetSpellHistory()->HasCooldown(spellInfo, entry);
}

bool HeirloomCore::StartUseCooldown(Player* player, uint32 entry)
{
    SpellInfo const* spellInfo = sSpellMgr->GetSpellInfo(GetUseSpell(entry));
    if (!spellInfo)
        return false;

    player->GetSpellHistory()->StartCooldown(spellInfo, entry);
    return true;
}

HeirloomCore::Cooldown HeirloomCore::GetCooldown(Player const* player, uint32 spellId)
{
    Cooldown result;
    SpellHistory::CooldownStorageType const& cooldowns = player->GetSpellHistory()->GetSpellCooldowns();
    auto const itr = cooldowns.find(spellId);
    if (itr == cooldowns.end())
        return result;

    auto const remaining = [now = GameTime::GetSystemTime()](SpellHistory::Clock::time_point end)
    {
        return end > now ? uint32(std::chrono::duration_cast<std::chrono::milliseconds>(end - now).count()) : 0u;
    };

    result.Remaining = remaining(itr->second.CooldownEnd);
    result.CategoryId = itr->second.CategoryId;
    result.CategoryRemaining = remaining(itr->second.CategoryEnd);
    return result;
}

void HeirloomCore::ClearCooldown(Player* player, uint32 spellId)
{
    player->GetSpellHistory()->ResetCooldown(spellId, true);
}
