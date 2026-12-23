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
- `src/HeirloomCore.{h,cpp}` (alle Aufrufe des Kerns), `src/HeirloomMgr.{h,cpp}` (Zuordnung, Ablauf), `src/HeirloomScripts.cpp` (Hooks, Befehle)
- `conf/mod_custom_heirloom.conf.dist`
- `data/sql/db-world/mod_custom_heirloom_items.sql`: der freigegebene Stand, idempotent (DELETE + INSERT), wird eingecheckt, nur `tools/release.py` schreibt dorthin
- `tools/generate.py`, `tools/release.py`, `tools/heirloom/*.py`, `tools/sets.yaml`
- `tools/output/`: generiertes SQL (noch nicht freigegeben), Item.dbc (nur für die Clients), beide MPQs, `bericht.md` (steht schon in `.gitignore`)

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

## Generieren und Freigeben
- `generate.py` schreibt nur nach `tools/output/`. Der Server liest diesen Ordner nicht.
- `release.py` zeigt den Diff zum freigegebenen Stand und meldet, ob Items wegfallen oder ein neuer Client-Patch nötig ist. Erst `release.py --yes` kopiert das SQL nach `data/sql/db-world/`, beim nächsten Serverstart wird es eingespielt.
- Freigeben nur nach ausdrücklichem Okay des Nutzers. Hat sich C++-Code geändert, nur zusammen mit dem passenden Build, sonst laufen neue Daten mit altem Code.
- Freigegeben sind Rüstung (Commit `07c5845`) und Waffen von `warrior_tank` (Okay des Nutzers am 2026-12-20).

## Bauen und Neustart
1. Generator laufen lassen, Bericht gemeinsam ansehen.
2. Du stoppst den Server. Sicherung von `acore_characters` und `acore_world` nach `/root/backup/`.
3. `./acore.sh compiler build` (konfiguriert neu und erkennt so das Modul).
4. Du startest mit `/root/start.sh`, das SQL (auch `item_dbc`) wird dabei eingespielt. Ich prüfe Log und DB.
5. Beide Clients: MPQ kopieren, Ordner `Cache` löschen, sonst zeigen Tooltips alte Werte.
- Später: C++ geändert = bauen + Neustart. Nur YAML geändert = Generator + Freigabe + Neustart, bei neuer Optik oder neuen Items auch die MPQs auf beiden Clients.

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

### Nachtrag nach den Mechanik-Tests (Werte-Feinabstimmung)
14. **Kalibrierung gegen Original-Erbstücke** (`budget.reference: heirloom`, Alternative `blue`), `power_factor` 1.0. Budget und Rüstung von Schultern und Brust kommen direkt aus den DBCs, je Rüstungsklasse vom passenden Original.
15. **Übrige Slots:** Original-Kurve x Verhältnis der Slots, gemessen als Median über alle Stufen an blauen und grünen Items. Der Umhang rechnet bei der Rüstung mit den Stoff-Originalen.
16. **Itemlevel** folgt weiter den blauen Items, weil Original-Erbstücke Itemlevel 1 haben.
17. **Tank-Sets:** Stärke 16, die übrigen Gewichte anteilig gekürzt (Summe bleibt 100).
18. **Client-Patch:** enthält nur `Item.dbc` (Klasse, Unterklasse, Material, DisplayID, InventoryType, SheatheType). Reine Werteänderungen brauchen keinen neuen Patch, nur das SQL, einen Serverneustart und das Löschen des Client-Ordners `Cache`.

## Vorgehen
1. Generator und Modulcode schreiben, Generator laufen lassen, committen. Nichts bauen, nichts in die Datenbank einspielen.
2. Bericht des Generators zeigen.
3. Backup und Build sind freigegeben. Den Neustart macht der Nutzer.

## Phase 2: Waffen (Recherche)
Stand 2026-12-20. Geprüft wurden Kern-Quellcode, `item_template` und die DBCs, nichts davon im Spiel. Pfade relativ zu `src/server/game/Entities/`.

### Kurzfassung
- Die Umwandlung per `SetEntry` passt auch für Waffen, solange **Waffenart, InventoryType und Tempo über alle Stufen gleich bleiben**.
- Anders als bei Platte gibt es **keine Ausnahme bei der Waffenfertigkeit**: Ohne gelernte Fertigkeit ist die Waffe nicht anlegbar.
- Die größte Arbeit liegt im Generator (Schaden, Tempo, Waffenart je Set, Optik), nicht im Modul.

### 1. Waffenfertigkeiten
- Die Ausnahme in `Player::CanUseItem` (`Player/PlayerStorage.cpp:2325`) verlangt Qualität 7 **und** Klasse Rüstung und erlaubt nur Platte (Krieger, Paladin) und Kette (Jäger, Schamane). Waffen und Schilde fallen nicht darunter, eine andere Ausnahme gibt es im Kern nicht.
- Folge: `EQUIP_ERR_NO_REQUIRED_PROFICIENCY`. Das Item bleibt in der Tasche, die Fertigkeit wird nicht angelegt. Fehlt sie beim Login, schickt der Kern die angelegte Waffe per Post.
- Würde man die Prüfung umgehen, zählte der Fertigkeitswert als 0 und stiege nie: `UpdateSkill` bricht bei fehlender Fertigkeit ab.
- Frisch gelernt startet sie bei 1 von 5 x Level. Gegen Kreaturen kostet jeder Punkt Rückstand ab dem elften 0,4 % Trefferchance (Verfehlen höchstens 60 %). Ein später Wechsel der Waffenart ist also spürbar.
- Lernen: Waffenmeister, 10 Silber je Art, Stangenwaffen 1 Gold ab Level 20. `mod-learn-spells` lehrt nur Zauber der eigenen Klassenfamilie und damit keine Waffenfertigkeiten, aber Beidhändigkeit ab 20 (Krieger, Jäger).
- `AlwaysMaxWeaponSkill` steht auf 0. Auf 1 hält es gelernte Fertigkeiten beim Levelaufstieg auf Maximum, gilt aber serverweit, auch für Bots.

Lernbar je Klasse (`SkillRaceClassInfo.dbc`):
- Krieger: alles außer Zauberstab
- Paladin: Schwert, Axt, Streitkolben (je 1H/2H), Stangenwaffe, Schild
- Jäger: Schwert, Axt (je 1H/2H), Stangenwaffe, Stab, Dolch, Faustwaffe, Bogen, Gewehr, Armbrust, Wurfwaffe
- Schurke: Schwert, Axt, Streitkolben (1H), Dolch, Faustwaffe, Bogen, Gewehr, Armbrust, Wurfwaffe
- Priester: Streitkolben (1H), Stab, Dolch, Zauberstab
- Todesritter: Schwert, Axt, Streitkolben (je 1H/2H), Stangenwaffe
- Schamane: Axt, Streitkolben (je 1H/2H), Stab, Dolch, Faustwaffe, Schild
- Magier, Hexenmeister: Schwert (1H), Stab, Dolch, Zauberstab
- Druide: Streitkolben (1H/2H), Stangenwaffe, Stab, Dolch, Faustwaffe

### 2. Original-Erbstücke
Qualität 7, alle Klasse 2 (Waffe). SSD = ScalingStatDistribution, SSV = ScalingStatValue.

| Entry | Name | Unterklasse | InvType | Tempo | SSD | SSV |
|---|---|---|---|---|---|---|
| 42943 | Bloodied Arcanite Reaper | 1 Axt 2H | 17 | 3,8 | 1 | 1032 |
| 42946 | Charmed Ancient Bone Bow | 2 Bogen | 15 | 2,8 | 4 | 8208 |
| 44093 | Upgraded Dwarven Hand Cannon | 3 Gewehr | 26 | 2,9 | 294 | 8208 |
| 48716 | Venerable Mass of McGowan | 4 Streitkolben 1H | 13 | 2,8 | 351 | 516 |
| 42948 | Devout Aurastone Hammer | 4 Streitkolben 1H | 21 | 2,7 | 6 | 34820 |
| 44094 | The Blessed Hammer of Grace | 4 Streitkolben 1H | 21 | 2,7 | 295 | 34820 |
| 48718 | Repurposed Lava Dredger | 5 Streitkolben 2H | 17 | 2,9 | 352 | 1032 |
| 44096 | Battleworn Thrash Blade | 7 Schwert 1H | 13 | 2,4 | 297 | 516 |
| 42945 | Venerable Dal'Rend's Sacred Charge | 7 Schwert 1H | 21 | 2,8 | 3 | 516 |
| 44092 | Reforged Truesilver Champion | 8 Schwert 2H | 17 | 3,6 | 293 | 1032 |
| 38691 | Ancestral Claymore (ohne Skalierung, unbrauchbar) | 8 Schwert 2H | 17 | 3,5 | 221 | 0 |
| 42947 | Dignified Headmaster's Charge | 10 Stab | 17 | 2,9 | 5 | 36872 |
| 44095 | Grand Staff of Jordan | 10 Stab | 17 | 3,7 | 296 | 36872 |
| 42944 | Balanced Heartseeker | 15 Dolch | 13 | 1,7 | 2 | 516 |
| 44091 | Sharpened Scarlet Kris | 15 Dolch | 13 | 1,5 | 292 | 516 |

- **Schilde und Nebenhände: kein einziges Original.** Ebenfalls ohne Referenz: 1H-Axt, Faustwaffe, Stangenwaffe, Armbrust, Wurfwaffe, Zauberstab, reine Nebenhandwaffe, Zauber-Dolch und Zauber-Schwert.
- `ScalingStatValues.dbc` hat je Level sechs DPS-Spalten, `ScalingStatValue` wählt per Bit: 0x200 Einhand, 0x400 Zweihand, 0x800 Zauber-Einhand, 0x1000 Zauber-Zweihand, 0x2000 Fernkampf, 0x4000 Zauberstab. 0x8000 gibt zusätzlich Zaubermacht. Die Zauberstab-Spalte ist gefüllt, obwohl kein Item sie nutzt.
- Schaden = DPS x Tempo, ±30 % (Zweihand ±20 %). Blaue Items streuen genauso.

| Level | 1H | 2H | Zauber 1H | Zauber 2H | Fernkampf | Zauberstab |
|---|---|---|---|---|---|---|
| 1 | 6 | 8 | 6 | 8 | 6 | 8 |
| 10 | 10 | 13 | 10 | 13 | 10 | 16 |
| 20 | 16 | 21 | 16 | 21 | 16 | 25 |
| 40 | 30 | 39 | 30 | 39 | 30 | 42 |
| 55 | 39 | 51 | 39 | 51 | 39 | 59 |
| 60 | 53 | 68 | 47 | 62 | 51 | 91 |
| 70 | 95 | 124 | 72 | 94 | 86 | 175 |
| 80 | 120 | 156 | 86 | 112 | 108 | 220 |

- Vergleich mit blauen Waffen (Median, Stufe ± 2): 15–55 fast gleich. 1H: 42 (60), 72 (70), 130 (80). 2H: 54, 93, 169. Die Originale sind also bei 60–70 klar stärker, bei 80 schwächer.
- Für die Stufen 1, 5 und 10 gibt es **keine** blauen Waffen mit `RequiredLevel` > 0. Armbrust, Faust-, Wurf- und Stangenwaffen haben auch darüber Lücken.
- Vorschlag: DPS bis 55 aus der DBC-Spalte, ab 60 aus dem Median der Blauen über die ganze Waffengruppe, nie fallend. Schild (Rüstung, Blockwert) und Nebenhand wie die Rüstung aus `item_template`.
- Unsere Items nutzen keine Skalierung, sondern feste `dmg_min1`/`dmg_max1`/`delay`. `_ApplyWeaponDamage` nimmt diese bei `ScalingStatValue = 0`.

### 3. Zwei gleiche Einhandwaffen
- Funktioniert laut Code: `UpdateInventory` geht nach Slots vor, jedes Item hat seine eigene GUID. Nötig sind `maxcount = 0`, kein Flag 0x80000 (einzigartig angelegt) und `InventoryType = 13`, sonst passt die Waffe nicht in beide Hände.
- `_ApplyItemMods` setzt Grundschaden und Tempo je Hand und berechnet den Schaden im Charakterfenster neu.
- Tempo über alle Stufen gleich halten: Es steuert Normalisierung, Auslösechance pro Minute und Spielgefühl.
- Dauerhafte und temporäre Verzauberungen (Kreuzfahrer, Gifte, Waffenöle) hängen am Item und bleiben samt Restzeit erhalten.
- „Nur für Zweihänder“ und Mindeststufe prüft der Kern nur beim Verzaubern. Mungo braucht ein Item ab Stufe 35, Berserker und Massaker ab 60 (`RequiredLevel`). Sinkt die Stufe danach, wirkt die Verzauberung weiter: Ein Twink könnte Mungo auf Stufe 1 tragen.
- Auren, die eine Waffe verlangen, fallen beim Umwandeln weg, wenn keine zweite passende Waffe angelegt ist. Beim Levelaufstieg macht der Kern das in `GiveLevel` ohnehin. Passive kommen sofort zurück.
- Entwaffnet beim Levelaufstieg: Der neue Schaden gilt, sobald die Entwaffnung endet.

### 4. Titanengriff
- Mit Titanengriff erlaubt der Kern 2H-Schwert, -Axt und -Streitkolben in der Nebenhand, keine Stangenwaffen oder Stäbe. Sobald eine Zweihandwaffe dabei ist, gelten -10 % Schaden (Aura 49152).
- Ohne Titanengriff kann dort keine Zweihandwaffe liegen. `AutoUnequipOffhandIfNeed` legt sie bei Talentreset, Wechsel der Talentgruppe und Zonenwechsel in die Tasche oder schickt sie per Post.
- Die Umwandlung prüft die Anlegbarkeit nicht und ändert die Waffenart nicht, also passiert dabei nichts Besonderes. Einhandwaffen in der Nebenhand werden normal umgewandelt.
- Sinkt das Level und kostet das Talente, setzt der Kern sie zurück **bevor** unser Hook läuft. Die Waffe liegt dann schon in Tasche oder Post, beides durchsuchen wir.

### 5. Fernkampf-Slot
- Bogen = InvType 15, Gewehr/Armbrust/Zauberstab = 26, Wurfwaffe = 25.
- Munition: Der Kern berechnet ihren Bonus bei jeder Umwandlung neu. Bei gleicher Waffenart bleibt alles erhalten. Ein Wechsel von Bogen zu Gewehr ergäbe 0 Munitionsschaden und „keine Munition“.
- Munition skaliert nicht mit, der Jäger muss sie weiter selbst passend kaufen (`InfiniteAmmo.Enabled = 0`).
- Automatischer Schuss und Zauberstab-Schießen brechen beim Umwandeln ab. Beim Levelaufstieg tut das schon der Kern.
- Zauberstäbe: Die Schadensart (`dmg_type1`) muss je Set fest sein. Zielfernrohre haben teils ein eigenes Mindestlevel.
- Wurfwaffen: nicht stapelbar mit Haltbarkeit 0 verbrauchen sich nicht.
- Paladin, Schamane, Druide und Todesritter tragen hier Relikte. Dafür gibt es ebenfalls kein Original, Vorschlag: weglassen.

### 6. Optik
- `ItemDisplayInfo.dbc` (57.986 Zeilen) kennt nur Modell, Textur und Icon, keine Waffenart. Deshalb über `item_template` suchen: gleiche Klasse, Unterklasse und InventoryType, Qualität 3–4, Levelbereich. Alle so gefundenen DisplayIDs sind in der Client-DBC vorhanden.
- Auswahl je Art: Dolch 276, 1H-Schwert 245, 1H-Streitkolben 241, Stab 221, Zauberstab 122, Axt 113 (1H) und 117 (2H), 2H-Schwert 114, 2H-Streitkolben 110, Faust 103, Stange 87, Gewehr 82, Bogen 79, Armbrust 46, Wurf 31.
- Danach nach Modellname filtern (z. B. `Sword_1H`, `Stave_2H`). Einzelne Items tragen ein artfremdes Modell, etwa ein Stab mit `Polearm_2H`.
- Bei Fernkampfwaffen steckt auch der Geschosseffekt in der DisplayID, also nie eine ID aus einer anderen Waffenart nehmen.
- Klassenthema: Stichworte im Itemnamen liefern wenig (Bogen: 2 Treffer), der Texturname verrät nur die Farbe. Vorschlag: Der Generator listet 5–10 Kandidaten je Art und Levelbereich, der Nutzer wählt im Spiel, das Ergebnis steht fest als `display` in `sets.yaml`.
- `Item.dbc` braucht zusätzlich `SheatheType` und `Material` vom Vorbild, sonst sitzt die weggesteckte Waffe falsch.

### Risiken
1. **Slot-Reihenfolge:** Der Generator leitet die Item-ID aus der Reihenfolge in `slots` ab. Neue Slots nur hinten anhängen, sonst verschieben sich vorhandene IDs. Platz ist für 41 weitere Slots je Set.
2. **Rüstungswerte:** `assign_secondaries` verteilt Sekundärwerte über alle Slots. Waffen in derselben Liste würden vorhandene Rüstung verändern, deshalb getrennt rechnen.
3. **Fehlende Fertigkeit:** Waffenart je Set so wählen, dass die Klasse sie kann oder früh lernt.
4. **Client:** Wie er eine umgewandelte angelegte Waffe in der Hand anzeigt, belegt der Quellcode nicht. Zuerst testen.
5. **Waffen-DPS wirkt stärker als Rüstungswerte.** `power_factor` 1.10 ergäbe bei 80 rund 143 DPS (1H) gegenüber 120 beim Original.

### Entscheidungen des Nutzers (2026-12-20)
Sie ersetzen abweichende Vorschläge aus der Recherche oben.

1. **Waffenfertigkeit:** Das Modul lehrt sie (`CustomHeirloom.TeachWeaponSkill`, Standard 1), wenn ein Charakter eine Erbstück-Waffe erhält (`OnPlayerStoreNewItem`, Entnehmen aus der Post) und beim Login, falls er eine besitzt und die Fertigkeit fehlt. Nur wenn die Klasse das Item laut `AllowableClass` benutzen darf und die Waffenart grundsätzlich lernen kann. `AlwaysMaxWeaponSkill = 1` setzt der Nutzer selbst, es steht als Empfehlung in der README.
2. **Waffenarten je Set:** stehen in `sets.yaml` unter `set_weapons`, die Arten selbst unter `weapon_types`. Bestehende Slot-Nummern und IDs bleiben, neue kommen hinten an.
3. **Kalibrierung:** Referenz sind die Original-Erbstück-Waffen, DPS aus `ScalingStatValues.dbc`, Faktor 1.0 (`budget.weapon_power_factor`). Arten ohne Original werden von der nächstverwandten abgeleitet, der Bericht vermerkt das. Der Schild rechnet wie die Rüstung (Nachtrag), die Nebenhand folgt blauen und grünen Items. Waffen werden getrennt gerechnet, die Rüstung ändert sich nicht (Test).
4. **Verzauberungen** auf abgesenkten Items bleiben aktiv. **Relikte und Wurfwaffen** entfallen.
5. **Optik:** Der Generator schlägt je Waffe und `looks`-Bereich 5 Kandidaten vor. Bis zur Auswahl gilt der erste. Gewählt für `warrior_tank`: die Looks der Tabelle unten. Schwert 1–39 ist das rote Langschwert der Scharlachroten Wächter (10825), vom Nutzer bestätigt.
   **Leitlinie für alle Sets:** schlichte Looks auf den frühen Stufen, epische auf den späten, passend zur Entwicklung des Charakters. Dafür bekommen die Sets mehr als zwei `looks`-Bereiche, die übrigen Sets folgen nach dem Test mit `warrior_tank`:

   | Stufen | Rüstung | Schwert | Schild |
   |---|---|---|---|
   | 1–19 | rote Kette (Raider's, 9783 ff.), Helm 10408 | 10825 | Standard Issue Shield (4263) |
   | 20–39 | Scharlachroter Kreuzzug (Set 163), Helm 7719, Schultern 6597, Umhang 12253 | 10825 | Aegis of the Scarlet Commander (7726) |
   | 40–59 | Schlachtrüstung der Ehre (Set 189), Umhang 18495 | Protector's Sword (19555) | Aegis of Stormwind (1203) |
   | 60–69 | Battlegear of Wrath (Set 218), Umhang 19378 | Quel'Serrar (18348) | Elementium Reinforced Bulwark (19349) |
   | 70–80 | Onslaught Armor (Set 673), Umhang 32331 | King's Defender (28749) | Bulwark of Azzinoth (32375) |

   `itemset` und `items` je Bereich nehmen Vorlagen jeder Qualität, sie wirken nur auf die Optik.

### Umsetzung (warrior_tank: Einhandschwert, Schild)
- **IDs:** Jeder Slot hat in `sets.yaml` eine feste Nummer (`index`): Rüstung 0–8, Waffenarten 9–22. Schwert 950180–950196, Schild 950200–950216. Eine Waffenart hat in jedem Set dieselbe Nummer, sie lässt sich also später ergänzen, ohne dass sich IDs verschieben.
- **Schwert:** DPS und Werte-Budget von Venerable Dal'Rend's Sacred Charge (42945). Battleworn Thrash Blade (44096) taugt nicht als Referenz, weil ein Teil seiner Stärke in einem Zauber steckt. Tempo 2,8 wie das Original, InventoryType 13, damit zwei gleiche tragbar sind.
- **Schild:** rechnet wie die Rüstung: Kurve der Original-Erbstück-Brust x Verhältnis Schild/Brust, Faktor 1.0. Das Verhältnis wird je Stufe an blauen Items gemessen (zu wenige Treffer: grüne x Faktor blau/grün), dann gilt der Median.
  - **Rüstung:** getrennt für die Phasen vor und ab dem Wechsel der Rüstungsklasse bei 40. Ab 40 gilt der Median dieser Phase (x 3,348). Unter 40 gilt das Verhältnis der jeweiligen Stufe, weil es dort von 2,2 auf 4,7 steigt. Ein Median (x 2,795) ergäbe auf Stufe 35 nur 707 und einen Sprung von x 2,27. So sind es 1197 und 1607 (x 1,34, blaue Schilde x 1,38). Gilt für alle Sets mit Schild (Krieger, Paladin, Schamane), Jäger haben keinen.
  - **Werte-Budget** (x 0,557) und **Block** (x 1,126, folgt dem Werte-Budget der Brust, weil eine Brust keinen Block hat): ein Median über alle Stufen, denn das Budget springt beim Klassenwechsel nicht.
  - Stufe 80: 7008 Rüstung, 161 Block, unter allen blauen Schilden mit Itemlevel 200 (7278 / 204). Nebenhände folgen weiter blauen und grünen Items.
- **Abgeleitet:** Einhandaxt vom Einhandschwert, Stangenwaffe von der Zweihandaxt, Zauberstab mit eigener DPS-Spalte und den Werten des Bogens.
- **Sekundärwerte:** Schild oder Nebenhand wählen zuerst (Schild immer mit Blockwert), die Waffe nimmt bevorzugt die übrigen.
- **Zauberwaffen:** Die Originale haben zusätzlich zum Budget feste Zaubermacht (Flag 0x8000). Der Generator übernimmt sie.
- **Optik-Vorschläge:** gleiche Waffenart, passendes Modell und gleiche Trageposition. Danach zählen Stichworte im Namen (`theme`) und Werte, die zum Set passen. Auswahl eintragen unter `set_weapons.<Set>.items`, z. B. `items: { 1: { sword_1h: 20440 }, 40: { shield: 18825 } }` (ID des Original-Items).
- **Modul:** `HeirloomCore::LearnWeaponSkill` sucht zur Fertigkeit des Items den Proficiency-Zauber in den DBCs. Das Mindestlevel des Waffenmeisters (Stangenwaffen ab 20) gilt dabei nicht.
- **Tests:** `python3 -m pytest tools/tests`, rund 1 Minute, über alle 19 Sets.
- **Stand 2026-12-20:** freigegeben und gebaut, Client-Patches liegen in `tools/output/`. Noch nicht im Spiel getestet.

### Test im Spiel (nach Neustart und neuem Client-Patch)
1. `.additem 950180` und `.additem 950200` auf Stufe 1: Name, Icon, Tooltip auf beiden Clients, Anzeige in der Hand und weggesteckt.
2. Schaden und Tempo im Charakterfenster, dann `.levelup 4`: neue Stufe ohne Relog, Waffe bleibt in der Hand.
3. Fertigkeit, Gegenprobe: Ein Magier oder Schurke **ohne** Schwertfertigkeit bekommt 950180 per `.additem`, auf einem zweiten Charakter per Post. Er lernt nichts, weil `AllowableClass` nur Krieger erlaubt, auch nicht nach einem Relog.
4. Fertigkeit, Positivfall: Mit `warrior_tank` nicht prüfbar, weil Krieger Schwert und Schild von Anfang an können (`playercreateinfo_skills`). Nachholen mit dem ersten Set, dessen Klasse die Waffenart erst lernen muss (z. B. Jäger und Stangenwaffe): per `.additem`, per Post und beim Login (Option auf 0, Waffe geben, Option auf 1, neu einloggen).
5. Blocken: Nach `.levelup` einmal `.maxskill`, sonst bleibt die Verteidigung auf 1 und die Blockchance steht auf 0 %. Danach muss sie über 0 % liegen.
6. Zwei gleiche Schwerter ab 20 mit Beidhändigkeit, `.levelup 5`: beide umgestellt, Schaden je Hand richtig.
7. Kreuzfahrer auf das Schwert, Stufenwechsel nach oben und unten: Verzauberung bleibt.
8. Schild von Stufe 35 auf 40: Rüstung steigt von 1197 auf 1607.

## Phase A: Stufen, Waffentempo, Schild, Hals und Ringe (Plan)

Stand 2026-12-21: Phase A und B freigegeben, Phase A in Umsetzung. Umsetzung auf dem Klon, Neustart macht der Nutzer nach einem VM-Snapshot.

### A1. Stufenliste statt Intervall
- `sets.yaml`: `global.tiers: [1, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 64, 67, 70, 73, 76, 78, 80]`,
  `tier_interval`, `min_level` und `max_level` entfallen (`max_level` wird zum letzten Eintrag, der Generator liest es
  nur noch aus der Liste).
- ID-Schema bleibt: `950000 + id_index x 1000 + index x 20 + Stufenindex`. Bisher 17 Stufen (Index 0–16), neu 20.
  Index 0–12 (1 bis 60) bleiben gleich, 13–16 ändern ihr Level (65→64, 70→67, 75→70, 80→73), 17–19 kommen dazu.
- Nachweis "0 entfernt": `release.py` zeigt den Diff; ich zeige die Zählung (entfernt, geändert, neu) je Set.
- Umwandlung: Der Server wählt die höchste Stufe ≤ Charakterlevel aus `mod_custom_heirloom_tier`, also ohne
  Codeänderung. Ein Level-65-Charakter mit Index 13 behält die ID (nur die Werte ändern sich), Level 70 geht von
  14 auf 15, Level 80 von 16 auf 19.
- Abfrage vor dem Neustart: alle Erbstücke in Inventar, Bank und Post (`item_instance`, `character_inventory`,
  `mail_items`, `characters.level`) mit alter ID, neuer Ziel-ID und Grund. Ergebnis zeige ich im Bericht.
- Tests: höchstens 20 Einträge, streng aufsteigend, ganzzahlig 1–80, erster Eintrag ≤ jedem `start_level`.
  `test_released_ids_stay` prüft weiter, dass keine freigegebene ID verschwindet.
- Doku: SETS.md (Regel 3 neu: Level der Stufen änderbar, höchstens 20, IDs nach dem Umzug auf den echten Server nie
  ändern), UPDATING.md (gleiche Regel in der Checkliste), NEUE_ITEMS.md, CHANGELOG.
- Hinweis für die Clients: geänderte Werte zeigt der Tooltip erst nach Löschen des `Cache`-Ordners (steht in README).

### A2. Waffentempo
- Neu: `set_weapons.<Set>.delay: { <Waffenart>: <ms> }`, geht vor `weapon_types.<Art>.delay` und dem Original.
- Schurke: `sword_1h: 2600`, `dagger: 1400`. Verstärker: `axe_1h: 2600`. Krieger-DPS: `axe_1h: 2600`.
  Todesritter-DPS: `sword_1h: 2600`.
- DPS bleibt auf Original-Niveau, der Schaden je Treffer folgt aus DPS x Tempo (bestehende Formel `damage()`).
- SETS.md Regel 4 anpassen: Tempo darf sich ändern, weil die Umwandlung angelegter Waffen ohnehin über
  `_ApplyItemMods` läuft; Art und `inventory_type` bleiben gesperrt. Test: Tempo gleich über alle Stufen eines Sets.

### A3. Schild warrior_tank 40–59 und Fraktions-Optiken
- Light's Shield (62977) gibt es im 3.3.5a-Client nicht: `Item.dbc` endet bei 56806 (bereits geprüft), das Modell
  stammt aus Cataclysm.
- Ersatz: 5 Schilde mit Itemlevel ca. 40–65, Modell `Shield`, ohne Wappen und ohne typischen Fraktionsstil
  (Namen, Modellnamen und Icons prüfen, PvP-Händlerware und Ruf-Items aussortieren). Den besten setze ich ein,
  die anderen vier nenne ich im Bericht.
- Alle Sets durchsuchen: `looks` und `set_weapons.items` gegen Namen/Modelle mit Lion, Stormwind, Alliance, Horde,
  Orgrimmar, Kor'kron, Warsong, Silverwing, Frostwolf, Stormpike, Grand Marshal/Warlord und PvP-Sets (Itemsets der
  Rangbelohnungen). Ergebnis als Liste im Bericht, geändert wird nur der Schild, der Rest nach deiner Auswahl.

### A4. Hals und Ringe nach Kategorien
- Neue Slots: `neck` (index 23, InventoryType 2), `ring_a` (24) und `ring_b` (25, beide InventoryType 11).
- Neuer Abschnitt `categories` mit `id_index`, `classes` (Liste von Sets), Namen en/de, `weights`, Sekundärwerten
  je Ring und Icon-DisplayIDs:
  str_dps 19, agi_dps 20, caster_dps 21, healer 22, str_tank 23, agi_tank 24.
  `AllowableClass` = Oder der Klassenmasken aller Sets der Kategorie.
- Reserviert für Phase C (Schmuckstücke): `id_index` 25–30 in derselben Reihenfolge, Slots 26 (`trinket_proc`) und
  27 (`trinket_use`).
- ID-Bereich: höchster `id_index` 30 → 980000–980999, höchster Slot 27 → +540+19. Alles in 950000–999999,
  Platz bleibt bis `id_index` 49. Der Generator prüft das bereits (Zeile 47) und bekommt eine Prüfung für `id_index`.
- Stufen: wie Rüstung, ab der kleinsten `start_level` der Kategorie (str_dps/str_tank ab 1, Todesritter tragen ab 55).
- Kalibrierung: Verhältnis Hals bzw. Ring zu Brust bei blauen und grünen Items (Median über alle Stufen, wie beim
  Schild), angewendet auf die Brust-Kurve der Original-Erbstücke, Faktor 1.0. Keine Rüstung. Höchstens 5 Werte.
- Die zwei Ringe unterscheiden sich in den Sekundärwerten (z. B. str_dps: Ring A Kritisch + Treffer, Ring B Tempo +
  Rüstungsdurchschlag). Beide mit Flag "Einzigartig anlegbar" (ITEM_FLAG_UNIQUE_EQUIPPABLE), getrennte Einträge,
  also gleichzeitig tragbar.
- Icons: vorhandene Hals-/Ring-DisplayIDs aus Original-Items, passend zur Kategorie (Vorschlag in `sets.yaml`).
- Namensvorschläge en/de in `sets.yaml`, z. B. "Pendant/Band/Signet of the Vanguard" / "Anhänger/Reif/Siegel der
  Vorhut" (str_dps); alle sechs Kategorien bekommen eigene Vorschläge zum Prüfen.
- Modul: `.heirloom give` und der Upgrade-Durchlauf brauchen die Kategorie-Sets. Ein Charakter bekommt alle
  Kategorien, deren Klassenmaske passt (Feral also beide). Prüfen, ob `HeirloomMgr` eine Klasse je Set annimmt.
- Tests: Klassenmasken, einzigartig anlegbar, keine Rüstung, Werte steigen, Ringe unterschiedlich, ID-Bereich.
- **Ergänzung des Nutzers (2026-12-21):** Gleiche Prüfung wie beim Schild. Kein Sprung zwischen zwei Stufen darf
  größer sein als der Sprung der Original-Erbstück-Brust zwischen denselben Stufen. Verletzt der Median über alle
  Stufen das, gilt das Verhältnis je Stufe (wie beim Schild unter 40). Ein Test sichert das ab.

### A5. Abschluss
- Bericht: Brust warrior_tank auf allen 20 Stufen, Hals/Ringe je Kategorie auf 20/40/60/70/80, Schild-Kandidaten,
  Fraktions-Optiken, Umwandlungs-Abfrage.
- `pytest`, `generate.py` ohne `--set`, `release.py` (Diff zeigen), nach deinem Okay `--yes`, Build, Patches
  (beide Sprachen), Commit, Push. Neustart machst du nach dem Snapshot.
- **Stand 2026-12-21:** umgesetzt und freigegeben. Kein C++ geändert, also kein Build nötig.
  Umwandlung auf dem Klon: 21 Erbstücke (Boomkin 56, Huntress 10), alle bleiben auf ihrer ID.
- **Nachträge des Nutzers vor der Freigabe:**
  - Tank-Accessoires: Ausdauer auf jedem Teil der höchste Wert, kein Sekundärwert über 60 % davon (Test).
    str_tank: Ausdauer 40, Stärke 10, Verteidigung 20, Ausweichen 10, Parieren 10, Waffenkunde 5, Treffer 5.
    agi_tank: dieselben Gewichte mit Beweglichkeit statt Stärke, ohne Parieren.
  - Schilde: warrior_tank 40–59 Stoneshell Guard (11631); paladin_heal 1–19 Shield of the Faith (1547),
    Alternativen Wall Shield (1202), Tribal Warrior's Shield (4967); paladin_tank 40–59 Impenetrable Wall (15667),
    Alternativen Deflecting Tower (3987), Valorous Shield (8282).
  - Übrige Fraktions-Optiken bleiben (Kresh's Back, Klassik-Waffen im Horde-Stil, Scharlachroter Kreuzzug).
- **Test im Spiel 2026-12-21:** bestanden, Ergebnis in [PLAYTEST.md](PLAYTEST.md#ergebnisse). Einzige Auffälligkeit:
  Hals und Ringe auf Stufe 80 nur Itemlevel 194. Daraus folgt der Zwischenschritt "Einheitliches Itemlevel".

## Zwischenschritt: Einheitliches Itemlevel (erledigt)

Stand 2026-12-21: umgesetzt und freigegeben. Alle Items derselben Stufe haben dasselbe Itemlevel, über alle Slots und
Sets, später auch die Schmuckstücke. Kurve: blaue Brustteile aller Rüstungsklassen (Stufe 60 = 65, Stufe 80 = 200),
vom Nutzer bestätigt. Nur `item_template.ItemLevel` geändert (2182 Zeilen, 0 entfernt), kein Build, kein neuer Patch.
Test `test_same_tier_same_item_level`.

## Phase B: Erbstück-Quartiermeister

**Stand 2026-12-21: umgesetzt, gebaut und freigegeben** (Neustart durch den Nutzer nach Snapshot). Abweichungen und
Ergänzungen zum Plan unten:
- Entscheidungen des Nutzers: Variante „Rollen über das Gossip-Menü“ (nicht über eine Händlerliste, weil der Preis
  aus der Config kommen soll); Auswahl nach Regeln (je Slot und Wert die stärkste Stufe; ohne Sammelberufe, Angeln,
  Reittiertempo, Töter, Einzelwiderstände; alle Waffen-Effekte, Laufgeschwindigkeit, Bedrohung +/−, Klingenbarrikade
  und Blutsauger mit „ab Level 75“). Ergebnis: 55 Rollen, nach dem Playtest 50 (fünf schwache entfernt), in
  `tools/enchants.yaml`, markiert in [VERZAUBERUNGEN.md](VERZAUBERUNGEN.md).
- **Test im Spiel 2026-12-21:** alle Punkte bestanden, alle 11 Positionen passen. Ergebnis in
  [PLAYTEST.md](PLAYTEST.md#ergebnisse).
- 11 statt 9 Positionen: zusätzlich Shattrath (neben Khadgar) und Dalaran (neben Erzmagier Pentarus, Krasus'
  Landeplatz). Positionen in `tools/npcs.yaml`, Blockformat mit `position: [x, y, z, o]`.
- Preis je Teil bzw. je Rolle, Item-Preis nur aus den Taschen. Ungültige Config: nichts wird ausgegeben (statt
  verschenkt), Meldung im Log und in `.heirloom check`.
- Menütexte aus dem neuen Pflichtfeld `role` je Set und Kategorie in `sets.yaml`.
- Seiten mit 20 Rollen (Kern und Client: höchstens 32 Einträge je Menü).
- Kein neuer Client-Patch: `item_dbc` ändert sich nicht, NPC und Menü kommen vom Server.

### NPC und Menü
- Neuer Gossip-NPC "Heirloom Quartermaster" / "Erbstück-Quartiermeister" (`creature_template` mit freier ID,
  Name deDE in `creature_template_locale`, Faction 35, Flags Gossip), C++-Skript `npc_heirloom_quartermaster`.
- Menü: nur Sets der eigenen Klasse, dazu die passenden Kategorien (Hals/Ringe, später Schmuckstücke).
  Auswahl gibt alle fehlenden Teile in der Stufe für das Level. "Fehlend" heißt: kein Item desselben Sets und Slots
  in Inventar, Bank oder Post. Waffen wie bei `.heirloom give`. Voller Rucksack: Rest per Post.
- Die Ausgabe nutzt die bestehende Logik von `.heirloom give`, Kern-Aufrufe bleiben in `HeirloomCore.cpp`.

### Preis (Config)
- `CustomHeirloom.Vendor.CostType` (0 keine, 1 Gold, 2 Item), `.CostAmount`, `.CostItem`; getrennt für Sets und für
  Rollen (`CustomHeirloom.Scrolls.*`). Standard: kostenlos. Bezahlt wird erst, wenn die Ausgabe sicher klappt.

### Verzauberungs-Rollen
- Aus `Spell.dbc`: Effekt 53 (ENCHANT_ITEM), `BaseLevel` 0; dazu die Rollen-Items aus `item_template`
  (Klasse 0, Unterklasse 6, `spellid_1` = Zauber). Slot aus `EquippedItemClass`/`InventoryTypeMask`/`SubClassMask`.
- Nur Umhang, Brust, Armschienen, Handschuhe, Stiefel, Schild, Einhand, Zweihand; ausdrücklich kein Kopf,
  keine Schultern, keine Beine (Entscheidung des Nutzers). Liste en/de mit Item-IDs, nach Slot
  gruppiert, als Datei in `docs/`. Du wählst aus, die Auswahl kommt in `sets.yaml`.
- **Entscheidung des Nutzers (2026-12-21):** Es bleibt bei `BaseLevel` 0, höhere Verzauberungen bringt der Spieler
  selbst mit.
- Zusätzlich `RequiredLevel` der Rollen-Items in `item_template` prüfen. Hindert es Twinks am Benutzen, gibt es als
  Alternative den Menüpunkt "Verzaubern lassen": Der Quartiermeister setzt die Verzauberung direkt auf das angelegte
  Item im gewählten Slot (gleiche Auswahl, gleicher Preis aus der Config). Der Bericht zu Phase B nennt die
  betroffenen Rollen und empfiehlt eine der beiden Varianten.

### Positionen
- 8 Startgebiete (Northshire, Coldridge Valley, Shadowglen, Ammen Vale, Valley of Trials, Camp Narache, Deathknell,
  Sunstrider Isle) und Acherus, je neben einem bekannten NPC, Koordinaten aus `creature`.
- Spawns in einer neuen `tools/npcs.yaml`, der Generator schreibt daraus Modul-SQL mit festen GUIDs aus einem
  freien Bereich; Freigabe wie immer über `release.py`.
- Rückschreiben nach `.npc move`: `tools/export_npcs.py` liest die Positionen der Quartiermeister aus `creature`
  und aktualisiert `tools/npcs.yaml` (Diff zeigen), danach generieren und freigeben.

### Aufwand und Risiken Phase B
- Rund 2 Tage. Risiko: Doppelte Ausgabe bei schnellem Klicken (Prüfung je Klick, Ausgabe in einer Transaktion),
  Spawns kollidieren mit Kern-Updates (freier GUID-Bereich, Prüfung im Generator).

## Phase C: Schmuckstücke

**Stand 2026-12-21: Prototyp `str_dps` im Spiel getestet, alle Punkte bestanden**
([PLAYTEST.md](PLAYTEST.md#ergebnisse)). **Alle sechs Kategorien ab Level 1 umgesetzt, vom Nutzer abgenommen
(Buff-Namen der On-Use-Schmuckstücke von agi_dps, str_tank und agi_tank umbenannt), gebaut und freigegeben.** Test im
Spiel steht aus ([PLAYTEST.md](PLAYTEST.md#schmuckstücke-aller-kategorien-phase-c)), Einzelheiten im Abschnitt „Übrige fünf
Kategorien“ unten.

**Regel (Entscheidung des Nutzers, 2026-12-21):** Der Quartiermeister gibt immer alle Teile eines Sets samt Hals, Ringen
und Schmuckstücken auf einmal. Kein Teil darf eine Levelsperre haben, die einen zweiten Besuch nötig macht. Kleine Werte
auf den niedrigen Stufen sind in Ordnung. Test `test_on_every_tier_from_level_1`, im Modul `test_no_level_lock_in_the_module`.

### Ab Level 1 (Änderung nach dem Prototyp-Test)
- Schmuckstücke gibt es auf allen 20 Stufen, für alle sechs Kategorien. `trinkets.min_level` entfällt (der Generator
  lehnt es ab), `use.buffs` beginnt bei Level 1. Neu sind die Stufen 1, 5, 10, 15 von `str_dps` mit den bisher
  freien Indizes 0–3: keine bestehende Item- oder Spell-ID ändert sich, `release.py` meldet 0 geändert, 0 entfernt.
- Die Sperre unter der niedrigsten Stufe ist aus dem Modul entfernt (`SetInfo::MinLevel`, Quartiermeister,
  `.heirloom give`).
- Jeder passive Wert und jeder Buff mindestens 1. `str_dps` On-Use auf 1–49 Angriffskraft, ab 50 Rüstungsdurchschlag.
- Der passive Wert ist auf allen Stufen derselbe (also auch Trefferwertung auf Stufe 1), `stat_min_level` gilt für
  Schmuckstücke nicht: Das Item soll auf allen Stufen gleich aussehen.

### Übrige fünf Kategorien
- Auslöser je Kategorie (`trinkets.procs`), Chance und interne Abklingzeit von der Vorlage:
  Nah- und Fernkampf Grim Toll (60436: 15 %, 45 s) für `str_dps`, `agi_dps`;
  schädliche Zauber Flare of the Heavens (64714: 10 %, 45 s, Treffer schädlicher Zauber) für `caster_dps`;
  Heilzauber Forethought Talisman (60529: 20 %, 45 s, nur Heilung) für `healer`;
  erlittene Nahkampftreffer The Black Heart (67653: 25 %, 50 s) für `str_tank`, `agi_tank`.
  Verworfen: Petrified Twilight Scale und Commendation of Kael'thas (Skript „unter 35 % Gesundheit“), Sundial of the
  Exiled (überschreibt die `ProcFlags` in `spell_proc`, sonst gleichwertig).
- Buff-Vorlagen: Beweglichkeit 60233 (Greatness, 15 s), Zaubermacht 64713 (Flare of the Heavens, 10 s) bzw. für Heiler
  60479 (Forge Ember, 10 s), Ausweichwertung 75477 (Scaly Nimbleness, 10 s), kritische Trefferwertung 24543 (Hazza'rah's
  Charm of Destruction, 20 s; das einzige reine Krit-On-Use mit 20 s), Tempo 64527 (Platinum Disks of Swiftness) bzw.
  für Heiler 67683 (Shard of the Crystal Heart), Rüstung 65011 (Furnace Stone, 20 s).
- Rüstung in Punkte: Seal of the Pantheon (3570 Rüstung, Itemlevel 187) gegen Tome of Arcane Phenomena (256 Tempo),
  Furnace Stone (5152, Itemlevel 219) gegen Energy Siphon und Royal Seal of King Llane; Median 14,0 Rüstung je Punkt.
- Passive Werte: `agi_dps` Trefferwertung / Angriffskraft, `caster_dps` kritische Trefferwertung / Zaubermacht,
  `healer` Mana alle 5 s / Zaubermacht, `str_tank` und `agi_tank` Ausdauer / Verteidigung (jeweils Proc / On-Use).
- Item-IDs aus `id_index` 26–30, Spells aus `spell_index` 1–5 (81100–81559). Healer und Zauber-DPS haben eigene
  Spells, Namen und Proc-Texte.

### Umsetzung Prototyp str_dps
- `sets.yaml`: `trinket_slots` (26, 27) und `trinkets` mit `min_level: 20` (inzwischen entfallen), Spell-Bereich, Vorlagen und Gruppe
  `str_dps` (`id_index` 25, `spell_index` 0). Felder in [SETS.md](SETS.md#trinket_slots-trinkets).
- Vorlagen: Proc-Aura Grim Toll (60436, 15 % bei Nah- und Fernkampftreffern, 45 s intern), Proc-Buff Darkmoon Card:
  Greatness Stärke (60229, 15 s), On-Use Loatheb's Shadow (60439, Angriffskraft, 20 s) und Incisor Fragment (60299,
  Rüstungsdurchschlag, 20 s; bis zu 6 Stapel, ohne Abbau im Kern, die Kopie ohne Stapel), Abklingzeit vom Item Incisor
  Fragment (37723: 2 min, Kategorie 1141, 20 s). Optik: Grim Toll (40256) und Incisor Fragment (37723).
  Einen sauberen On-Use mit Rüstungsdurchschlag gibt es sonst nicht; Darkmoon Card: Greatness selbst löst per Skript
  aus und taugt nicht als Proc-Vorlage.
- Passive Werte: Proc Trefferwertung, On-Use kritische Trefferwertung.
- Kalibrierung: passiver Wert wie beim Hals (Original-Brust x Verhältnis Schmuckstück/Brust bei blauen Items, nur die
  passiven Werte, gemessen ab Stufe 70: 0,470). Proc-Durchschnitt = passiver Wert x 1,006 (Median von 42 echten
  Procs), On-Use = Proc x 1,25. Echte On-Use-Schmuckstücke liegen bei 0,667 (28 Stück), unsere also deutlich darüber,
  wie entschieden.
- C++: Sets und Kategorien, deren niedrigste Stufe über dem Level liegt, zeigt der Quartiermeister nicht, `.heirloom
  give` lehnt ab (am 2026-12-21 wieder entfernt, siehe Regel oben). Sonst keine Änderung, Umwandlung und Ausgabe laufen über `set_id` und Slot wie bisher.
- Die zwei Grenzen aus dem ersten Bericht sind auf Wunsch des Nutzers behoben: Abklingzeit beim Stufenwechsel wird
  übertragen, zwei Teile desselben Sets und Slots lassen sich nicht gleichzeitig anlegen (Einhandwaffen ausgenommen).
  Einzelheiten und wann es zwei Stufen überhaupt gibt: [ARCHITECTURE.md](ARCHITECTURE.md#abklingzeit-beim-stufenwechsel).

Umsetzung nach Phase B, auf dem Klon. Je Kategorie zwei Schmuckstücke: eins mit Proc, eins mit On-Use, beide mit
einem passiven Wert. Keine komplexen Effekte (kein Schaden, keine Heilung, keine Stapel), nur Wertebuffs. Das On-Use
ist im Schnitt etwa 25 % stärker als das Proc. Vorgehen: erst Prototyp `str_dps`, dann die übrigen Kategorien.

| Kategorie | Proc | On-Use |
|---|---|---|
| `str_dps` | Stärke | Rüstungsdurchschlag (Stufe 1–49 Angriffskraft) |
| `agi_dps` | Beweglichkeit | Kritisch |
| `caster_dps` | Zaubermacht | Tempo |
| `healer` | Zaubermacht | Tempo |
| `str_tank` | Ausweichen | Rüstung |
| `agi_tank` | Beweglichkeit | Rüstung |

### Entscheidungen des Nutzers (2026-12-21)
1. **druid_feral** bekommt beide Kategorien, `agi_dps` und `agi_tank` (wie bei Hals und Ringen in Phase A).
2. ~~**Ab Stufe 20**~~ (ersetzt am 2026-12-21: ab Stufe 1, siehe Regel oben), also 16 Stufen (20 bis 80 der Stufenliste). Kommt bei der Umsetzung ausdrücklich in `sets.yaml` als
   `trinkets.min_level: 20`, bis dahin als Kommentar bei `reserved`.
3. **Abklingzeit:** Das On-Use behält die gemeinsame Kategorie der WotLK-On-Use-Schmuckstücke
   (`spellcategory 1141`, 20 s), verhält sich also wie ein normales WotLK-On-Use. Das Burst-Makro (`/use 13`,
   `/use 14`) funktioniert trotzdem, weil jeder Charakter nur ein On-Use und ein Proc von uns trägt. Tests: Proc und
   On-Use blockieren sich nicht gegenseitig, das On-Use hat Kategorie 1141 mit 20 s.
4. **str_dps On-Use:** bis Stufe 49 Angriffskraft, ab 50 Rüstungsdurchschlag.
5. **Spell-IDs:** Bereich prüfen (Ergebnis unten).
6. **README:** Hinweis, dass der Client-Patch ab Phase C die `Spell.dbc` enthält und mit anderen Patches kollidiert,
   die ebenfalls die `Spell.dbc` ändern.
7. **Spell.dbc in beiden Patches** (`patch-enUS-4.MPQ` und `patch-deDE-4.MPQ`). Weil `Spell.dbc` Texte enthält, braucht
   jede Sprache ihre eigene Grundlage (`DBFilesClient/` bzw. `DBFilesClient-deDE/`); die beiden Patches sind ab
   Phase C also nicht mehr identisch. CLAUDE.md dann anpassen.
8. **IDs und Itemlevel:** Item-IDs aus den `id_index` 25–30 (je Kategorie, Reihenfolge wie `str_dps`,
   `agi_dps`, `caster_dps`, `healer`, `str_tank`, `agi_tank`) und Slots 26 (`trinket_proc`) und 27 (`trinket_use`),
   siehe Phase A, A4. Itemlevel aus der gemeinsamen Kurve (`Calibrator.item_level_curve`), der Test
   `test_same_tier_same_item_level` muss die Schmuckstücke mit erfassen.

### Spell-IDs: Prüfung und Wahl
- **Bestand:** `Spell.dbc` (enUS, deDE und Server gleich): 49 839 Zeilen, IDs 1 bis 80 864, 234 Felder,
  936 Byte je Zeile. Die Stringblöcke unterscheiden sich (enUS 2,3 MB, deDE 2,8 MB). `spell_dbc` enthält
  4492 Zeilen, darüber hinaus nur 5 IDs zwischen 100 001 und 200 100 (unter anderem mod-transmog).
- **Datentypen:** `spell_dbc.ID` und `spell_proc.SpellId` sind `int`, alle Spell-Spalten in `acore_characters`
  sind `int unsigned`. Eine harte Grenze bei 950 000 gibt es dort nicht.
- **Bedenken:** Server und Client legen für jede DBC eine Index-Tabelle bis zur höchsten ID an. Der Server
  (`DBCStorage`, `SpellMgr::mSpellInfoMap`) ist schon wegen ID 200 100 so groß. IDs ab 950 000 machen diese
  Tabellen und die Schleifen über alle IDs beim Start knapp fünfmal größer, und das Verhalten des 3.3.5a-Clients
  bei so hohen IDs ist nirgends belegt.
- **Wahl (vom Nutzer bestätigt, 2026-12-21):** **81 000 bis 81 999**, frei in `Spell.dbc` und in `spell_dbc`. Knapp
  über der höchsten Original-ID, die Index-Tabelle des Clients wächst kaum. Da 3.3.5a keine neuen Original-Zauber mehr bekommt, ist der Bereich
  dauerhaft frei. Gebraucht werden 360 IDs (6 Kategorien x 20 Stufen x 3 Spells: Proc-Aura, Proc-Buff,
  On-Use-Buff). Der Generator prüft vor dem Schreiben gegen `Spell.dbc` und `spell_dbc`.

## Erweiterung: Fernkampf-Slot für Krieger und Schurken, Varianten für den Jäger

**Stand 2026-12-23: umgesetzt und freigegeben, Test im Spiel steht aus** (Checkliste in
[PLAYTEST.md](PLAYTEST.md#wurfwaffen-und-fernkampfwaffe-des-jägers)).

### Entscheidungen des Nutzers (2026-12-23)
- `warrior_tank` und `warrior_dps` bekommen eine Wurfaxt, `rogue` ein Wurfmesser. Der Slot ist ein Werteträger mit
  kleinem Budget, die Werte folgen den Gewichten des Sets.
- Der Jäger bekommt Schusswaffe und Armbrust als Varianten neben dem Bogen. Der Quartiermeister fragt, welche er möchte,
  und gibt nur diese. „Vorhanden“ gilt, wenn eine der drei im Besitz ist. `.heirloom give` bekommt dafür einen Parameter.
- **Relikte (Buchband, Totem, Götze, Siegel) bleiben weg.** Paladin, Schamane, Druide und Todesritter behalten einen
  leeren Relikt-Slot.
- Krieger-Tank ab 70 mit PvE-Optik statt Vengeful Gladiator's War Edge (33765): gewählt Arakkoa Talon-Axe (28540, Gegner
  in Dampfkammer und Managruft). Eine Wurfaxt aus einem Raid gibt es in Burning Crusade nicht. Alternative: Blade of Life's
  Inevitability (34349, Sonnenbrunnen), eine Wurfklinge, keine Axt. Terminal Edge (27928) sieht aus wie 33765.
- Slots werden nur hinten angehängt, keine bestehende ID ändert sich (`release.py`: 0 entfernt).

### Umsetzung
- Neue Waffenarten: `throwing_axe` (index 28), `throwing_knife` (29), `gun` (30), `crossbow` (31).
- Werte der Wurfwaffen: Original-Erbstück-Brust x Verhältnis Wurfwaffe/Brust bei blauen Items (`budget: chest`), Median
  0,353 über fünf Stufen (64, 70, 76, 78, 80). Darunter gibt es zu wenige blaue Wurfwaffen, dort gilt derselbe Median.
  Anlegezauber mit Angriffskraft zählen beim Messen mit. Gegenprobe `RandPropPoints.dbc` (blau): 0,31 bis 0,32.
- DPS: Fernkampf-Spalte aus `ScalingStatValues.dbc` über Charmed Ancient Bone Bow (42946). Ein Original-Erbstück als
  Wurfwaffe gibt es nicht. Tempo: Wurfaxt 2,2, Wurfmesser 1,8.
- Schusswaffe und Armbrust haben Werte, DPS und Tempo des Bogens. Das Original der Schusswaffe (44093) trägt Abhärtung
  und ist deshalb nicht die Referenz.
- Haltbarkeit 0 wie bei allen unseren Waffen: Eine nicht stapelbare Wurfwaffe verliert im Kern je Wurf Haltbarkeit
  (`Spell::TakeAmmo`), bei 0 nutzt sie sich nicht ab.
- Varianten: `set_weapons.hunter.variants`, Tabelle `mod_custom_heirloom_variant`, Untermenü beim Quartiermeister,
  zweiter Parameter bei `.heirloom give` ([ARCHITECTURE.md](ARCHITECTURE.md#tabelle-mod_custom_heirloom_variant)).
- Waffenfertigkeit „Wurfwaffen“ (176): Krieger und Schurken haben sie ab der Erstellung (`playercreateinfo_skills`,
  Klassenmaske 9), samt „Werfen“ (2764). `LearnWeaponSkill` greift nur, falls sie fehlt.
