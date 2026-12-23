# Architektur

## Überblick

Jedes Erbstück besteht aus einer Kette von bis zu 20 normalen Items, eines je Stufe (1, 5, 10, … 60, 64, 67, 70, 73,
76, 78, 80, festgelegt in `global.tiers`). Alle heißen
gleich, deshalb wirken sie wie ein Item. Das Modul wechselt beim Levelaufstieg, beim Login und beim Erhalt nur den
Eintrag des vorhandenen Items.

```
tools/sets.yaml                      Definition aller Sets, einzige Quelle
tools/enchants.yaml, tools/npcs.yaml Verzauberungsrollen und Quartiermeister (Phase B)
      |
      v
tools/generate.py   <-- liest acore_world (blaue/grüne Items, Original-Erbstücke) und Client-DBCs
      |
      v
tools/output/
      +-- mod_custom_heirloom_items.sql --> tools/release.py --yes --> data/sql/db-world/
      |                                                                     |
      |                                                         Worldserver-Start (DB-Updater)
      |                                                                     v
      |                                     acore_world: mod_custom_heirloom_tier,
      |                                                  mod_custom_heirloom_set, item_dbc,
      |                                                  item_template, item_template_locale,
      |                                                  mod_custom_heirloom_enchant,
      |                                                  mod_custom_heirloom_variant, creature_template
      |                                                  (+ _locale, _model), npc_text (+ _locale),
      |                                                  creature
      +-- Item.dbc --> patch-enUS-4.MPQ, patch-deDE-4.MPQ --> Data/<Sprache>/ der Clients
      +-- bericht.md                 Werte, Quellen und Vergleiche zum Durchlesen
```

Der Generator schreibt nie in die Datenbank. Er und der Server sind getrennt: Was in `tools/output/` liegt, sieht der
Server nicht. Erst `release.py --yes` gibt es frei.

## Aufbau des C++-Codes

| Datei | Aufgabe |
|---|---|
| `src/HeirloomCore.{h,cpp}` | **Einzige Stelle mit Aufrufen interner Kern-Funktionen**: Items, Spieler, Post, Speichern, Datenbank, DBC-Stores |
| `src/HeirloomMgr.{h,cpp}` | Logik: Konfiguration, Zuordnungstabelle, Wahl der Stufe, Ablauf von Prüfung und Selbsttest |
| `src/HeirloomScripts.cpp` | Hooks, die Befehle `.heirloom …` und das Gossip-Skript `npc_heirloom_quartermaster`, reichen nur an `HeirloomMgr` weiter |
| `src/mod_custom_heirloom_loader.cpp` | Ladefunktion, der Name folgt dem Modulordner |

`HeirloomMgr` kennt `Player` und `Item` nur als Zeiger und reicht sie an `HeirloomCore` durch. Ändert AzerothCore eine
interne Funktion, ist deshalb nur `HeirloomCore.cpp` betroffen. Ein Test
(`test_core_is_only_called_from_heirloom_core`) prüft anhand der Includes, dass das so bleibt. Ausgenommen sind die
Hooks selbst, `sConfigMgr`, die `LOG_*`-Makros und kleine Hilfsfunktionen (`StringFormat`, `getMSTime`).

## Ablauf im Server

1. **Start:** `LoadTiers` liest `mod_custom_heirloom_tier` und prüft jeden Eintrag gegen `item_template` und die
   geladene `Item.dbc`/`item_dbc`. Fehlt etwas, schaltet sich das Modul ab und schreibt es ins Log.
2. **Auslöser:** Level-Änderung, Login, neues Item, Item aus der Post genommen.
3. **Zielstufe:** höchste Stufe ≤ Level im selben Set und Slot. Passt sie schon, passiert nichts.
4. **Umwandeln** (`HeirloomCore::ConvertInventoryItem`): bei angelegten Items alte Werte abziehen, Eintrag wechseln,
   neue Werte anrechnen, Aussehen aktualisieren. Danach als geändert markieren und an den Client schicken.
5. **Level-Änderung und Login:** Leben und Mana wiederherstellen und das Inventar in einer Transaktion speichern. Post
   wird einzeln umgewandelt und gespeichert.

## Designentscheidungen

### Umwandeln statt Ersetzen
Das Item behält seine GUID, nur `itemEntry` ändert sich. Verzauberungen, Sockel, Restzeiten, Bindung und
Transmogrifikation hängen an der GUID und bleiben ohne eigenen Code erhalten. Nichts wird erzeugt oder gelöscht: kein
Duplikat, kein Verlust, kein freier Taschenplatz nötig. Stürzt der Server vor dem Speichern ab, bleibt nur die alte
Stufe stehen, und der nächste Login holt den Wechsel nach. AzerothCore nutzt denselben Weg für Geschenkpapier.

### Stufen statt Skalierung
WoW kann Erbstücke über `ScalingStatDistribution` je Level skalieren. Das scheidet aus, weil eigene Verteilungen
zusätzliche geänderte Client-DBCs bräuchten. Feste Stufen sind normale Items: frei wählbare Werte, richtige Tooltips ohne
Sonderfälle, Wechsel der Rüstungsklasse bei 40 und eigene Optik je Levelbereich. Der Preis sind viele Einträge und Sprünge
alle 5 Level.

### ID-Schema
`ID = 950000 + id_index x 1000 + index x 20 + Nummer der Stufe`

- `id_index`: feste Nummer des Sets (`warrior_tank` = 0)
- `index`: feste Nummer des Slots oder der Waffenart (Brust = 2, Einhandschwert = 9)
- Nummer der Stufe: 0 = Stufe 1, 1 = Stufe 5, 2 = Stufe 10, … 16 = Stufe 80

Beispiel: Brust, Stufe 40 von `warrior_tank` = 950000 + 0 + 40 + 8 = 950048.

Die IDs stehen in den Charakter-Datenbanken der Spieler. Deshalb kommen sie aus festen Nummern in der YAML und nicht
aus der Reihenfolge. Je Set ist Platz für 50 Slots, je Slot für 20 Stufen. Der Bereich ab 950000 liegt weit über allen
Original-IDs. Der Generator bricht bei fremden Items in seinem Bereich ab.

### Kalibrierung
Die Werte folgen den Original-Erbstücken (`budget.reference: heirloom`, `power_factor: 1.0`), damit die Sets
gleich stark sind und nicht stärker.

- Schultern und Brust werden aus `ScalingStatDistribution.dbc` und `ScalingStatValues.dbc` berechnet, die übrigen Slots
  über das Verhältnis der Slots bei blauen und grünen Items. Waffen nutzen die DPS-Spalten.
- Das Budget eines Items ist nichtlinear (`stat_exponent: 1.7`): Viele verschiedene Werte ergeben zusammen mehr Punkte
  als ein einzelner großer.
- Höchstens 5 Werte je Item. Das ganze Set zusammen trifft die Gewichte aus der YAML.
- **Kein Wert sinkt** von einer Stufe zur nächsten, auch wenn das Budget dafür leicht überzogen wird. Der Generator
  bricht sonst ab.
- **Itemlevel:** eine Kurve für alle Items aller Sets und Slots (`Calibrator.item_level_curve`): Median blauer
  Brustteile über alle Rüstungsklassen, auf den untersten Stufen grüne, nie fallend. Stufe 60 hat 65, Stufe 80 hat 200.
  Das Itemlevel steht nur in `item_template` (nicht in `Item.dbc`) und ändert weder Werte noch Schaden. Test
  `test_same_tier_same_item_level`.

Die Einzelheiten zu Schild, abgeleiteten Waffen und Messwerten stehen in [PLAN.md](PLAN.md), die Kalibrierung der
Schmuckstücke in [SETS.md](SETS.md#trinket_slots-trinkets).

### Zauber der Schmuckstücke
Proc und On-Use brauchen eigene Zauber (IDs 81000–81999), weil die Höhe des Buffs je Stufe wächst. Jeder ist die Kopie
eines Original-Zaubers (`trinkets.buffs.*.template`, `trinkets.procs.*.aura`): Der Generator ändert nur ID, Höhe, den
ausgelösten Zauber, die Texte, setzt Stapel und Zauberlevel auf 0. Der Server lädt sie aus `spell_dbc` (nach der
`Spell.dbc`, wie `item_dbc`), die interne Abklingzeit des Procs aus `spell_proc` (Kopie der Zeile der Vorlage). Der
Client braucht sie in seiner `Spell.dbc` für Tooltip, Buff-Leiste und das Benutzen. Weil die `Spell.dbc` Texte hat, baut
der Generator sie je Sprache auf der `Spell.dbc` des jeweiligen Clients; der deutsche Text steht in der vierten
Textspalte (Locale deDE = 3), in `spell_dbc` also in der Spalte, die dort `..._frFR` heißt: Der Server liest die
Spalten nach ihrer Position wie in der DBC. Das On-Use behält Abklingzeit und Kategorie 1141 (20 s) der
WotLK-On-Use-Schmuckstücke am Item, der Proc hat keine Kategorie, beide blockieren sich also nicht.

Der Auslöser eines Procs steckt ganz in der Vorlage der Proc-Aura: `ProcFlags` und Chance aus der `Spell.dbc`,
`SpellTypeMask`, `SpellPhaseMask` und interne Abklingzeit aus ihrer Zeile in `spell_proc`. Je Auslöser gibt es eine
Vorlage (`trinkets.procs`): Nah- und Fernkampftreffer, Treffer schädlicher Zauber, Heilzauber, erlittene
Nahkampftreffer. Vorlagen mit Skript (`spell_script_names`) lehnt der Generator ab, denn das Skript hinge nur an der
Original-ID. Rüstung beim On-Use ist eine Aura auf den physischen Widerstand (`SPELL_AURA_MOD_RESISTANCE`, Schule 1); in
Punkte umgerechnet wird sie über echte On-Use-Schmuckstücke mit Rüstung gegen solche mit gleichem Itemlevel, gleicher
Dauer und Abklingzeit (Tabelle im Bericht).

### Tabelle item_dbc statt DBC-Datei
Der Server braucht jedes Item auch in der `Item.dbc`. Statt die Datei zu ändern, füllt das Modul die Tabelle `item_dbc`,
die der Server nach der Datei lädt. So reist alles in einem SQL mit, und ein Austausch der DBC-Dateien (z. B. beim neuen
Extrahieren) zerstört nichts. Der Client kennt diese Tabelle nicht und braucht deshalb den MPQ-Patch.

### Generieren und Freigeben getrennt
Der Worldserver spielt `data/sql/db-world/` beim nächsten Start ungefragt ein. Deshalb schreibt der Generator nur nach
`tools/output/`, und `release.py` zeigt zuerst den Unterschied.

## Tabelle mod_custom_heirloom_tier

| Spalte | Bedeutung |
|---|---|
| `entry` | Item-ID, Primärschlüssel |
| `set_id` | `id_index` des Sets |
| `slot` | `index` des Slots oder der Waffenart |
| `tier_level` | Level, ab dem die Stufe gilt |

Sie liegt in `acore_world` und entsteht komplett aus dem Modul-SQL. In der Charakter-Datenbank legt das Modul keine
eigenen Tabellen an.

## Tabelle mod_custom_heirloom_set

| Spalte | Bedeutung |
|---|---|
| `set_id` | `id_index` des Sets, Primärschlüssel |
| `name` | Name des Sets in der YAML, für `.heirloom give` |
| `class_mask` | Klassen-Bit wie `AllowableClass` |
| `menu_en`, `menu_de` | Text im Menü des Quartiermeisters, aus `role` und dem Namen des Sets bzw. der Kategorie |

Schmuckstücke stehen als eigene Zeile `<Kategorie>_trinkets` darin. Wie alle Sets gibt es sie ab Level 1, eine
Levelsperre gibt es nicht (Regel in [PLAN.md](PLAN.md#phase-c-schmuckstücke)).

Fehlt sie, arbeitet das Modul normal weiter, nur `.heirloom give` und der Quartiermeister finden keine Sets. Weil sie
ganz aus dem Modul-SQL entsteht, legt das SQL sie jedes Mal neu an (`DROP TABLE`), so kommen neue Spalten ohne
Migration dazu. Dasselbe gilt für `mod_custom_heirloom_enchant` und
`mod_custom_heirloom_variant`.

## Tabelle mod_custom_heirloom_enchant

| Spalte | Bedeutung |
|---|---|
| `item` | Rolle (Item), Primärschlüssel |
| `group_id`, `position` | Slot im Menü und Reihenfolge darin, aus der Reihenfolge in `tools/enchants.yaml` |
| `group_en`, `group_de` | Name des Untermenüs |
| `text_en`, `text_de` | Wirkung aus `SpellItemEnchantment.dbc` der Clients, z. B. „+15 Beweglichkeit“ |
| `min_level` | Charakterlevel, ab dem die Verzauberung wirkt (`SpellItemEnchantment.MinLevel`), sonst 0 |
| `spell` | Zauber der Rolle, nur zur Kontrolle |

## Tabelle mod_custom_heirloom_variant

Slots eines Sets, von denen ein Charakter nur einen bekommt (`set_weapons.<Set>.variants`), zurzeit Bogen, Gewehr und
Armbrust des Jägers.

| Spalte | Bedeutung |
|---|---|
| `id` | `set_id` × 100 + `position`, Primärschlüssel |
| `set_id`, `slot` | wie in `mod_custom_heirloom_tier` |
| `position` | Reihenfolge im Menü, 0 ist der Standard |
| `name` | Waffenart in der YAML, für `.heirloom give <Set> <Variante>` |
| `menu_en`, `menu_de` | Text im Menü des Quartiermeisters |

Alle Varianten zählen beim Suchen fehlender Teile als ein Slot (`HeirloomMgr::GetOwnedSlot`), `GetSetEntries` liefert nur
die gewählte. Umwandeln und Anlegen kennen keine Varianten, dort ist jede ein eigener Slot.

## Erbstück-Quartiermeister

Gossip-NPC mit dem Skript `npc_heirloom_quartermaster` (Vorlage und Positionen in `tools/npcs.yaml`, feste Nummern:
Eintrag und Begrüßungstext 950000, Frage nach der Variante 950001, Positionen guid 950000–950099). Der Generator prüft, dass diese Nummern frei sind
oder schon dem Modul gehören.

- **Menü** (`HeirloomMgr::ShowQuartermaster`): Sets und Kategorien, deren Klassenmaske passt, mit der Zahl der
  fehlenden Teile, dann „Verzauberungsrollen“. Texte nach `GetSessionDbLocaleIndex` (deDE oder englisch). Was eine
  Option bedeutet, steht in ihrem `sender` (Hauptmenü, Set, Slotliste, Seite, Rolle) und `action` (Set-ID, Slot × 1000
  + Seite, Item der Rolle). Der Kern nimmt beide aus dem Menü, das der Server geschickt hat, der Client kann sie nicht
  frei wählen; das Modul prüft sie trotzdem.
- **Seiten:** Der Kern nimmt höchstens 32 Einträge je Menü an (`GOSSIP_MAX_MENU_ITEMS`), der GossipFrame des
  3.3.5a-Clients hat ebenso viele Knöpfe (`NUMGOSSIPBUTTONS = 32` in `GossipFrame.lua`; auf der VM nicht nachprüfbar,
  die Client-Archive fehlen). Eine Seite hat 20 Rollen plus „Vorherige Seite“, „Nächste Seite“ und „Zurück“ (Test),
  bleibt also auch mit Reserve darunter. Der größte Slot (Waffe) hat zurzeit 14 Rollen.
- **Fehlende Teile** (`GetMissingEntries`): Soll wie bei `.heirloom give` (Einhandwaffen doppelt ohne Schild) minus
  vorhandene Teile desselben Sets und Slots in jeder Stufe: angelegt, Taschen, Bank und Briefkasten
  (`Player::GetMails`, auch noch nicht zugestellte Post). So entsteht kein Duplikat, auch nicht bei schnellem
  Doppelklick: Post an einen Spieler im Spiel steht sofort in seinem Briefkasten.
- **Varianten** (`ShowVariants`): Fehlt einem Set mit Varianten jede davon, öffnet die Auswahl des Sets erst die Frage,
  welche es sein soll (`sender` Variante, `action` = Set-ID × 100 + Position). Der Preis steht dann erst dort in der
  Bestätigung. `DeliverSet` berechnet die fehlenden Teile nach der Wahl neu, ein zweiter Klick gibt also nichts doppelt.
- **Ausgabe** (`HeirloomCore::GiveOrMail`): `StoreNewItemInBestSlots` wie bei `give`, der Rest per Post
  (`MailDraft`, bis zu 12 Items je Brief, Absender der NPC), in einer eigenen Transaktion mit `CommitTransaction`.
- **Preis:** vor der Ausgabe geprüft (`CanPay`), nach der Ausgabe bezahlt (`Pay`). Mit der Post als Ausweg kann die
  Ausgabe nicht scheitern, deshalb zahlt niemand für nichts. Bei Gold zeigt das Bestätigungsfenster den Betrag.
- **Thread:** `CMSG_GOSSIP_SELECT_OPTION` arbeitet der Kern im World-Thread ab (`PROCESS_THREADUNSAFE`), dort läuft
  auch die Warteschlange der Transaktionen. Das Öffnen des Menüs liest nur.
- **Rollen statt direkt verzaubern** (Entscheidung des Nutzers, 2026-12-21): Alle Rollen haben `RequiredLevel` 0, die
  Zauber `BaseLevel` 0 und `MaxLevel` 0, die Prüfung in `Spell::CheckItems` lässt sie also auf jedem Erbstück zu. Der
  Client fragt vor dem Überschreiben einer vorhandenen Verzauberung nach, das Modul braucht keinen Kern-Aufruf zum
  Verzaubern. Die Rollen haben keinen Verkaufswert (`SellPrice` 0).

## Abklingzeit beim Stufenwechsel

Jede Stufe eines On-Use-Schmuckstücks hat ihren eigenen Zauber, die Abklingzeit hängt beim Kern am Zauber. Ohne Zutun
wäre das Schmuckstück nach einem Levelaufstieg sofort wieder bereit. `HeirloomCore::TransferItemCooldowns` läuft bei
jeder Umwandlung (Inventar und Post, also Levelaufstieg, Login, Erhalt, Entnahme aus der Post) und überträgt die
Restzeit jedes On-Use-Zaubers auf den Zauber an derselben Stelle des neuen Items. Die 20-s-Kategorie 1141 kommt mit,
wenn dieser Zauber sie gestartet hat und sie noch läuft; hat ein fremdes Schmuckstück sie gestartet, hängt sie an
dessen Eintrag und bleibt dort. Der Client bekommt die Restzeit für den neuen Zauber; den alten löscht das Modul beim
Client nicht, damit die Kategorie-Sperre an fremden Schmuckstücken sichtbar bleibt (der Eintrag läuft zur selben Zeit
ab). Gespeichert wird mit dem nächsten Speichern des Charakters. Die interne Abklingzeit des Procs (45 s) beginnt nach
einer Umwandlung eines angelegten Teils neu, wie beim Anlegen.

## Nicht doppelt anlegen

Zwei Items desselben Sets und Slots sind nie gleichzeitig angelegt (Hook `OnPlayerCanEquipItem`, Prüfung in
`HeirloomMgr::CanEquip`). Das Item, das ersetzt wird, zählt nicht. Ausgenommen sind Einhandwaffen: Sets ohne Schild
bekommen sie absichtlich doppelt. Abgelehnt wird mit der Fehlermeldung des Kerns („Das geht gerade nicht“) und einer
Chatmeldung in der Sprache des Clients. Beim Login prüft der Kern dieselbe Regel; ein abgelehntes Item legt er in die
Taschen oder schickt es per Post, wie bei einem Verstoß gegen „einzigartig anlegbar“.

**Wann gibt es überhaupt zwei Stufen?** Jedes erhaltene Teil wird sofort auf die Stufe des Levels umgewandelt, ebenso
alle Teile bei Login und Levelaufstieg. Mehrere Exemplare haben deshalb normalerweise denselben Eintrag, und
„einzigartig anlegbar“ des Kerns verhindert schon das zweite Ring- oder Schmuckstück. Verschiedene Stufen gleichzeitig
entstehen nur, wenn die Umwandlung ausbleibt: `AllowDowngrade = 0` nach einem gesenkten Level (das alte Teil bleibt
oben, ein neues kommt in der aktuellen Stufe), `UpgradeOnLogin`/`UpgradeOnLevelChange` aus, `IncludeMail = 0`, oder das
Modul war inaktiv. Ein zweites Exemplar selbst kommt über die Post (Account-gebunden, vom Twink) oder `.heirloom give`.

## Befehl give

`.heirloom give <Set> [<Variante>]` geht die Slots des Sets in der Reihenfolge ihrer Nummern durch (Rüstung vor Waffen), wählt je Slot
die Stufe zum Level des Charakters, lehrt die Waffenfertigkeit und erzeugt das Item mit `Player::StoreNewItemInBestSlots`.
Diese Funktion des Kerns legt an, was auf einen leeren Platz passt, und nutzt sonst den Rucksack. Einhandwaffen
(`INVTYPE_WEAPON`) gibt es doppelt, wenn das Set keinen Schild hat. Angelegte Items ruft der Kern ohne den Hook fürs
Erhalten auf, deshalb wählt der Befehl die Stufe selbst.
Von Varianten (Jäger: `bow`, `gun`, `crossbow`) gibt es nur die genannte, ohne Angabe die erste.

## Selbsttest

`.heirloom selftest` nimmt das erste Erbstück, dessen Rüstungsplatz am Charakter leer ist, und prüft:

1. Test-Item der untersten Stufe erzeugen und anlegen
2. Verzauberung +10 Ausdauer (ID 361) auftragen
3. mit demselben Code wie beim Levelaufstieg auf die höchste Stufe umwandeln; Stärke, Beweglichkeit, Ausdauer,
   Intelligenz, Willenskraft und Rüstung müssen genau denen der neuen Stufe entsprechen
4. Verzauberung noch vorhanden und wirksam
5. Test-Item abgelegt, Werte des Charakters wie vorher
6. Abklingzeit beim Stufenwechsel: Abklingzeit des On-Use der untersten Stufe (mit der 20-s-Kategorie) starten, mit
   derselben Funktion wie beim Umwandeln auf die höchste Stufe übertragen; die Restzeit und die Kategorie müssen beim
   neuen Zauber stehen, beim alten nichts mehr. Danach wieder entfernt. Ohne Item, deshalb ohne freien Platz für ein
   Schmuckstück. Übersprungen (als OK mit Hinweis), solange ein On-Use-Schmuckstück oder die 20-s-Sperre abklingt.
7. `item_instance` enthält den neuen Eintrag
8. keine Duplikate: genau ein Item mit dieser GUID im Inventar, in der Datenbank genau eine neue Zeile
9. Test-Item aus der Datenbank gelöscht

Die Schritte 1 bis 6 laufen in einem Zug ab, danach ist das Item schon wieder vom Charakter verschwunden. Niemand kann
es also verschieben, handeln oder verschicken. Gespeichert wird im Hintergrund, erst nach der Bestätigung der Datenbank
folgen die Schritte 7 bis 9 und die Meldung im Chat. Das dauert meist nur einen Augenblick. Loggt der Charakter vorher
aus, wird trotzdem aufgeräumt, und das Ergebnis steht im Log.

Das Item wird ohne die Hooks fürs Erhalten und Anlegen angelegt, weil mod-transmog das Aussehen sonst dauerhaft in die
Sammlung aufnimmt. Gespeichert wird nur das Test-Item, nicht das übrige Inventar.

**Nicht abgedeckt:** die Auslöser (Levelaufstieg, Login, Post), das Speichern des ganzen Inventars, Waffen und Schilde,
Wertungen wie Trefferwertung, das Lernen von Fertigkeiten und alles, was der Client anzeigt. Dafür gibt es den
Testplan im Spiel in [PLAN.md](PLAN.md).

## Datenbankzugriffe

Der Kern hat je Datenbank getrennte Verbindungen für asynchrone und synchrone Zugriffe. Jedes vorbereitete Statement ist
fest einer davon (oder beiden) zugeordnet: `CONNECTION_ASYNC`, `CONNECTION_SYNCH`, `CONNECTION_BOTH`. Auf der falschen
Verbindung **stürzt der Server ab** (`ASSERT` in `MySQLConnection::Execute`), der Compiler merkt davon nichts.

Regeln für `HeirloomCore.cpp`:

- **Schreiben** nur in einer Transaktion mit `CommitTransaction` oder `AsyncCommitTransaction`. Nie
  `DirectCommitTransaction` oder `DirectExecute`: Die Speicherfunktionen des Kerns (`Item::SaveToDB`,
  `Player::SaveInventoryAndGoldToDB`) nutzen Statements, die nur asynchron vorbereitet sind.
- **Lesen** mit `Query("SELECT …")` als einfacher Text, das braucht keine Vorbereitung.
- Wer das Ergebnis eines Schreibvorgangs lesen will, muss auf die Bestätigung warten
  (`HeirloomCore::CommitTransaction` mit Callback).

| Stelle | Zugriff | Statement | Verbindung |
|---|---|---|---|
| `LoadTierRows`, `LoadSetRows`, `LoadVariantRows`, `LoadEnchantRows` (Start, `check`) | lesen, world | einfacher Text | synchron |
| `FindTiersWithoutItemTemplateRow`, `…ItemDbcRow` (`check`) | lesen, world | einfacher Text | synchron |
| `SaveInventory` (Level-Änderung, Login) | schreiben, characters | Inventar, Items und Gold des Kerns, u. a. `CHAR_REP_INVENTORY_ITEM`, `CHAR_REP_ITEM_INSTANCE`, `CHAR_UPD_ITEM_INSTANCE`, `CHAR_UDP_CHAR_MONEY` (alle `ASYNC`) | asynchron |
| `ConvertMailItems` (Level-Änderung, Login) | schreiben, characters | `CHAR_UPD_ITEM_INSTANCE` (`ASYNC`) | asynchron |
| `SaveTestItem` (`selftest`) | schreiben, characters | `CHAR_REP_ITEM_INSTANCE`, `CHAR_UPD_ITEM_INSTANCE` (`ASYNC`) | asynchron |
| `DestroyTestItem` (`selftest`) | schreiben, characters | `CHAR_DEL_ITEM_INSTANCE` (`ASYNC`) | asynchron |
| `GetStoredEntry`, `CountStoredItems` (`selftest`) | lesen, characters | einfacher Text | synchron |

Die Hooks greifen nicht selbst auf die Datenbank zu. Umwandeln beim Erhalt und das Lernen von Fertigkeiten ändern nur den
Speicher, geschrieben wird beim nächsten regulären Speichern des Kerns. `tools/tests/test_database_access.py` prüft den
Quelltext des Moduls gegen die Statement-Definitionen im Kern.
