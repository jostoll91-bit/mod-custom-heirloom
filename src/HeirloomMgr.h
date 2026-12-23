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

#ifndef MOD_CUSTOM_HEIRLOOM_MGR_H
#define MOD_CUSTOM_HEIRLOOM_MGR_H

#include "Define.h"
#include "HeirloomCore.h"
#include "Optional.h"
#include <functional>
#include <map>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

class Creature;
class Item;
class Player;

// Decides which item gets which tier. Everything that touches the core goes through HeirloomCore.
class HeirloomMgr
{
public:
    struct CheckResult
    {
        bool Ok = false;
        std::string Text;
    };

    // The player is null if the character has logged out in the meantime
    using SelfTestFunction = std::function<void(Player* player, std::vector<CheckResult> const& results)>;

    static HeirloomMgr* instance();

    void LoadConfig();

    // Needs loaded item templates and Item.dbc/item_dbc. The module stays inactive if any row is invalid.
    void LoadTiers();

    [[nodiscard]] bool IsActive() const { return _enabled && _tiersValid; }
    [[nodiscard]] bool UpgradeOnLevelChange() const { return IsActive() && _upgradeOnLevelChange; }
    [[nodiscard]] bool UpgradeOnLogin() const { return IsActive() && _upgradeOnLogin; }

    // Moves every set item of the player (equipped, bags, bank, loaded mail) to the tier of the player's level.
    void UpdatePlayer(Player* player);

    // Same for one item in the player's inventory. Does not write to the database, the next regular save does.
    void UpdateInventoryItem(Player* player, Item* item);

    // Teaches the weapon (or shield) skill of a set item if it is missing. Only for items and skills that the
    // player's class can use.
    void TeachWeaponSkill(Player* player, Item const* item) const;

    // Same for every set item in the inventory, bags and bank.
    void TeachWeaponSkills(Player* player) const;

    // False if another item of the same set and slot is equipped and stays so (it is not the one being replaced).
    // Holds for rings, trinkets and every other slot. One-handed weapons are exempt: sets without a shield give two of
    // them on purpose. Tells the player why, unless the inventory is loading.
    [[nodiscard]] bool CanEquip(Player* player, Item* item, uint8 slot, bool swap, bool loading) const;

    // Compares the tier table with item_template and item_dbc, in the database and as loaded. Changes nothing.
    [[nodiscard]] std::vector<CheckResult> Check() const;

    // Creates, enchants, converts and deletes a test item on the player. Needs one empty armor slot. The item is gone
    // when this returns, the results follow once the database has saved and deleted it.
    void SelfTest(Player* player, SelfTestFunction const& finished);

    // Gives the player one item per slot of the set, in the tier of the player's level, and two of each one-handed
    // weapon if the set has no shield. Empty equipment slots are filled, the rest goes into the backpack.
    // variant picks one of the set's variants (hunter: bow, gun, crossbow), empty means the first one.
    CheckResult GiveSet(Player* player, std::string const& name, std::string const& variant) const;

    // Menu of the heirloom quartermaster: the sets and categories of the player's class, then the scrolls.
    void ShowQuartermaster(Player* player, Creature* creature) const;
    void SelectQuartermaster(Player* player, Creature* creature, uint32 sender, uint32 action) const;

    // Runs what waits for the database. Has to be called with every world update.
    void Update();

    // npc_text of the greeting, the same number as quartermaster.text_id in tools/npcs.yaml
    static constexpr uint32 QUARTERMASTER_TEXT = 950000;
    // npc_text of the question for the variant, quartermaster.variant_text_id
    static constexpr uint32 VARIANT_TEXT = 950001;
    // The core takes at most 32 options per menu (GOSSIP_MAX_MENU_ITEMS), the 3.3.5a gossip frame has as many
    // buttons. A page leaves room for previous, next and back.
    static constexpr uint32 SCROLLS_PER_PAGE = 20;

private:
    struct TierInfo
    {
        uint32 SetId = 0;
        uint32 Slot = 0;
        uint8 TierLevel = 0;
    };

    struct SetInfo
    {
        uint32 SetId = 0;
        uint32 ClassMask = 0;
        std::string MenuEn;
        std::string MenuDe;
    };

    // Slots of a set of which a character gets only one
    struct Variant
    {
        uint32 Slot = 0;
        std::string Name;
        std::string MenuEn;
        std::string MenuDe;
    };

    struct Scroll
    {
        uint32 Item = 0;
        std::string TextEn;
        std::string TextDe;
        uint8 MinLevel = 0;
    };

    struct EnchantGroup
    {
        std::string NameEn;
        std::string NameDe;
        std::vector<Scroll> Scrolls;
    };

    // What the menu options carry as sender
    enum MenuSender : uint32
    {
        MENU_MAIN = 1,
        MENU_SET = 2,                                       // action: set id
        MENU_GROUPS = 3,
        MENU_PAGE = 4,                                      // action: group * PAGE_FACTOR + page
        MENU_SCROLL = 5,                                    // action: item of the scroll
        MENU_VARIANT = 6                                    // action: set id * VARIANT_FACTOR + index of the variant
    };

    static constexpr uint32 PAGE_FACTOR = 1000;
    static constexpr uint32 VARIANT_FACTOR = 100;

    using TierList = std::vector<std::pair<uint8 /*tierLevel*/, uint32 /*entry*/>>;

    HeirloomMgr() = default;

    static uint64 MakeKey(uint32 setId, uint32 slot) { return (uint64(setId) << 32) | slot; }

    // Entry of the highest tier that is not above the level, the first tier if all of them are.
    [[nodiscard]] static TierList::value_type const& GetTier(TierList const& tiers, uint8 level);

    // Returns 0 if the entry is no set item or already has the right tier.
    [[nodiscard]] uint32 GetNewEntry(uint32 entry, uint8 level) const;

    // Empty for sets without a choice
    [[nodiscard]] std::vector<Variant> const& GetVariants(uint32 setId) const;

    // The slot under which a piece counts as owned: all variants of a set count as the first one.
    [[nodiscard]] uint32 GetOwnedSlot(uint32 setId, uint32 slot) const;

    // Entry and count of every slot of a set in the tier of the level, armor first. Two of each one-handed weapon if
    // the set has no shield. Of the variants only the one with the given index.
    [[nodiscard]] std::vector<std::pair<uint32 /*entry*/, uint32 /*count*/>> GetSetEntries(uint32 setId,
        uint8 level, uint32 variant) const;

    // What GetSetEntries gives minus what the player has of the set in any tier: equipped, bags, bank and mail. Any
    // variant counts for the wanted one.
    [[nodiscard]] std::vector<uint32> GetMissingEntries(Player* player, uint32 setId, uint32 variant) const;

    // True if a variant is among the missing pieces, so that the player has to choose
    [[nodiscard]] bool NeedsVariant(uint32 setId, std::vector<uint32> const& missing) const;

    // Confirm text and money for the missing pieces of a set
    [[nodiscard]] std::pair<std::string, uint32> GetSetConfirm(uint32 missing, bool german) const;

    [[nodiscard]] static HeirloomCore::Cost ReadCost(std::string const& prefix);
    [[nodiscard]] static std::string DescribeCost(HeirloomCore::Cost const& cost, uint32 count, bool german);
    // Confirm text and money for a menu option that costs something, empty if it is free
    [[nodiscard]] static std::pair<std::string, uint32> GetConfirm(HeirloomCore::Cost const& cost, uint32 count,
        std::string const& question, bool german);
    // Tells the player why the price cannot be paid
    static void RefusePayment(Player* player, HeirloomCore::Cost const& cost, uint32 count);

    void ShowEnchantGroups(Player* player, Creature* creature) const;
    void ShowEnchantPage(Player* player, Creature* creature, uint32 group, uint32 page) const;
    void ShowVariants(Player* player, Creature* creature, uint32 setId) const;
    // Asks for the variant instead, if one is missing and none was chosen
    void DeliverSet(Player* player, Creature* creature, uint32 setId, Optional<uint32> variant) const;
    void SellScroll(Player* player, Creature* creature, uint32 item) const;

    void ConvertInventoryItem(Player* player, Item* item, uint32 newEntry) const;

    // Part of the self test: an on-use item of the lowest tier on cooldown, moved to the highest tier. Needs no item,
    // the cooldown is started and cleared directly. Skipped while a cooldown of these spells or their category runs.
    void TestCooldownTransfer(Player* player, std::vector<CheckResult>& results) const;

    void TeachWeaponSkill(Player* player, uint32 entry) const;

    uint32 UpdateInventory(Player* player) const;
    uint32 UpdateMail(Player* player) const;

    bool _enabled = false;
    bool _upgradeOnLevelChange = false;
    bool _upgradeOnLogin = false;
    bool _includeMail = false;
    bool _allowDowngrade = false;
    bool _announce = false;
    bool _teachWeaponSkill = false;
    bool _debug = false;
    bool _tiersValid = false;
    bool _selfTestRunning = false;

    std::unordered_map<uint32 /*entry*/, TierInfo> _tierByEntry;
    std::unordered_map<uint64 /*set and slot*/, TierList> _entriesBySlot;
    std::map<std::string /*name*/, SetInfo> _sets;
    std::map<uint32 /*set id*/, std::string /*name*/> _setNames;
    std::unordered_map<uint32 /*set id*/, std::vector<Variant>> _variants;
    std::vector<EnchantGroup> _enchantGroups;
    HeirloomCore::Cost _setCost;
    HeirloomCore::Cost _scrollCost;
};

#define sHeirloomMgr HeirloomMgr::instance()

#endif
