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

#ifndef MOD_CUSTOM_HEIRLOOM_CORE_H
#define MOD_CUSTOM_HEIRLOOM_CORE_H

#include "DatabaseEnvFwd.h"
#include "Define.h"
#include "ObjectGuid.h"
#include <array>
#include <functional>
#include <string>
#include <vector>

class Creature;
class Item;
class Player;

// The only place in the module that calls functions and reads tables of the core (items, players, mail, storage).
// If a core update breaks the build or the behaviour, the fix belongs in here. See docs/UPDATING.md.
// Not in here: the hooks and chat commands (HeirloomScripts.cpp), sConfigMgr and the LOG_* macros.
class HeirloomCore
{
public:
    struct TierRow
    {
        uint32 Entry = 0;
        uint32 SetId = 0;
        uint32 Slot = 0;
        uint8 TierLevel = 0;
    };

    struct SetRow
    {
        uint32 SetId = 0;
        std::string Name;
        uint32 ClassMask = 0;
        std::string MenuEn;
        std::string MenuDe;
    };

    // One of several slots of a set of which a character gets only one
    struct VariantRow
    {
        uint32 SetId = 0;
        uint32 Slot = 0;
        std::string Name;
        std::string MenuEn;
        std::string MenuDe;
    };

    struct EnchantRow
    {
        uint32 Item = 0;                                    // the scroll
        uint32 GroupId = 0;
        std::string GroupEn;
        std::string GroupDe;
        std::string TextEn;
        std::string TextDe;
        uint8 MinLevel = 0;                                 // the enchantment works from this character level on
    };

    enum class CostType : uint8
    {
        None = 0,
        Gold = 1,
        Item = 2
    };

    // Price of one piece or one scroll at the quartermaster
    struct Cost
    {
        CostType Type = CostType::None;
        uint32 Amount = 0;                                  // copper or number of items
        uint32 Item = 0;
        bool Valid = true;                                  // false after a wrong config value: nothing is sold
    };

    struct Delivery
    {
        uint32 Given = 0;                                   // equipped or in the bags
        uint32 Mailed = 0;
    };

    struct Vitals
    {
        bool Alive = false;
        bool FullHealth = false;
        bool FullMana = false;
        uint32 Health = 0;
        uint32 Mana = 0;
    };

    struct LearnedSkill
    {
        uint32 SpellId = 0;                                 // 0 if nothing was learned
        uint32 SkillId = 0;
    };

    // Strength, agility, stamina, intellect, spirit, armor
    using Bonuses = std::array<int32, 6>;

    // Remaining time of a spell cooldown in milliseconds, 0 if it is not running
    struct Cooldown
    {
        uint32 Remaining = 0;
        uint32 CategoryId = 0;
        uint32 CategoryRemaining = 0;
    };

    using ItemFunction = std::function<void(Item* item)>;
    using CommitFunction = std::function<void(bool success)>;
    // Returns the new entry of a mailed item or 0 to leave it alone
    using MailItemFunction = std::function<uint32(Item const* item, uint32 mailId)>;

    // ---- Character database ----
    // The save functions of the core use statements that only exist on the asynchronous connection. Running them with
    // DirectCommitTransaction or DirectExecute crashes the server, so every write has to be queued.
    static CharacterDatabaseTransaction BeginTransaction();
    // Queues the transaction. The function runs in the world thread once it is committed or has failed.
    static void CommitTransaction(CharacterDatabaseTransaction trans, CommitFunction afterCommit);
    static void ProcessCommitCallbacks();

    // ---- World data ----
    static std::vector<TierRow> LoadTierRows();
    static std::vector<SetRow> LoadSetRows();
    // In the order of the menu, the first one of a set is its default
    static std::vector<VariantRow> LoadVariantRows();
    static std::vector<EnchantRow> LoadEnchantRows();
    [[nodiscard]] static bool HasItemTemplate(uint32 entry);
    [[nodiscard]] static bool HasItemDbc(uint32 entry);
    [[nodiscard]] static bool IsShield(uint32 entry);
    // True for weapons that fit into either hand
    [[nodiscard]] static bool IsOneHandWeapon(uint32 entry);
    // Entries of the tier table without a row in the given table of the world database
    static std::vector<uint32> FindTiersWithoutItemTemplateRow();
    static std::vector<uint32> FindTiersWithoutItemDbcRow();

    // ---- Player and item ----
    [[nodiscard]] static ObjectGuid GetGuid(Player const* player);
    // Null if the player has logged out
    [[nodiscard]] static Player* FindPlayer(ObjectGuid guid);
    [[nodiscard]] static uint8 GetLevel(Player const* player);
    [[nodiscard]] static bool MatchesClass(Player const* player, uint32 classMask);
    [[nodiscard]] static std::string Describe(Player const* player);
    [[nodiscard]] static std::string Describe(Item const* item);
    [[nodiscard]] static uint32 GetEntry(Item const* item);
    [[nodiscard]] static uint32 GetBagSlot(Item const* item);
    [[nodiscard]] static uint32 GetSlot(Item const* item);
    [[nodiscard]] static bool IsGerman(Player const* player);
    static void SendMessage(Player* player, std::string const& english, std::string const& german);
    // Name of an item template in English or German, empty if there is none
    [[nodiscard]] static std::string GetItemName(uint32 entry, bool german);

    // Calls the function for every item that is equipped, in the bags or in the bank.
    static void ForEachInventoryItem(Player* player, ItemFunction const& function);

    // Entries of the items in the mailbox, also of mails that are not yet delivered.
    [[nodiscard]] static std::vector<uint32> GetMailedEntries(Player const* player);

    // Changes the entry of an inventory item and moves its bonuses if it is equipped. Does not write to the database.
    // Moves the cooldowns of its on-use spells, see TransferItemCooldowns.
    static void ConvertInventoryItem(Player* player, Item* item, uint32 newEntry);

    // Changes and saves loaded mail items. Returns the number of changed items. Moves cooldowns like above.
    static uint32 ConvertMailItems(Player* player, MailItemFunction const& getNewEntry);

    // Every tier has its own on-use spell. The remaining cooldown of each on-use spell of the old entry goes to the spell
    // in the same place on the new entry, with the shared category cooldown (1141) if this spell started it and it is
    // still running. The client learns the new cooldown, the old spell keeps its display there, so the category stays
    // visible on other on-use trinkets as well. Saved with the next save of the player.
    static void TransferItemCooldowns(Player* player, uint32 oldEntry, uint32 newEntry);

    // ---- Equipping ----
    // Calls the function for every equipped item with its equipment slot.
    static void ForEachEquippedItem(Player* player, std::function<void(Item* item, uint8 slot)> const& function);
    // Equipment slot the item would go to (like the core decides it), NULL_SLOT (255) if none
    [[nodiscard]] static uint8 GetEquipSlot(Player const* player, Item const* item, uint8 slot, bool swap);
    [[nodiscard]] static Item* GetEquippedItem(Player const* player, uint8 slot);

    static void SaveInventory(Player* player);

    // Removing bonuses lowers the maximum for a moment and would cut current health and mana
    [[nodiscard]] static Vitals GetVitals(Player const* player);
    static void RestoreVitals(Player* player, Vitals const& vitals);

    // Teaches the weapon (or shield) skill of the item if it is missing and the player's class can have it.
    static LearnedSkill LearnWeaponSkill(Player* player, uint32 entry);

    // Creates one item and equips it if its slot is empty, otherwise it goes into the backpack. False without space.
    static bool GiveItem(Player* player, uint32 entry);

    // GiveItem for each entry, whatever does not fit is mailed by the creature. The mail is queued in its own
    // transaction, afterMail runs once it is saved (only if something was mailed).
    static Delivery GiveOrMail(Player* player, Creature const* sender, std::vector<uint32> const& entries,
        std::string const& subject, std::string const& body, CommitFunction afterMail);

    // ---- Quartermaster ----
    // False for an invalid cost or a price item without template
    [[nodiscard]] static bool CanPay(Player const* player, Cost const& cost, uint32 count);
    // Only after CanPay
    static void Pay(Player* player, Cost const& cost, uint32 count);
    static void ClearMenu(Player* player);
    // A confirm text asks before the option is taken, money is shown in that box
    static void AddMenuItem(Player* player, uint32 icon, std::string const& text, uint32 sender, uint32 action,
        std::string const& confirm = {}, uint32 money = 0);
    static void SendMenu(Player* player, Creature const* creature, uint32 textId);
    static void CloseMenu(Player* player);

    // ---- Self test ----
    // In the world, alive and out of combat
    [[nodiscard]] static bool CanSelfTest(Player const* player);
    // True if the entry is body armor and its equipment slot is empty
    [[nodiscard]] static bool HasFreeArmorSlot(Player const* player, uint32 entry);
    // Equips a new item without the store and equip hooks, so that neither this nor other modules react to it.
    static Item* EquipTestItem(Player* player, uint32 entry);
    static void EnchantTestItem(Player* player, Item* item);
    [[nodiscard]] static bool HasTestEnchantment(Item const* item);
    // Stamina that the player gets from enchantments and auras. The test enchantment adds TEST_ENCHANTMENT_STAMINA.
    [[nodiscard]] static int32 GetEnchantmentStamina(Player const* player);
    // Adds only this item to the transaction, past the save queue of the player.
    static void SaveTestItem(Player* player, Item* item, CharacterDatabaseTransaction trans);
    // Takes the item off, frees it and adds the deletion of its row to the transaction.
    static void DestroyTestItem(Player* player, Item* item, CharacterDatabaseTransaction trans);

    [[nodiscard]] static uint32 GetGuidLow(Item const* item);
    // What the player gets from worn items, and what an item template gives
    [[nodiscard]] static Bonuses GetItemBonuses(Player const* player);
    [[nodiscard]] static Bonuses GetTemplateBonuses(uint32 entry);
    // Reads item_instance: entry of the item, 0 if there is no such row
    static uint32 GetStoredEntry(uint32 guidLow);
    // Rows in item_instance with this owner and one of the entries, from the given item guid on. A copy of the test
    // item would have a higher guid, older items of the player do not count.
    static uint32 CountStoredItems(ObjectGuid owner, uint32 firstGuidLow, uint32 entry, uint32 otherEntry);

    // The first on-use spell of an item template, 0 if it has none
    [[nodiscard]] static uint32 GetUseSpell(uint32 entry);
    // False while the on-use spell of the item or its category cooldown runs
    [[nodiscard]] static bool IsUseSpellReady(Player const* player, uint32 entry);
    // Starts the cooldown of the on-use spell as if the item had been used, without casting it
    static bool StartUseCooldown(Player* player, uint32 entry);
    [[nodiscard]] static Cooldown GetCooldown(Player const* player, uint32 spellId);
    // Removes the cooldown and tells the client
    static void ClearCooldown(Player* player, uint32 spellId);

    static constexpr int32 TEST_ENCHANTMENT_STAMINA = 10;
};

#endif
