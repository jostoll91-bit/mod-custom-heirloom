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

#include "Chat.h"
#include "CommandScript.h"
#include "CreatureScript.h"
#include "HeirloomMgr.h"
#include "Log.h"
#include "Player.h"
#include "PlayerScript.h"
#include "WorldScript.h"
#include <algorithm>

using namespace Acore::ChatCommands;

class CustomHeirloomWorldScript : public WorldScript
{
public:
    CustomHeirloomWorldScript() : WorldScript("CustomHeirloomWorldScript",
    {
        WORLDHOOK_ON_AFTER_CONFIG_LOAD,
        WORLDHOOK_ON_BEFORE_WORLD_INITIALIZED,
        WORLDHOOK_ON_UPDATE
    }) { }

    void OnAfterConfigLoad(bool /*reload*/) override
    {
        sHeirloomMgr->LoadConfig();
    }

    void OnBeforeWorldInitialized() override
    {
        sHeirloomMgr->LoadTiers();
    }

    void OnUpdate(uint32 /*diff*/) override
    {
        sHeirloomMgr->Update();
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
        PLAYERHOOK_ON_AFTER_TAKE_ITEM_FROM_MAIL,
        PLAYERHOOK_CAN_EQUIP_ITEM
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

    // Two items of the same set and slot are never worn together. While the inventory loads, the core puts a refused
    // item into the bags (or mails it), like an item that breaks its own unique-equipped rule.
    bool OnPlayerCanEquipItem(Player* player, uint8 slot, uint16& /*dest*/, Item* item, bool swap,
        bool notLoading) override
    {
        return sHeirloomMgr->CanEquip(player, item, slot, swap, !notLoading);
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

// The heirloom quartermaster, creature_template from tools/npcs.yaml
class npc_heirloom_quartermaster : public CreatureScript
{
public:
    npc_heirloom_quartermaster() : CreatureScript("npc_heirloom_quartermaster") { }

    bool OnGossipHello(Player* player, Creature* creature) override
    {
        sHeirloomMgr->ShowQuartermaster(player, creature);
        return true;
    }

    bool OnGossipSelect(Player* player, Creature* creature, uint32 sender, uint32 action) override
    {
        sHeirloomMgr->SelectQuartermaster(player, creature, sender, action);
        return true;
    }
};

class CustomHeirloomCommandScript : public CommandScript
{
public:
    CustomHeirloomCommandScript() : CommandScript("CustomHeirloomCommandScript") { }

    ChatCommandTable GetCommands() const override
    {
        static ChatCommandTable heirloomCommandTable =
        {
            { "check",    HandleCheckCommand,    SEC_ADMINISTRATOR, Console::Yes },
            // Console::Yes only to answer there with a clear message instead of "unknown command"
            { "selftest", HandleSelfTestCommand, SEC_ADMINISTRATOR, Console::Yes },
            { "give",     HandleGiveCommand,     SEC_ADMINISTRATOR, Console::Yes }
        };

        static ChatCommandTable commandTable =
        {
            { "heirloom", heirloomCommandTable }
        };
        return commandTable;
    }

private:
    // Every command that needs a character has to get it from here. Null in the console, the message is then sent.
    static Player* GetPlayerOrRefuse(ChatHandler* handler)
    {
        Player* player = handler->IsConsole() ? nullptr : handler->GetPlayer();
        if (!player)
            handler->SendErrorMessage("Nur im Spiel verwendbar");

        return player;
    }

    static bool HandleCheckCommand(ChatHandler* handler)
    {
        Report(handler, "Erbstück-Prüfung", sHeirloomMgr->Check());
        return true;
    }

    static bool HandleGiveCommand(ChatHandler* handler, Optional<std::string> name, Optional<std::string> variant)
    {
        Player* player = GetPlayerOrRefuse(handler);
        if (!player)
            return false;

        HeirloomMgr::CheckResult const result = sHeirloomMgr->GiveSet(player, name.value_or(""),
            variant.value_or(""));
        if (result.Ok)
            handler->SendSysMessage(result.Text);
        else
            handler->SendErrorMessage("{}", result.Text);

        return result.Ok;
    }

    static bool HandleSelfTestCommand(ChatHandler* handler)
    {
        Player* player = GetPlayerOrRefuse(handler);
        if (!player)
            return false;

        sHeirloomMgr->SelfTest(player, [](Player* tester, std::vector<HeirloomMgr::CheckResult> const& results)
        {
            if (tester)
            {
                ChatHandler answer(tester->GetSession());
                Report(&answer, "Erbstück-Selbsttest", results);
                return;
            }

            for (HeirloomMgr::CheckResult const& result : results)
                LOG_INFO("module.customheirloom", "mod-custom-heirloom: self test: {}: {}",
                    result.Ok ? "OK" : "FEHLER", result.Text);
        });
        return true;
    }

    static void Report(ChatHandler* handler, char const* title, std::vector<HeirloomMgr::CheckResult> const& results)
    {
        bool const color = !handler->IsConsole();
        auto const label = [color](bool ok)
        {
            if (!color)
                return ok ? "OK" : "FEHLER";

            return ok ? "|cff00ff00OK|r" : "|cffff0000FEHLER|r";
        };

        for (HeirloomMgr::CheckResult const& result : results)
            handler->PSendSysMessage("{}: {}", label(result.Ok), result.Text);

        std::size_t const failed = std::count_if(results.begin(), results.end(),
            [](HeirloomMgr::CheckResult const& result) { return !result.Ok; });
        handler->PSendSysMessage("{}: {} ({} von {} Prüfpunkten fehlerhaft)", title, label(!failed), failed,
            results.size());
    }
};

void AddSC_custom_heirloom()
{
    new CustomHeirloomCommandScript();
    new CustomHeirloomWorldScript();
    new CustomHeirloomPlayerScript();
    new npc_heirloom_quartermaster();
}
