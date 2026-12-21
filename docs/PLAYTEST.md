# Playtest: alle Sets im Spiel

## Vorbereitung

1. Worldserver neu starten. Im Log muss `>> Loaded 4229 custom heirloom tiers for 223 set slots` stehen.
2. Neue Patches verteilen und auf jedem Client den Ordner `Cache` löschen, siehe
   [README](../README.md#client-patches-verteilen). Ohne den neuen Patch erscheinen die Items mit Fragezeichen.
3. Im Spiel `.heirloom check`: alles OK?

Nötig ist ein Account mit GM-Level 3.

## Set holen

Mit einem neuen Charakter der Klasse einloggen und den Befehl eingeben. `.heirloom give` ohne Namen zeigt die Sets der eigenen
Klasse.

| Klasse | Befehl | Waffen |
|---|---|---|
| Krieger (Tank) | `.heirloom give warrior_tank` | Einhandschwert, Schild |
| Krieger (Schaden) | `.heirloom give warrior_dps` | Zweihandschwert, 2x Einhandaxt |
| Paladin (Tank) | `.heirloom give paladin_tank` | Streitkolben, Schild |
| Paladin (Schaden) | `.heirloom give paladin_dps` | Zweihandkolben |
| Paladin (Heilung) | `.heirloom give paladin_heal` | Szepter, Schild |
| Todesritter (Tank) | `.heirloom give deathknight_tank` | Zweihandschwert |
| Todesritter (Schaden) | `.heirloom give deathknight_dps` | Zweihandaxt, 2x Einhandschwert |
| Jäger | `.heirloom give hunter` | Bogen, Stangenwaffe |
| Schamane (Verstärkung) | `.heirloom give shaman_enhancement` | 2x Einhandaxt |
| Schamane (Elementar) | `.heirloom give shaman_elemental` | Szepter, Schild |
| Schamane (Wiederherstellung) | `.heirloom give shaman_restoration` | Szepter, Schild |
| Schurke | `.heirloom give rogue` | 2x Dolch, 2x Einhandschwert |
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
- [ ] Bogen schießt (Pfeile nötig), Zauberstab schießt
- [ ] Verzauberung bleibt beim Wechsel der Stufe erhalten
- [ ] Nach Relog ist alles noch da
- [ ] Namen auf dem deutschen und dem englischen Client richtig?

Für Rückmeldungen reichen Set, Level und Slot, zum Beispiel „mage, 40, Umhang gefällt nicht“.
