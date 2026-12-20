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
#include <functional>
#include <map>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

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

    // Compares the tier table with item_template and item_dbc, in the database and as loaded. Changes nothing.
    [[nodiscard]] std::vector<CheckResult> Check() const;

    // Creates, enchants, converts and deletes a test item on the player. Needs one empty armor slot. The item is gone
    // when this returns, the results follow once the database has saved and deleted it.
    void SelfTest(Player* player, SelfTestFunction const& finished);

    // Gives the player one item per slot of the set, in the tier of the player's level, and two of each one-handed
    // weapon if the set has no shield. Empty equipment slots are filled, the rest goes into the backpack.
    CheckResult GiveSet(Player* player, std::string const& name) const;

    // Runs what waits for the database. Has to be called with every world update.
    void Update();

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
    };

    using TierList = std::vector<std::pair<uint8 /*tierLevel*/, uint32 /*entry*/>>;

    HeirloomMgr() = default;

    static uint64 MakeKey(uint32 setId, uint32 slot) { return (uint64(setId) << 32) | slot; }

    // Entry of the highest tier that is not above the level, the first tier if all of them are.
    [[nodiscard]] static TierList::value_type const& GetTier(TierList const& tiers, uint8 level);

    // Returns 0 if the entry is no set item or already has the right tier.
    [[nodiscard]] uint32 GetNewEntry(uint32 entry, uint8 level) const;

    void ConvertInventoryItem(Player* player, Item* item, uint32 newEntry) const;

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
};

#define sHeirloomMgr HeirloomMgr::instance()

#endif
