# Playtest: alle Sets im Spiel

## Vorbereitung

1. Worldserver neu starten. Im Log muss `>> Loaded 4569 custom heirloom tiers for 240 set slots` stehen.
2. Neue Patches verteilen und auf jedem Client den Ordner `Cache` löschen, siehe
   [README](../README.md#client-patches-verteilen). Ohne den neuen Patch erscheinen die Items mit Fragezeichen.
3. Im Spiel `.heirloom check`: alles OK?

Nötig ist ein Account mit GM-Level 3.

## Set holen

Mit einem neuen Charakter der Klasse einloggen und den Befehl eingeben. `.heirloom give` ohne Namen zeigt die Sets der eigenen
Klasse.

| Klasse | Befehl | Waffen |
|---|---|---|
| Krieger (Tank) | `.heirloom give warrior_tank` | Einhandschwert, Schild, Wurfaxt |
| Krieger (Schaden) | `.heirloom give warrior_dps` | Zweihandschwert, 2x Einhandaxt, Wurfaxt |
| Paladin (Tank) | `.heirloom give paladin_tank` | Streitkolben, Schild |
| Paladin (Schaden) | `.heirloom give paladin_dps` | Zweihandkolben |
| Paladin (Heilung) | `.heirloom give paladin_heal` | Szepter, Schild |
| Todesritter (Tank) | `.heirloom give deathknight_tank` | Zweihandschwert |
| Todesritter (Schaden) | `.heirloom give deathknight_dps` | Zweihandaxt, 2x Einhandschwert |
| Jäger | `.heirloom give hunter` | Bogen, Stangenwaffe; mit `hunter gun` Gewehr, mit `hunter crossbow` Armbrust statt Bogen |
| Schamane (Verstärkung) | `.heirloom give shaman_enhancement` | 2x Einhandaxt |
| Schamane (Elementar) | `.heirloom give shaman_elemental` | Szepter, Schild |
| Schamane (Wiederherstellung) | `.heirloom give shaman_restoration` | Szepter, Schild |
| Schurke | `.heirloom give rogue` | 2x Dolch, 2x Einhandschwert, Wurfmesser |
| Druide (Wildheit) | `.heirloom give druid_feral` | Stangenwaffe |
| Druide (Gleichgewicht) | `.heirloom give druid_balance` | Stab |
| Druide (Wiederherstellung) | `.heirloom give druid_restoration` | Szepter, Nebenhand |
| Priester (Schatten) | `.heirloom give priest_shadow` | Stab, Zauberstab |
| Priester (Heilung) | `.heirloom give priest_heal` | Szepter, Nebenhand, Zauberstab |
| Magier | `.heirloom give mage` | Stab, Zauberstab |
| Hexenmeister | `.heirloom give warlock` | Stab, Zauberstab |

- Jedes Set enthält alle 9 Rüstungsteile. Die Stufe passt zum aktuellen Level.
- Die Startkleidung bleibt an, die Erbstücke für diese Plätze liegen im Rucksack: per Rechtsklick anlegen.
- Meldet der Befehl fehlenden Platz, den Rucksack leeren. Weitere Taschen nutzt der Befehl nicht. Wer ihn ein zweites Mal
  eingibt, bekommt alles noch einmal.
- Zwei Einhandwaffen gleichzeitig gehen erst mit Beidhändigkeit. Zum Testen: `.learn 674`
- Für eine andere Spielweise derselben Klasse am besten einen zweiten Charakter nehmen. Sonst zuerst das alte Set ablegen.

### Hals und Ringe

Je Kategorie ein Hals und zwei verschiedene Ringe. `.heirloom give` ohne Namen zeigt auch die Kategorien der Klasse.

| Kategorie | Befehl | Klassen |
|---|---|---|
| Stärke, Schaden | `.heirloom give str_dps` | Krieger-DPS, Vergelter, Todesritter-DPS |
| Beweglichkeit, Schaden | `.heirloom give agi_dps` | Schurke, Jäger, Verstärker, Feral |
| Zauberschaden | `.heirloom give caster_dps` | Magier, Hexenmeister, Schattenpriester, Elementar, Gleichgewicht |
| Heilung | `.heirloom give healer` | Heilig-Paladin, Wiederherstellung (Schamane, Druide), Heilig-Priester |
| Stärke, Tank | `.heirloom give str_tank` | Krieger-, Paladin-, Todesritter-Tank |
| Beweglichkeit, Tank | `.heirloom give agi_tank` | Feral (Bär) |

- [x] Beide Ringe lassen sich gleichzeitig anlegen, ein zweiter gleicher Ring nicht („einzigartig“)
- [x] Feral-Druide: beide Kategorien (`agi_dps`, `agi_tank`) erhältlich
- [x] Levelaufstieg mit angelegtem Hals und Ringen: neue Werte ohne Relog

## Ergebnisse

**Phase A, 2026-12-21 (Klon, Modulstand `9bedc77`):** in Ordnung.

- Feral-Druide bekommt beide Kategorien (`agi_dps`, `agi_tank`).
- Beide Ringe gleichzeitig tragbar.
- Tempo des Schurken stimmt (Schwert 2,6, Dolch 1,4).
- Stufenwechsel ab 60 (64, 67, 70, 73, 76, 78, 80) funktioniert.
- Neue Schilde (warrior_tank 40–59, paladin_tank 40–59, paladin_heal 1–19) passen.
- Auffällig: Hals und Ringe hatten auf Stufe 80 nur Itemlevel 194 (Rüstung teils 200). Behoben durch eine einheitliche
  Itemlevel-Kurve für alle Items, siehe [CHANGELOG](../CHANGELOG.md).

**Phase B, 2026-12-21 (Klon, Modulstand `30493b9`):** alle Punkte bestanden.

- Menü (nur eigene Klasse, Zahl der fehlenden Teile), Ausgabe in der passenden Stufe, voller Rucksack per Post.
- Verzauberungsrollen und Untermenüs, Preis-Config, deutsche Texte auf dem deDE-Client.
- Alle 11 Positionen passen, kein NPC verschoben.
- Danach entfernt: fünf schwache Rollen (siehe [CHANGELOG](../CHANGELOG.md)), jetzt 50 Rollen.

**Phase C, Prototyp `str_dps`, 2026-12-21 (Klon, Modulstand `439b4e5`):** alle Punkte bestanden (Holen, Tooltips auf
beiden Clients, Proc, On-Use per Makro, gemeinsame 20-s-Sperre, Abklingzeit beim Levelaufstieg und Relog, Wechsel
49/50, Selbsttest, Doppelt-Anlegen). Danach geändert: Schmuckstücke ab Level 1 statt 20, Punkt 1 gilt so nicht mehr.

## Erbstück-Quartiermeister (Phase B)

Vorbereitung: Neustart mit dem neuen Build. Im Log `... and 50 enchantment scrolls`, `.heirloom check` alles OK
(neu: Verzauberungsrollen und Preise). Kein neuer Patch nötig.

Orte, Teleport direkt zum NPC mit `.go creature <guid>`: 950000 Northshire, 950001 Coldridge Valley, 950002 Shadowglen,
950003 Ammen Vale, 950004 Valley of Trials, 950005 Camp Narache, 950006 Deathknell, 950007 Sunstrider Isle,
950008 Acherus (neben Lord Thorval), 950009 Shattrath (neben Khadgar), 950010 Dalaran (neben Erzmagier Pentarus). Steht einer schief oder im Boden: `.npc move`, danach
mir Bescheid geben (ich übernehme die Position mit `tools/export_npcs.py`).

- [x] Alle 11 Quartiermeister stehen gut erreichbar, Name deutsch bzw. englisch je nach Client
- [x] Menü zeigt nur Sets und Kategorien der eigenen Klasse (Feral: zwei Kategorien), mit Zahl der fehlenden Teile
- [x] Neuer Charakter: Set anfordern gibt alle Teile in der passenden Stufe, Einhandwaffen doppelt ohne Schild
- [x] Ein Teil in die Bank legen, eins per Post an sich selbst: zählt beides als vorhanden
- [x] Ein Teil zerstören: Menü zeigt „1 Teil fehlt“, Anfordern gibt genau dieses Teil
- [x] Rucksack voll: Rest kommt per Post vom Quartiermeister
- [x] Verzauberungsrollen: Untermenüs je Slot, „Zurück“ funktioniert, Klingenbarrikade und Blutsauger mit „ab Level 75“
- [x] Eine Rolle auf ein angelegtes Erbstück anwenden, Stufe wechseln: Verzauberung bleibt
- [x] Preis testen: in `mod_custom_heirloom.conf` z. B. `CustomHeirloom.Vendor.CostType = 1`, `CostAmount = 10000`,
      `.reload config`, dann zeigt die Bestätigung 1 Gold je Teil; mit zu wenig Gold gibt es nichts

## Schmuckstücke, Prototyp str_dps (Phase C)

**Ergebnis 2026-12-21: alle Punkte bestanden** (siehe [Ergebnisse](#ergebnisse)). Die Sperre unter Level 20 aus Punkt 1
gibt es seitdem nicht mehr, Schmuckstücke gibt es ab Level 1; den Test dafür enthält der nächste Abschnitt.

Vorbereitung: Neustart mit dem neuen Build, **neue Patches** auf beiden Clients (jetzt mit `Spell.dbc`, je Sprache
verschieden: `patch-enUS-4.MPQ` nur nach `Data/enUS/`, `patch-deDE-4.MPQ` nur nach `Data/deDE/`), `Cache` löschen.
Im Log `>> Loaded 4261 custom heirloom tiers for 225 set slots`, `.heirloom check` alles OK. Charakter: Krieger,
Paladin oder Todesritter.

Soll-Werte (Insignie = Proc, Reißzahn = On-Use):

| Level | Insignie: passiv / Proc | Reißzahn: passiv / On-Use (20 s, 2 min) |
|---|---|---|
| 20 | Trefferwertung 7 / Stärke 25 für 15 s | kritische Trefferwertung 7 / Angriffskraft 104 |
| 49 (Stufe 45) | 14 / Stärke 51 | 14 / Angriffskraft 208 |
| 50 | 16 / Stärke 57 | 16 / Rüstungsdurchschlag 117 |
| 80 | 67 / Stärke 247 | 67 / Rüstungsdurchschlag 506 |

1. **Holen:** Level 19: Quartiermeister zeigt keine Schmuckstücke, `.heirloom give str_dps_trinkets` lehnt ab
   („erst ab Level 20“). `.character level 20`: Menüpunkt „Stärke, Schaden: Schmuckstücke der Vorhut“ (englisch
   „Strength, damage: trinkets of the Vanguard“), gibt beide Teile.
2. **Tooltips** auf beiden Clients: Namen „Insignia/Fang of the Vanguard“ bzw. „Insignie/Reißzahn der Vorhut“, Werte
   wie in der Tabelle, beim Reißzahn „Benutzen: …“ mit 2 Min. Abklingzeit, bei der Insignie „Anlegen: … Chance …“.
   Kein Text mit `$` oder leere Zeile.
3. **Proc:** eine Weile auf eine Puppe schlagen. Buff „Might of the Vanguard“ / „Macht der Vorhut“ erscheint, Tooltip
   „Stärke um 247 erhöht“ (Level 80), 15 s, danach frühestens 45 s später wieder. Stärke im Charakterfenster steigt.
4. **On-Use per Makro:** `/use 13` und `/use 14` (je nachdem, wo der Reißzahn steckt). Buff „Fury of the Vanguard“ /
   „Zorn der Vorhut“, 20 s, danach 2 min Abklingzeit am Item. Die Insignie lässt sich nicht benutzen, ein Makro mit
   beiden Zeilen stört nicht.
5. **Gemeinsame 20-s-Sperre:** Level 80, `.additem 39257` (Loatheb's Shadow) in den anderen Schmuckstück-Platz. Reißzahn
   benutzen, sofort Loatheb's Shadow: „Gegenstand noch nicht bereit“, nach 20 s geht es. Andersherum genauso.
6. **Abklingzeit beim Levelaufstieg:** Level 49, Reißzahn benutzen, `.character level 50`. Tooltip zeigt jetzt
   Rüstungsdurchschlag 117, die Abklingzeit läuft weiter (kein „bereit“), `/use` wird abgelehnt. Ausloggen und wieder
   einloggen: Abklingzeit noch da. 20-s-Sperre über den Wechsel: Level 80, Reißzahn und Loatheb's Shadow angelegt
   (nach dem Anlegen 30 s Anlege-Sperre des Kerns abwarten). Reißzahn benutzen, schnell `.character level 79` und
   `.character level 80` (zweimal umgewandelt), dann Loatheb's Shadow: bis 20 s nach dem Benutzen des Reißzahns
   „Gegenstand noch nicht bereit“, danach geht er.
7. **Wechsel 49/50:** Level 49 Angriffskraft 208, Level 50 Rüstungsdurchschlag 117 (Tooltip und Buff).
8. **Selbsttest:** `.heirloom selftest` (einen Rüstungsplatz frei machen, kein On-Use-Schmuckstück am Abklingen):
   neue Zeile „Abklingzeit beim Stufenwechsel …“ ist OK.
9. **Doppelt anlegen:** Normal ist das schon durch „einzigartig anlegbar“ unmöglich. Für die neue Sperre zwei Stufen
   erzeugen: in `mod_custom_heirloom.conf` `CustomHeirloom.AllowDowngrade = 0`, `.reload config`. Level 80 mit
   angelegter Insignie, `.character level 60` (die angelegte bleibt Stufe 80), `.additem 975532` (Insignie Stufe 60).
   Versuch, sie in den zweiten Schmuckstück-Platz zu legen: abgelehnt mit „Ihr tragt bereits Insignie der Vorhut …“ / „You are already wearing
   Insignia of the Vanguard …“. Die eine gegen die andere tauschen (gleicher Platz) geht. Dasselbe mit einem Ring
   (`.heirloom give str_dps` auf 80, dann Level 60, `.additem 969492` = Reif der Vorhut Stufe 60). Danach
   `AllowDowngrade = 1` und `.reload config`.

## Schmuckstücke aller Kategorien (Phase C)

Vorbereitung wie beim Prototyp: Neustart mit dem neuen Build, **neue Patches** auf beiden Clients, `Cache` löschen.
Soll-Werte je Kategorie und Stufe stehen im Bericht (`tools/output/bericht.md`, Abschnitt „Übersicht“).

- [ ] **Alles auf einmal:** neuer Charakter auf Level 1 (je eine Klasse aus jeder Kategorie, Feral-Druide für zwei):
      Der Quartiermeister bietet Set, Hals/Ringe und Schmuckstücke an, alles kommt beim ersten Besuch.
      `.heirloom give <Kategorie>_trinkets` auf Level 1 geht ebenso.
- [ ] **Stufe 1:** Werte mindestens 1, Krieger-DPS mit Angriffskraft beim On-Use. `.character level 5`, `10`, `15`, `20`:
      Werte steigen, die Teile wandeln sich ohne Relog um.
- [ ] **Tooltips** beider Clients für alle zwölf neuen Teile: Name, passiver Wert, „Anlegen: …“ bzw. „Benutzen: …“, kein
      `$` im Text. Heiler und Zauber-DPS haben verschiedene Namen und Texte.
- [ ] **Procs nach Auslöser** (je auf einer Puppe bzw. an einem Gegner):
      `agi_dps` bei Nah- und Fernkampftreffern (Beweglichkeit),
      `caster_dps` nur bei Treffern schädlicher Zauber, nicht beim Heilen (Zaubermacht),
      `healer` nur bei Heilzaubern, nicht beim Schaden (Zaubermacht),
      `str_tank` und `agi_tank` nur, wenn ein Gegner sie im Nahkampf trifft (Ausweichwertung bzw. Beweglichkeit).
      Danach frühestens nach der internen Abklingzeit erneut (45 s, Tanks 50 s).
- [ ] **On-Use:** kritische Trefferwertung (`agi_dps`), Tempowertung (`caster_dps`, `healer`), Rüstung (Tanks; Rüstung
      im Charakterfenster steigt um den Wert im Tooltip). 20 s, 2 min Abklingzeit, 20-s-Sperre mit fremden
      On-Use-Schmuckstücken wie beim Prototyp.
- [ ] **Prototyp unverändert:** `str_dps` auf Level 20 und 80 wie in der Tabelle oben.

## Wurfwaffen und Fernkampfwaffe des Jägers

Vorbereitung: Neustart mit dem neuen Build, **neue Patches** auf beiden Clients, `Cache` löschen. Im Log
`>> Loaded 4569 custom heirloom tiers for 240 set slots`, `.heirloom check` alles OK.

**Jäger beim Quartiermeister** (neuer Jäger, Teleport zum NPC siehe [oben](#erbstück-quartiermeister-phase-b)):

- [ ] Set anklicken: Der NPC fragt „Welche Fernkampfwaffe möchtet Ihr …?“ mit Bogen, Gewehr, Armbrust und „Zurück“.
      „Zurück“ führt ins Hauptmenü, ohne dass etwas ausgegeben wird.
- [ ] Bogen wählen: Das Set kommt mit dem Bogen, ohne Gewehr und Armbrust. Danach steht im Menü „(vollständig)“.
- [ ] Bogen zerstören: Das Menü zeigt „1 Teil fehlt“ und fragt wieder. Gewehr wählen: Es kommt nur das Gewehr. Dasselbe
      noch einmal mit der Armbrust.
- [ ] **„Vorhanden“ zählt bei jeder Variante:** nacheinander nur Bogen, nur Gewehr, nur Armbrust besitzen, jeweils auch
      einmal in der Bank: Das Menü zeigt immer „(vollständig)“.
- [ ] Mit einer Variante ein anderes Teil zerstören (z. B. Stangenwaffe): Es kommt nur dieses Teil, ohne Frage.
- [ ] **Keine Doppelausgabe:** Beim Wählen schnell doppelt klicken, und einmal mit vollem Rucksack (Waffe kommt per
      Post) sofort noch einmal anfordern: Es bleibt bei einer Fernkampfwaffe.
- [ ] Mit Preis (`CustomHeirloom.Vendor.CostType = 1`, `CostAmount = 10000`, `.reload config`): Die Bestätigung mit dem
      Preis kommt erst bei der Wahl der Waffe, bezahlt wird einmal. Danach zurückstellen.

**Befehl:**

- [ ] `.heirloom give hunter` gibt den Bogen, `.heirloom give hunter gun` das Gewehr, `.heirloom give hunter crossbow` die
      Armbrust. Wie bisher gibt der Befehl jedes Mal das ganze Set, auch wenn schon Teile vorhanden sind.
- [ ] `.heirloom give hunter wand` lehnt ab und nennt bow, gun, crossbow. Mit einem Krieger lehnt
      `.heirloom give warrior_tank gun` ab („hat keine Varianten“).
- [ ] Alle drei schießen: Bogen und Armbrust mit Pfeilen, Gewehr mit Kugeln, Tempo 2,8.

**Wurfwaffen** (Krieger mit `warrior_tank` und `warrior_dps`, Schurke mit `rogue`):

- [ ] Die Wurfwaffe liegt nach der Ausgabe im Fernkampf-Slot, auch auf Level 1.
- [ ] „Werfen“ (Throw) trifft eine Puppe. Beim Schurken ab Level 64 auch „Tödlicher Wurf“ (Deadly Throw).
- [ ] **Keine Abnutzung:** 20-mal werfen. Die Waffe bleibt im Slot, der Tooltip zeigt keine Haltbarkeit und keine
      Stückzahl, der Reparaturhändler berechnet nichts dafür.
- [ ] Levelaufstieg mit angelegter Wurfwaffe: neue Werte ohne Relog. Tempo: Wurfaxt 2,2, Wurfmesser 1,8.
- [ ] Vorhandener Krieger oder Schurke mit altem Set: Das Menü zeigt „1 Teil fehlt“ und gibt nur die Wurfwaffe.
- [ ] Optik auf 1, 20, 40, 60 und 70 ([Übersicht](UEBERSICHT.md)), beim Tank ab 70 die neue Arakkoa Talon-Axe.

**Tooltips** auf beiden Clients (Name, Art, Schaden, Werte, kein Fragezeichen-Symbol):

| Waffe | Deutsch | Englisch |
|---|---|---|
| Krieger-Tank | Wurfaxt des Bollwerks | Throwing Axe of the Bulwark |
| Krieger-DPS | Wurfaxt des Schlachtrufs | Throwing Axe of the Battle Cry |
| Schurke | Wurfmesser des Schattenläufers | Throwing Knife of the Shadowwalker |
| Jäger, Gewehr | Gewehr des Fährtensuchers | Rifle of the Pathfinder |
| Jäger, Armbrust | Armbrust des Fährtensuchers | Crossbow of the Pathfinder |

- [ ] Alle fünf Namen stimmen, auch die Frage des Quartiermeisters und die drei Menüpunkte je Sprache.

## Durch die Optik-Abschnitte schalten

Ohne Ziel oder mit dem eigenen Charakter als Ziel:

| Befehl | Abschnitt |
|---|---|
| `.character level 1` | einfache Teile |
| `.character level 20` | Klassik-Dungeons |
| `.character level 40` | Dungeonsets, Zul'Gurub; Krieger und Paladine wechseln auf Platte, Jäger und Schamanen auf Kette |
| `.character level 60` | Klassik-Raids |
| `.character level 70` | The Burning Crusade |
| `.character level 80` | gleiche Optik wie ab 70, höchste Werte |

Stufen gibt es auf 1, 5, 10, … 60, danach auf 64, 67, 70, 73, 76, 78 und 80.

Todesritter: `.character level 55`, `60`, `70`, `80`.

Es geht auch rückwärts, solange `CustomHeirloom.AllowDowngrade = 1` gesetzt ist (Standard). Angelegte Teile wechseln sofort.
Der Befehl setzt Erfahrung auf 0 und kann Talente zurücksetzen.

## Worauf achten

Vorlage für jeden Abschnitt ist die [Übersicht](UEBERSICHT.md).

- [ ] Passt die Optik, auch Helm, Schultern und Umhang? Sitzen Roben richtig (Stoffklassen, Druiden, Elementarschamane)?
- [ ] Unterscheiden sich die Spielweisen einer Klasse?
- [ ] Waffen: richtige Haltung in der Hand und auf dem Rücken?
- [ ] Tempo im Charakterfenster: Schurke Schwert 2,6 und Dolch 1,4, Verstärker, Krieger-DPS (Einhandaxt) und
      Todesritter-DPS (Einhandschwert) 2,6
- [ ] Bogen und Armbrust schießen (Pfeile nötig), Gewehr schießt (Kugeln nötig), Zauberstab schießt
- [ ] Verzauberung bleibt beim Wechsel der Stufe erhalten
- [ ] Nach Relog ist alles noch da
- [ ] Namen auf dem deutschen und dem englischen Client richtig?

Für Rückmeldungen reichen Set, Level und Slot, zum Beispiel „mage, 40, Umhang gefällt nicht“.
