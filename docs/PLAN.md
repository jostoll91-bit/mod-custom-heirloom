# Plan: mod-custom-heirloom, Prototyp warrior_tank

Umfang: 9 Slots x 17 Stufen (1, 5, 10, … 80) = 153 Items. Umgesetzt wird nur `warrior_tank`.

Stand 2026-12-20: freigegeben, Entscheidungen des Nutzers sind eingearbeitet (siehe Ende).

## Kernentscheidung: Item umwandeln statt ersetzen
- Das Item behält seine GUID, nur der Eintrag wechselt (`Item::SetEntry` + `SetState(ITEM_CHANGED)`). Der Kern macht das beim Geschenkpapier genauso (`ItemHandler.cpp:1183`, `SpellHandler.cpp:408`).
- Verzauberungen, Edelsteine, Restlaufzeiten, Bindung und Transmog (hängt an der GUID) bleiben dadurch von selbst erhalten.
- Es wird nichts erzeugt oder gelöscht: keine Duplikate, kein Verlust, kein freier Taschenplatz nötig. In der DB ist es ein `UPDATE item_instance`.
- Risiko: Der Kern macht das nur bei nicht angelegten Items. Wie der Client bei angelegten reagiert, belegt der Quellcode nicht, deshalb ist es der erste Test. Reserve: Objekt beim Client mit `DestroyForPlayer` + `SendUpdateToPlayer` neu aufbauen, weiter mit gleicher GUID.

## Befunde aus dem Quellcode
- Levelaufstieg: `OnPlayerLevelChanged(Player*, uint8 oldlevel)`, läuft am Ende von `GiveLevel`, auch bei GM-Befehlen und beim Senken.
- Login: `OnPlayerLogin(Player*)`, Inventar und Post sind dann schon geladen.
- Post: `OnPlayerAfterTakeItemFromMail(Player*, Item*, uint32 count)` beim Entnehmen. Einen Hook für "Post angekommen" gibt es nicht; `MailScript::OnBeforeMailDraftSendMailTo` feuert beim Absenden, die Items darin sind privat.
- Neu erhalten (z. B. `.additem`): `OnPlayerStoreNewItem(Player*, Item*, uint32 count)`.
- SQL: Der Updater liest `modules/<Ordner>/data/sql/<Name mit "world">/` rekursiv, aber nur für einkompilierte Module. Geänderte Dateien spielt er beim nächsten Start erneut ein. Dateinamen müssen global eindeutig sein.
- Item.dbc: wird beim Start aus `env/dist/bin/dbc/` gelesen, danach optional die Tabelle `item_dbc`. Die Serverdatei ist heute identisch mit der Grundlage (gleiche MD5). `DBC.EnforceItemAttributes = 1`: Bei Abweichungen gewinnen die DBC-Daten, z. B. bei der DisplayID.
- Achtung: Fehlt ein Item in `item_template`, löscht der Server es beim Login aus dem Inventar. Der Generator vergibt IDs deshalb dauerhaft, und vor dem Entfernen des Moduls müssen die Items weg.

## Verzeichnisstruktur
- `src/mod_custom_heirloom_loader.cpp`: Funktion `Addmod_custom_heirloomScripts()`, der Name folgt dem Ordner
- `src/HeirloomMgr.{h,cpp}` (Zuordnung, Umwandlung), `src/HeirloomScripts.cpp` (Hooks)
- `conf/mod_custom_heirloom.conf.dist`
- `data/sql/db-world/mod_custom_heirloom_items.sql`: erzeugt, idempotent (DELETE + INSERT), wird eingecheckt
- `tools/generate.py`, `tools/heirloom/*.py`, `tools/sets.yaml`
- `tools/output/`: Item.dbc (nur für die Clients), beide MPQs, `bericht.md` (steht schon in `.gitignore`)

## Ablauf der Upgrade-Logik
1. Beim Start `mod_custom_heirloom_tier` laden (entry, set_id, slot, tier_level) und prüfen, dass jeder Eintrag in `item_template` und `item_dbc` steht. Fehler: Modul schaltet sich ab und meldet es im Log.
2. Zielstufe = höchste Stufe ≤ Charakterlevel im selben Set und Slot. Stimmt sie schon, passiert nichts.
3. Durchlaufen: angelegt, Rucksack, Taschen, Bank, Banktaschen, geladene Post.
4. Angelegt: Leben/Mana merken, `_ApplyItemMods(false)`, umwandeln, `_ApplyItemMods(true)`, `SetVisibleItemSlot`, Werte wiederherstellen (nach Levelaufstieg: voll).
5. Haltbarkeit prozentual übernehmen. Danach `SaveInventoryAndGoldToDB` in einer Transaktion; ein Absturz davor hinterlässt nur die alte Stufe, der nächste Login holt es nach.

### Sonderfälle
- **Bank:** wie Rucksack, sie ist immer geladen.
- **Post:** Beim Login und Levelaufstieg Item und `Mail::items[].item_template` ändern, Besitzer setzen, einzeln speichern. Später eintreffende Post wird beim Entnehmen angepasst, bis dahin zeigt der Briefkasten die alte Stufe.
- **Voller Rucksack:** kein Problem, es wird kein Platz gebraucht.
- **Unter dem Startlevel:** Item bleibt auf der untersten Stufe und ist durch `RequiredLevel` nicht anlegbar. Beim Krieger (Start 1) kommt das nicht vor.
- **Max-Level:** ab 80 bleibt die letzte Stufe.
- **Niedrigerer Twink:** Die Stufe sinkt passend zum Level. Wurde ein Charakter offline per GM gesenkt, schickt der Kern zu hohe Items per Post; der Login-Durchlauf korrigiert sie dort.
- **Kette zu Platte bei 40:** Der Kern erlaubt Kriegern und Paladinen Platte in Heirloom-Qualität auch ohne die Fertigkeit (`CanUseItem`). `quality: 7` ist damit nicht nur Optik. Dein mod-learn-spells lehrt Platte (750) bei 40 ohnehin.
- **Levelaufstieg im Kampf:** funktioniert, weil nichts ab- und angelegt wird.
- **Playerbots:** gleiche Hooks; ohne eigene Items endet der Durchlauf sofort.

## Generator (Python, liest die DB nur)
- Ablauf: YAML prüfen, Referenzen lesen, Werte berechnen, Optik wählen, SQL + DBC + MPQ + Bericht schreiben. Optionen: `--set`, `--check`.
- DB-Zugriff über das `mysql`-Programm, Zugangsdaten zur Laufzeit aus `worldserver.conf`. Das Passwort steht nie auf der Kommandozeile, sondern in einer temporären Optionsdatei (`--defaults-extra-file`, Rechte 600, wird danach gelöscht). Kein Python-DB-Treiber ist installiert, PyYAML ist da.
- ID = 950000 + Set-Nummer x 1000 + Slot x 20 + Stufe. Die Set-Nummer kommt als festes Feld `id_index` in die YAML. Der Bereich ist frei (höchste ID heute: 57576).
- Server: Das Modul-SQL füllt die Tabelle `item_dbc`. Die Datei `env/dist/bin/dbc/Item.dbc` bleibt unverändert.
- Flags wie Original-Erbstücke: accountgebunden (0x08000000), `bonding = 1`, Verkaufspreis 0, Haltbarkeit 0, keine Sockel, kein Scaling, kein XP-Zauber.
- **Problem bei der Kalibrierung:** Für Kette gibt es auf Stufe 5 und 10 kein blaues Item, bei 15–35 pro Slot oft 0–3. Auf Stufe 1 passen nur Items mit `RequiredLevel = 0` und Itemlevel bis 187.
- Lösung: `RequiredLevel = 0` und Zufallswerte ausschließen. Ab 3 Treffern gilt der Median, sonst: Werte über alle Rüstungsklassen, Rüstung nur aus der eigenen Klasse, dann grüne Items mit gemessenem Grün-Blau-Faktor, dann Interpolation. Liegt eine Stufe unterhalb aller Referenzen eines Slots (Helme unter Level 25), wird sie aus den anderen Slots derselben Stufe abgeleitet und mit dem Verhältnis der Slots skaliert. Für die Rüstung zählen auch Items mit Zufallswerten. Die Kurve darf nie fallen; der Bericht nennt je Item die Quelle.
- Werte unter ihrem `stat_min_level` entfallen, ihre Gewichte verteilen sich auf den Rest.
- Optik: eine feste DisplayID je Slot und `looks`-Bereich, möglichst aus einem zusammengehörigen Original-Set, Lücken mit Items gleicher Klasse und ähnlichen Levels.
- MPQ: `smpq` mit `-M 1`, denn der Standard (Version 4) ist für 3.3.5a zu neu. Danach auspacken und Pfad `DBFilesClient\Item.dbc` plus Prüfsumme vergleichen.

## Konfiguration (.conf.dist)
- `CustomHeirloom.Enable = 1`, `.UpgradeOnLevelChange = 1`, `.UpgradeOnLogin = 1`, `.IncludeMail = 1`
- `.AllowDowngrade = 1`, `.Announce = 1` (Chatmeldung, enUS/deDE), `.Debug = 0`

## Bauen und Neustart
1. Generator laufen lassen, Bericht gemeinsam ansehen.
2. Du stoppst den Server. Sicherung von `acore_characters` und `acore_world` nach `/root/backup/`.
3. `./acore.sh compiler build` (konfiguriert neu und erkennt so das Modul).
4. Du startest mit `/root/start.sh`, das SQL (auch `item_dbc`) wird dabei eingespielt. Ich prüfe Log und DB.
5. Beide Clients: MPQ kopieren, Ordner `Cache` löschen, sonst zeigen Tooltips alte Werte.
- Später: C++ geändert = bauen + Neustart. Nur YAML geändert = Generator + Neustart, bei neuer Optik oder neuen Items auch die MPQs auf beiden Clients.

## Test im Spiel (Krieger, Level 1)
- `.additem` legt ein Item sofort in der Stufe ab, die zum Level passt.
1. `.additem 950040` (Brust, Stufe 1) und `.additem 950000` (Kopf): Name, Icon, Tooltip auf beiden Clients.
2. **Zuerst:** Brust anlegen, `.levelup 4` → Stufe 5 (950041), Werte und Tooltip ohne Relog richtig.
3. Brust verzaubern, dann `.levelup 5`: Verzauberung noch da. Relog, erneut prüfen. Edelsteine ab 70 mit Gürtelschnalle am Gürtel.
4. Je ein Teil in Tasche, Bank und Post (`.send items <Name> "Test" "Test" 950060:1`), Rucksack füllen, `.levelup 5`: alle umgestellt.
5. `.character level <Name> 39`, dann `.levelup 1`: Kette wird Platte (950048), bleibt angelegt, auch nach Relog.
6. `.character level <Name> 80`, dann `20`: Stufe 80 (950056), dann zurück auf 20.
7. Teil an einen Twink desselben Accounts schicken: Stufe passt nach dem Entnehmen.
8. Duplikate: `.list item <ID>` für alte und neue Stufe, dazu `item_instance` vorher/nachher zählen. Relog und Serverneustart wiederholen.
9. deDE-Client (macht der Nutzer mit dem Client des Bruders): Namen, Umlaute, Icon und Tooltip aller 9 Slots, Wechsel von Kette zu Platte bei 40, Chatmeldung auf Deutsch.
10. mod-transmog: `.character level <Name> 39`, Ketten-Schultern anlegen und beim Transmog-NPC ein anderes Ketten-Aussehen wählen. Dann `.levelup 1` (Wechsel zu Platte). Prüfen: Aussehen direkt danach, nach Relog und nach Serverneustart, dazu `Errors.log` und die Zeile in `custom_transmogrification`.

### Erwartung zu mod-transmog (aus dem Quellcode)
- Die Transmogrifikation bleibt erhalten: Platten-Schultern mit Ketten-Aussehen, ohne Fehler.
- Gespeichert wird nach Item-GUID (`custom_transmogrification`: GUID, FakeEntry, Owner), und die GUID ändert sich nicht. Beim Anzeigen (`OnPlayerAfterSetVisibleItemSlot`) und beim Login wird keine Rüstungsklasse geprüft.
- Die Klasse wird nur beim Auswählen geprüft (`CannotTransmogrifyItemWithItem`, `IsSubclassMismatchAllowed`). Mit `AllowMixedArmorTypes = 0` lässt sich das Ketten-Aussehen ab Stufe 40 daher nicht neu wählen. Wer es entfernt, bekommt es auf dem Platten-Item nicht zurück.
- Nicht unser Fehler: Beim Verschicken per Post löscht mod-transmog das Aussehen selbst (`OnPlayerAfterMoveItemFromInventory`).

## Entscheidungen
1. **Sockel:** im Prototyp keine, Entscheidung später.
2. **Name:** überall `mod-custom-heirloom` bzw. `mod_custom_heirloom`, Config-Präfix `CustomHeirloom`.
3. **Kalibrierung:** Ersatzweg über grüne Items und Interpolation ist in Ordnung.
4. **Server-DBC:** Tabelle `item_dbc` per Modul-SQL, die Datei bleibt unverändert.
5. **Absenken:** ja, Items passen sich auch nach unten an.
6. **Bezug:** im Prototyp nur per `.additem`, kein Händler-SQL.
7. **Haltbarkeit:** 0.

### Nachtrag nach dem ersten Generator-Bericht
8. **Optik Platte:** Schlachtrüstung der Ehre (Item-Set 189), Umhang passend ergänzt. In `sets.yaml` als `itemset: 189`.
9. **Kein Wert sinkt:** Jeder Einzelwert und die Rüstung sind mindestens so hoch wie auf der Stufe davor, auch leicht über dem Budget. Der Generator bricht ab, wenn das verletzt ist.
10. **Höchstens 5 Werte pro Item** (`budget.max_stats_per_item`): Ausdauer und Primärwert immer, dazu höchstens 3 Sekundärwerte. Die Zuordnung Slot zu Sekundärwerten ist für alle Stufen gleich, das ganze Set trifft die Gewichte.
11. **Nichtlineares Budget** (`budget.stat_exponent: 1.7`): an blauen und grünen Items der DB mit `RandPropPoints.dbc` gemessen.
12. **Bonusrüstung:** `ArmorDamageModifier` wird aus den Referenzen herausgerechnet.
13. **Bericht:** Vergleich mit den Original-Erbstücken für Schultern und Brust über `ScalingStatDistribution.dbc` und `ScalingStatValues.dbc`.

## Vorgehen
1. Generator und Modulcode schreiben, Generator laufen lassen, committen. Nichts bauen, nichts in die Datenbank einspielen.
2. Bericht des Generators zeigen.
3. Backup und Build sind freigegeben. Den Neustart macht der Nutzer.
