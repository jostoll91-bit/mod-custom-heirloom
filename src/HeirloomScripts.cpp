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
#include "PlayerScript.h"
#include "WorldScript.h"

class CustomHeirloomWorldScript : public WorldScript
{
public:
    CustomHeirloomWorldScript() : WorldScript("CustomHeirloomWorldScript",
    {
        WORLDHOOK_ON_AFTER_CONFIG_LOAD,
        WORLDHOOK_ON_BEFORE_WORLD_INITIALIZED
    }) { }

    void OnAfterConfigLoad(bool /*reload*/) override
    {
        sHeirloomMgr->LoadConfig();
    }

    void OnBeforeWorldInitialized() override
    {
        sHeirloomMgr->LoadTiers();
    }
};

class CustomHeirloomPlayerScript : public PlayerScript
{
public:
    CustomHeirloomPlayerScript() : PlayerScript("CustomHeirloomPlayerScript",
    {
        PLAYERHOOK_ON_LEVEL_CHANGED,
        PLAYERHOOK_ON_LOGIN,
        PLAYERHOOK_ON_STORE_NEW_ITEM,
        PLAYERHOOK_ON_AFTER_TAKE_ITEM_FROM_MAIL
    }) { }

    void OnPlayerLevelChanged(Player* player, uint8 /*oldLevel*/) override
    {
        if (sHeirloomMgr->UpgradeOnLevelChange())
            sHeirloomMgr->UpdatePlayer(player);
    }

    void OnPlayerLogin(Player* player) override
    {
        if (sHeirloomMgr->UpgradeOnLogin())
            sHeirloomMgr->UpdatePlayer(player);

        if (sHeirloomMgr->IsActive())
            sHeirloomMgr->TeachWeaponSkills(player);
    }

    void OnPlayerStoreNewItem(Player* player, Item* item, uint32 /*count*/) override
    {
        HandleNewItem(player, item);
    }

    // There is no hook for arriving mail. Items mailed after login get their tier here.
    void OnPlayerAfterTakeItemFromMail(Player* player, Item* item, uint32 /*count*/) override
    {
        HandleNewItem(player, item);
    }

private:
    static void HandleNewItem(Player* player, Item* item)
    {
        if (!sHeirloomMgr->IsActive())
            return;

        sHeirloomMgr->UpdateInventoryItem(player, item);
        sHeirloomMgr->TeachWeaponSkill(player, item);
    }
};

void AddSC_custom_heirloom()
{
    new CustomHeirloomWorldScript();
    new CustomHeirloomPlayerScript();
}
