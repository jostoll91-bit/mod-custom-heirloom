# AzerothCore aktualisieren

## Zuletzt getestete Version

| | |
|---|---|
| Datum | 2026-12-20 |
| Commit | `020e207d73eb66a1b69abce654df262aba905259` |
| Zweig | `Playerbot` aus `mod-playerbots/azerothcore-wotlk` (AzerothCore mit Playerbots) |
| Build | erfolgreich |
| `.heirloom check` | OK (7 von 7) |
| `.heirloom selftest` | OK (8 von 8), Modulstand `917f84e` |
| `.levelup` mit angelegtem Erbstück | OK |
| Test im Spiel Phase A (Stufen, Tempo, Hals, Ringe, Schilde) | OK, 2026-12-21, Modulstand `9bedc77` |
| Test im Spiel Phase B (Quartiermeister, Rollen, Post, Preise, deDE) | OK, 2026-12-21, Modulstand `30493b9` |
| Test im Spiel Phase C, Prototyp `str_dps` (Schmuckstücke, Abklingzeit beim Stufenwechsel, Doppelt-Anlegen) | OK, 2026-12-21, Modulstand `439b4e5` |

Nach jedem Update diese Tabelle anpassen. Commit ermitteln: `git -C /root/azerothcore-wotlk rev-parse HEAD`

## Update-Checkliste

Am besten zuerst auf einer Kopie der VM durchführen, der Live-Server kommt zuletzt.

1. [ ] **Snapshot** der VM. Zusätzlich die Datenbanken sichern (`-p` fragt nach dem Passwort, der Benutzer steht in der
   `worldserver.conf`):
   ```bash
   mysqldump -u <Benutzer> -p --single-transaction acore_characters | gzip > /root/backup/acore_characters_$(date +%F).sql.gz
   mysqldump -u <Benutzer> -p --single-transaction acore_world | gzip > /root/backup/acore_world_$(date +%F).sql.gz
   ```
2. [ ] Worldserver beenden.
3. [ ] Alten Commit notieren (`git rev-parse HEAD`), dann **AzerothCore aktualisieren**: `git pull` in
   `/root/azerothcore-wotlk`. `modules/mod-playerbots` hat ein eigenes Repository und muss zum Kern passen, also
   ebenfalls aktualisieren.
4. [ ] **Bauen:** `./acore.sh compiler build`. Bei Fehlern: [Was tun, wenn der Build bricht](#was-tun-wenn-der-build-bricht).
5. [ ] **Tests:** `python3 -m pytest tools/tests`. Sie vergleichen auch die Datenbankzugriffe des Moduls mit den
   Statement-Definitionen des neuen Kerns. Der Generator rechnet mit Items
   aus `acore_world`, nach einem Datenbank-Update können sich berechnete Werte leicht verschieben. Das ist ungefährlich,
   solange nichts neu freigegeben wird.
6. [ ] Worldserver starten, im Log auf `>> Loaded … custom heirloom tiers` achten.
7. [ ] **`.heirloom check`**: alles OK?
8. [ ] **`.heirloom selftest`**: alles OK? (braucht einen leeren Rüstungsplatz)
9. [ ] **Test im Spiel** nach Testplan in [PLAN.md](PLAN.md), mindestens: Levelaufstieg mit angelegtem, verzaubertem Teil,
   Relog, Teil aus der Post nehmen.
10. [ ] Tabelle oben und `CHANGELOG.md` anpassen, committen.
11. [ ] **Erst jetzt den Live-Server** aktualisieren, mit denselben Schritten.

Geht etwas schief: Snapshot zurückspielen. Nur den alten Commit auszuchecken reicht nicht immer, weil der Server beim
Start schon Datenbank-Updates eingespielt haben kann.

### Item-IDs und Stufen

Die Item-IDs stehen in den Inventaren der Spieler und dürfen sich **nach dem Umzug auf den echten Server nie mehr
ändern**. Bei jedem Update, auch des Moduls selbst, zeigt `python3 tools/release.py` vor dem Freigeben `0 entfernt`,
sonst nicht freigeben.

- Die Level der Stufen (`global.tiers` in `tools/sets.yaml`) dürfen sich ändern. Vorhandene Items bekommen beim nächsten
  Login oder Levelaufstieg die passende Stufe.
- Höchstens 20 Stufen, denn jeder Slot hat 20 IDs. Keine Stufe entfernen oder einfügen, das verschiebt die Bedeutung der
  IDs. Regeln: [SETS.md](SETS.md#feste-regeln).

## Berührungspunkte mit dem Kern

Pfade relativ zu `src/server/` im AzerothCore-Quellcode, Signaturen vom oben genannten Commit.

### Hooks (`src/HeirloomScripts.cpp`)

| Hook | Aufruf im Kern | Deklaration |
|---|---|---|
| `void PlayerScript::OnPlayerLevelChanged(Player* player, uint8 oldLevel)` | `game/Entities/Player/Player.cpp` (Ende von `GiveLevel`) | `game/Scripting/ScriptDefines/PlayerScript.h` |
| `void PlayerScript::OnPlayerLogin(Player* player)` | `game/Handlers/CharacterHandler.cpp` | wie oben |
| `void PlayerScript::OnPlayerStoreNewItem(Player* player, Item* item, uint32 count)` | `game/Entities/Player/PlayerStorage.cpp` (`StoreNewItem`) | wie oben |
| `void PlayerScript::OnPlayerAfterTakeItemFromMail(Player* player, Item* item, uint32 count)` | `game/Handlers/MailHandler.cpp` | wie oben |
| `bool PlayerScript::OnPlayerCanEquipItem(Player* player, uint8 slot, uint16& dest, Item* pItem, bool swap, bool not_loading)` | `game/Entities/Player/PlayerStorage.cpp` (Anfang von `CanEquipItem`; beim Laden des Inventars mit `not_loading = false`, ein abgelehntes Item legt der Kern dann in die Taschen oder schickt es per Post) | wie oben |
| `void WorldScript::OnAfterConfigLoad(bool reload)` | `game/World/World.cpp` | `game/Scripting/ScriptDefines/WorldScript.h` |
| `void WorldScript::OnBeforeWorldInitialized()` | `game/World/World.cpp` (nach dem Laden der Items) | wie oben |
| `void WorldScript::OnUpdate(uint32 diff)` | `game/World/World.cpp` (jeder Durchlauf, für den Selbsttest) | wie oben |
| `ChatCommandTable CommandScript::GetCommands() const` | `game/Chat/ChatCommands/ChatCommand.cpp` | `game/Scripting/ScriptDefines/CommandScript.h` |
| `bool CreatureScript::OnGossipHello(Player* player, Creature* creature)` | `game/Handlers/NPCHandler.cpp` (über `ScriptMgr`), Skriptname `npc_heirloom_quartermaster` | `game/Scripting/ScriptDefines/CreatureScript.h` |
| `bool CreatureScript::OnGossipSelect(Player* player, Creature* creature, uint32 sender, uint32 action)` | `game/Handlers/MiscHandler.cpp` (`CMSG_GOSSIP_SELECT_OPTION`, World-Thread) | wie oben |

Jeder Spieler- und Welt-Hook ist zusätzlich mit seiner Konstante angemeldet (`PLAYERHOOK_ON_LEVEL_CHANGED`,
`PLAYERHOOK_ON_LOGIN`, `PLAYERHOOK_ON_STORE_NEW_ITEM`, `PLAYERHOOK_ON_AFTER_TAKE_ITEM_FROM_MAIL`, `PLAYERHOOK_CAN_EQUIP_ITEM`,
`WORLDHOOK_ON_AFTER_CONFIG_LOAD`, `WORLDHOOK_ON_BEFORE_WORLD_INITIALIZED`, `WORLDHOOK_ON_UPDATE`).

Die Ladefunktion `Addmod_custom_heirloomScripts()` ruft der beim Bauen erzeugte `ModulesLoader.cpp` auf
(Vorlage: `modules/ModulesLoader.cpp.in.cmake` im AzerothCore-Ordner).

### Interne Funktionen (nur `src/HeirloomCore.cpp`)

**Umwandeln und Speichern**

| Funktion | Datei im Kern |
|---|---|
| `void Object::SetEntry(uint32 entry)` | `game/Entities/Object/Object.h` |
| `void Object::SetUInt32Value(uint16 index, uint32 value)`, `GetUInt32Value` | `game/Entities/Object/Object.h` |
| `void Object::SendUpdateToPlayer(Player* player)` | `game/Entities/Object/Object.h` |
| `void Item::SetState(ItemUpdateState state, Player* forplayer = nullptr)` | `game/Entities/Item/Item.h` |
| `void Item::SaveToDB(CharacterDatabaseTransaction trans)` | `game/Entities/Item/Item.h` |
| `void Item::SetOwnerGUID(ObjectGuid guid)` | `game/Entities/Item/Item.h` |
| `bool Item::IsEquipped() const`, `GetSlot`, `GetBagSlot`, `GetTemplate` | `game/Entities/Item/Item.h` |
| `void Player::_ApplyItemMods(Item* item, uint8 slot, bool apply)` | `game/Entities/Player/Player.h`, `Player.cpp` |
| `void Player::SetVisibleItemSlot(uint8 slot, Item* pItem)` | `game/Entities/Player/PlayerStorage.cpp` |
| `void Player::SaveInventoryAndGoldToDB(CharacterDatabaseTransaction trans)` | `game/Entities/Player/PlayerStorage.cpp` |
| `Item* Player::GetItemByPos(uint8 bag, uint8 slot) const` | `game/Entities/Player/PlayerStorage.cpp` |
| `uint32 Bag::GetBagSize() const`, `Item* Bag::GetItemByPos(uint8 slot) const` | `game/Entities/Item/Container/Bag.h` |
| `EQUIPMENT_SLOT_START` bis `BUYBACK_SLOT_START` (lückenlose Slot-Nummern) | `game/Entities/Player/Player.h` |
| `SetHealth`, `SetPower`, `GetMaxHealth`, `GetMaxPower`, `IsFullHealth` | `game/Entities/Unit/Unit.h` |

**Abklingzeiten (Umwandeln von On-Use-Schmuckstücken, Selbsttest)**

| Funktion | Datei im Kern |
|---|---|
| `SpellHistory* Unit::GetSpellHistory()` | `game/Entities/Unit/Unit.h` |
| `SpellHistory::GetSpellCooldowns()`, `CooldownEntry` (`CooldownEnd`, `CategoryId`, `CategoryEnd`), `AddCooldown(spellId, itemId, cooldownEnd, categoryId, categoryEnd)`, `ResetCooldown(spellId, update)`, `StartCooldown(spellInfo, itemId)`, `HasCooldown(spellInfo, itemId)`, `Clock` | `game/Spells/SpellHistory.h`, `SpellHistory.cpp`. Die Kategorie-Sperre hängt an dem Eintrag, der sie gestartet hat (`LinkCategoryCooldown`); `AddCooldown` übernimmt sie, `ResetCooldown` gibt sie nur frei, wenn sie noch an diesem Eintrag hängt |
| `GameTime::GetSystemTime()` | `game/Time/GameTime.h` |
| `void Unit::BuildCooldownPacket(WorldPacket&, uint8 flags, uint32 spellId, uint32 cooldown)`, `SPELL_COOLDOWN_FLAG_NONE` | `game/Entities/Unit/Unit.h` |
| `ItemTemplate::Spells[MAX_ITEM_PROTO_SPELLS]` (`_Spell`: `SpellId`, `SpellTrigger`, `SpellCategory`), `ITEM_SPELLTRIGGER_ON_USE` | `game/Entities/Item/ItemTemplate.h` |

**Anlegen**

| Funktion | Datei im Kern |
|---|---|
| `uint8 Player::FindEquipSlot(ItemTemplate const* proto, uint32 slot, bool swap) const` | `game/Entities/Player/PlayerStorage.cpp` |
| `EQUIPMENT_SLOT_START` bis `EQUIPMENT_SLOT_END` | `game/Entities/Player/Player.h` |

**Befehl give**

| Funktion | Datei im Kern |
|---|---|
| `bool Player::StoreNewItemInBestSlots(uint32 item_id, uint32 item_count)` | `game/Entities/Player/Player.cpp` |
| `INVTYPE_SHIELD`, `INVTYPE_WEAPON` (`ItemTemplate::InventoryType`) | `game/Entities/Item/ItemTemplate.h` |

**Quartiermeister**

| Funktion | Datei im Kern |
|---|---|
| `ClearGossipMenuFor`, `AddGossipItemFor(…, popupText, popupMoney, coded)`, `SendGossipMenuFor`, `CloseGossipMenuFor` | `game/AI/ScriptedAI/ScriptedGossip.h` |
| `GOSSIP_MAX_MENU_ITEMS` (32 Einträge je Menü) | `game/Entities/Creature/GossipDef.h` |
| `MailDraft(subject, body)`, `AddItem`, `SendMailTo(trans, MailReceiver, MailSender(MAIL_CREATURE, entry), MAIL_CHECK_MASK_COPIED)`, `MAX_MAIL_ITEMS` | `game/Mails/Mail.h`, `Mail.cpp` |
| `static Item* Item::CreateItem(uint32 item, uint32 count, Player const* player, …)` | `game/Entities/Item/Item.h` |
| `bool Player::HasEnoughMoney(uint32)`, `bool ModifyMoney(int32, bool)`, `MAX_MONEY_AMOUNT` | `game/Entities/Player/Player.h` |
| `bool Player::HasItemCount(uint32 item, uint32 count, bool inBankAlso) const`, `void DestroyItemCount(uint32 item, uint32 count, bool update, …)` | `game/Entities/Player/Player.h` |
| `ItemLocale const* ObjectMgr::GetItemLocale(uint32 entry)`, `ObjectMgr::GetLocaleString` | `game/Globals/ObjectMgr.h` |
| `LocaleConstant WorldSession::GetSessionDbLocaleIndex() const` | `game/Server/WorldSession.h` |

**Post**

| Funktion | Datei im Kern |
|---|---|
| `PlayerMails const& Player::GetMails() const` | `game/Entities/Player/Player.h` |
| `Item* Player::GetMItem(ObjectGuid::LowType itemLowGuid)` | `game/Entities/Player/Player.h` |
| `struct Mail` (`messageID`, `state`, `items`), `struct MailItemInfo` (`item_guid`, `item_template`) | `game/Mails/Mail.h` |

**Waffenfertigkeit**

| Funktion | Datei im Kern |
|---|---|
| `uint32 ItemTemplate::GetSkill() const`, `bool IsWeapon() const` | `game/Entities/Item/ItemTemplate.h` |
| `bool Player::HasSkill(uint32 skill) const`, `void learnSpell(uint32 spellId, …)` | `game/Entities/Player/Player.h` |
| `GetSkillRaceClassInfo(uint32 skill, uint8 race, uint8 class_)`, `GetSkillLineAbilitiesBySkillLine(uint32 skillLine)` | `game/DataStores/DBCStores.h` |
| `SpellInfo const* SpellMgr::GetSpellInfo(uint32 spellId) const` | `game/Spells/SpellMgr.h` |

**Daten und Datenbank**

| Funktion | Datei im Kern |
|---|---|
| `ItemTemplate const* ObjectMgr::GetItemTemplate(uint32 entry)` | `game/Globals/ObjectMgr.h` |
| `sItemStore` (`Item.dbc` und `item_dbc`) | `game/DataStores/DBCStores.h` |
| `Query`, `BeginTransaction`, `CommitTransaction`, `AsyncCommitTransaction` | `database/Database/DatabaseWorkerPool.h` |
| `TransactionCallback`, `AsyncCallbackProcessor` | `database/Database/Transaction.h`, `src/common/Utilities/AsyncCallbackProcessor.h` |
| Zuordnung der Statements zu `CONNECTION_ASYNC` / `_SYNCH` / `_BOTH` | `database/Database/Implementation/CharacterDatabase.cpp` |

**Nur Selbsttest**

| Funktion | Datei im Kern |
|---|---|
| `static Item* Item::CreateItem(uint32 item, uint32 count, Player const* player, …)` | `game/Entities/Item/Item.h` |
| `void Item::RemoveFromUpdateQueueOf(Player* player)`, `GetState` | `game/Entities/Item/Item.h` |
| `void Item::SetEnchantment(EnchantmentSlot slot, uint32 id, uint32 duration, uint32 charges, ObjectGuid caster)`, `GetEnchantmentId` | `game/Entities/Item/Item.h` |
| `void Object::AddToWorld()` | `game/Entities/Object/Object.h` |
| `uint8 Player::FindEquipSlot(ItemTemplate const* proto, uint32 slot, bool swap) const` | `game/Entities/Player/PlayerStorage.cpp` |
| `void Player::VisualizeItem(uint8 slot, Item* pItem)` | `game/Entities/Player/PlayerStorage.cpp` |
| `void Player::DestroyItem(uint8 bag, uint8 slot, bool update)` | `game/Entities/Player/PlayerStorage.cpp` |
| `void Player::ApplyEnchantment(Item* item, EnchantmentSlot slot, bool apply, …)` | `game/Entities/Player/PlayerStorage.cpp` |
| `float Unit::GetFlatModifierValue(UnitMods unitMod, UnitModifierFlatType modifierType) const` | `game/Entities/Unit/Unit.h` |

Dazu kommen einfache Abfragen wie `GetLevel`, `GetGUID`, `getClassMask` oder `IsInCombat`.

Auf dieses Verhalten verlässt sich das Modul, der Compiler meldet Änderungen daran **nicht**. Deshalb gibt es den
Selbsttest:

- `_ApplyItemMods(…, false)` zieht genau das ab, was der aktuelle Eintrag des Items gibt. Die Reihenfolge abziehen,
  Eintrag wechseln, anrechnen ist zwingend.
- `Item::SaveToDB` schreibt im Zustand `ITEM_CHANGED` auch den Eintrag (`CHAR_UPD_ITEM_INSTANCE` in
  `database/Database/Implementation/CharacterDatabase.cpp`).
- `Item::SaveToDB` im Zustand `ITEM_REMOVED` löscht die Zeile und gibt das Objekt frei.
- Die Speicherfunktionen nutzen Statements, die nur asynchron vorbereitet sind. Synchron ausgeführt stürzt der Server ab,
  siehe [Datenbankzugriffe](ARCHITECTURE.md#datenbankzugriffe).

### Tabellen

| Tabelle | Datenbank | Zugriff | Struktur im Kern (`data/sql/base/`) |
|---|---|---|---|
| `mod_custom_heirloom_tier` | world | eigene Tabelle, liest | keine, kommt aus dem Modul-SQL |
| `mod_custom_heirloom_set` | world | eigene Tabelle, liest | keine, kommt aus dem Modul-SQL |
| `mod_custom_heirloom_enchant` | world | eigene Tabelle, liest | keine, kommt aus dem Modul-SQL |
| `mod_custom_heirloom_variant` | world | eigene Tabelle, liest | keine, kommt aus dem Modul-SQL |
| `creature_template`, `creature_template_locale`, `creature_template_model` | world | Modul-SQL schreibt (Eintrag 950000) | `db_world/creature_template*.sql`, gelesen in `game/Globals/ObjectMgr.cpp` |
| `creature` | world | Modul-SQL schreibt (guid 950000–950099), `export_npcs.py` liest | `db_world/creature.sql`; dieser Zweig hat die Spalte `id`, AzerothCore ohne Playerbots `id1` |
| `npc_text`, `npc_text_locale` | world | Modul-SQL schreibt (ID 950000 und 950001) | `db_world/npc_text.sql`, `npc_text_locale.sql` |
| `mail`, `mail_items` | characters | nur über den Kern (`MailDraft::SendMailTo`) | `db_characters/mail.sql`, `mail_items.sql` |
| `item_template` | world | Modul-SQL schreibt, `check` liest | `db_world/item_template.sql`, gelesen in `game/Globals/ObjectMgr.cpp` |
| `item_dbc` | world | Modul-SQL schreibt, `check` liest | `db_world/item_dbc.sql`, gelesen in `game/DataStores/DBCStores.cpp` |
| `item_template_locale` | world | Modul-SQL schreibt | `db_world/item_template_locale.sql` |
| `spell_dbc` | world | Modul-SQL schreibt (ID 81000–81999), Generator liest Spaltennamen und -typen | `db_world/spell_dbc.sql`, gelesen in `game/DataStores/DBCStores.cpp` über `shared/DataStores/DBCDatabaseLoader.cpp` (Spalten nach Position, Texte je Locale wie in der DBC) |
| `spell_proc` | world | Modul-SQL schreibt (SpellId 81000–81999), Generator liest die Zeilen der Vorlagen |
| `spell_script_names` | world | Generator liest (Proc-Vorlagen dürfen kein Skript haben) | `db_world/spell_script_names.sql` | `db_world/spell_proc.sql`, gelesen in `game/Spells/SpellMgr.cpp` (`LoadSpellProcs`) |
| `item_instance` | characters | über den Kern, `selftest` liest | `db_characters/item_instance.sql` |
| `character_inventory` | characters | nur über den Kern | `db_characters/character_inventory.sql` |

Der Generator liest zusätzlich viele Spalten von `item_template` (`tools/heirloom/*.py`), schreibt aber nie. Für die
Verzauberungsrollen liest er `Spell.dbc`, `SpellItemEnchantment.dbc` und `SkillLineAbility.dbc` der extrahierten
Client-DBCs (enUS und deDE), für die Schmuckstücke `Spell.dbc` und `SpellDuration.dbc`. Ändert ein Kern-Update das
Format von `spell_dbc` (234 Spalten) oder `spell_proc`, bricht der Generator ab bzw. muss `tools/heirloom/trinkets.py`
angepasst werden.

## Was tun, wenn der Build bricht

1. **Fehler finden:** die erste Zeile mit `error:` zählt, spätere sind oft Folgefehler. Nennt sie eine Datei außerhalb von
   `mod-custom-heirloom`, liegt es am Kern oder an einem anderen Modul.
2. **Datei zuordnen:**
   - `HeirloomCore.cpp`: Eine interne Funktion heißt anders oder hat andere Parameter. Dort anpassen, sonst nirgends.
   - `HeirloomScripts.cpp`, Meldung wie `marked 'override', but does not override`: Ein Hook hat eine neue Signatur.
     Die neue steht in `PlayerScript.h` oder `WorldScript.h`.
   - `HeirloomMgr.cpp`: sollte nicht vorkommen, außer Config-, Log- oder Formatfunktionen haben sich geändert.
   - Linker-Fehler zu `Addmod_custom_heirloomScripts`: Der Modulordner wurde umbenannt.
3. **Nachsehen, was sich geändert hat** (Funktion aus den Tabellen oben einsetzen):
   ```bash
   cd /root/azerothcore-wotlk
   git log -p -S'_ApplyItemMods(' <alter Commit>..HEAD -- src/server/game/Entities/Player/
   ```
   Der Commit zeigt meist auch, wie der Kern seine eigenen Aufrufe angepasst hat.
4. **Anpassen, bauen, Checkliste ab Schritt 6.** Besonders nach Änderungen an `HeirloomCore.cpp` ist der Selbsttest
   Pflicht: Dass es baut, heißt nicht, dass es richtig rechnet.
5. **Wenn es eilt:** den alten Kern behalten oder das Modul vorübergehend nicht mitbauen, siehe nächster Abschnitt.

### `.heirloom check` meldet fehlende Einträge

Ein Kern-Update kann `item_dbc` oder `item_template` neu aufgebaut haben. Der Updater hält das Modul-SQL dann noch für
eingespielt. **Keine Charaktere einloggen lassen**, sonst gehen Items verloren (siehe unten). Worldserver beenden und in
`acore_world` ausführen:

```sql
DELETE FROM `updates` WHERE `name` = 'mod_custom_heirloom_items.sql';
```

Beim nächsten Start spielt der Server die Datei erneut ein. Sie darf beliebig oft laufen.

## Modul sicher abschalten

> **WARNUNG: Items ohne `item_template` werden beim Login gelöscht.**
> Findet der Server zu einem Item im Inventar, auf der Bank oder in der Post keinen Eintrag in `item_template`,
> entfernt er es samt Verzauberungen (`Player::_LoadItem` und `Player::_LoadMailedItem` in `PlayerStorage.cpp`, im Log
> „has unknown item“). Rückgängig machen lässt sich das nur mit einer Sicherung.
> Das droht, wenn Zeilen gelöscht werden, Sets aus der YAML verschwinden **oder `acore_world` neu aufgesetzt wird,
> während das Modul nicht einkompiliert ist** (dann fehlt das Modul-SQL).

Von harmlos bis endgültig:

1. **Pausieren:** `CustomHeirloom.Enable = 0`, dann `.reload config` oder Neustart. Items bleiben voll benutzbar, nur
   ihre Stufe ändert sich nicht mehr. Für fast alle Fälle ist das der richtige Weg.
2. **Nicht mitbauen** (z. B. wenn der Build bricht): den Ordner `mod-custom-heirloom` aus `modules/` herausverschieben und
   neu bauen. Wer CMake direkt aufruft, nimmt stattdessen `-DDISABLED_AC_MODULES="mod-custom-heirloom"`. Die Zeilen in
   `acore_world` bleiben stehen, die Items also auch. In dieser Zeit `acore_world` nicht neu aufsetzen. Falls doch: vor
   dem ersten Login `data/sql/db-world/mod_custom_heirloom_items.sql` von Hand einspielen.
3. **Endgültig entfernen:**
   1. Sicherung von `acore_characters` und `acore_world`.
   2. Spieler informieren: Alle Erbstücke dieses Moduls gehen verloren, Verzauberungen darauf auch.
   3. Prüfen, wer noch welche besitzt:
      ```sql
      SELECT c.`name`, i.`itemEntry`, COUNT(*) FROM `acore_characters`.`item_instance` i
      JOIN `acore_characters`.`characters` c ON c.`guid` = i.`owner_guid`
      WHERE i.`itemEntry` BETWEEN 950000 AND 999999 GROUP BY c.`name`, i.`itemEntry`;
      ```
   4. Modul aus `modules/` entfernen, neu bauen, Worldserver stoppen.
   5. Erst jetzt die Zeilen in `acore_world` löschen:
      ```sql
      DELETE FROM `item_template_locale` WHERE `ID` BETWEEN 950000 AND 999999;
      DELETE FROM `item_template` WHERE `entry` BETWEEN 950000 AND 999999;
      DELETE FROM `item_dbc` WHERE `ID` BETWEEN 950000 AND 999999;
      DROP TABLE `mod_custom_heirloom_tier`;
      DROP TABLE `mod_custom_heirloom_set`;
      ```
   6. Beim nächsten Login räumt der Server übrige Items selbst ab. Danach die Patches aus den Clients entfernen und
      `Cache` löschen.
