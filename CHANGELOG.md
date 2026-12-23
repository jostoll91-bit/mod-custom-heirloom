# Änderungen

Neueste zuerst. Jeder Eintrag nennt, ob ein Neubau, ein neuer Client-Patch oder nur ein Neustart nötig ist.

## 2026-12-23: Wurfwaffen für Krieger und Schurken, Gewehr und Armbrust für Jäger

Nötig: **Neubau**, Neustart und **neuer Client-Patch** (beide Sprachen), danach `Cache` löschen.

- Krieger (Tank und Schaden) bekommen eine Wurfaxt, Schurken ein Wurfmesser, auf allen 20 Stufen. Der Slot trägt wenige
  Werte (35 % der Original-Erbstück-Brust), die DPS entspricht dem Original-Erbstück-Bogen. Die Waffen nutzen sich nicht
  ab. Wer sein Set schon hat, bekommt beim Quartiermeister nur die Wurfwaffe.
- Jäger wählen zwischen Bogen, Gewehr und Armbrust (gleiche Werte, DPS und Tempo). Der Quartiermeister fragt danach und
  gibt nur eine; besitzt der Charakter eine der drei, fehlt keine. Befehl: `.heirloom give hunter gun` oder `crossbow`,
  ohne Angabe der Bogen.
- 100 neue Items, zusammen 4569. Bestehende IDs und Items sind unverändert.
- `sets.yaml`: `set_weapons.<Set>.variants`, `weapon_types.<Art>.budget: chest`. `npcs.yaml`: `variant_text_id`,
  `variant_en`, `variant_de`. Neue Tabelle `mod_custom_heirloom_variant`.

## 2026-12-21: Schmuckstücke aller Kategorien, ab Level 1 (Phase C)

Nötig: **Neubau**, Neustart und **neuer Client-Patch** (beide Sprachen), danach `Cache` löschen.

- Schmuckstücke gibt es ab Level 1 (vorher 20), auf allen 20 Stufen. Der Quartiermeister und `.heirloom give` haben
  keine Levelsperre mehr: Ein Charakter bekommt beim ersten Besuch alles. Jeder Wert mindestens 1, Krieger-DPS auf
  Stufe 1–49 mit Angriffskraft beim On-Use.
- Neue Schmuckstücke (Proc / On-Use) für die übrigen fünf Kategorien:
  - Beweglichkeit, Schaden: „Talon/Emblem of the Swift Blade“ / „Kralle/Emblem der flinken Klinge“ (Proc
    Beweglichkeit bei Nah- und Fernkampftreffern, On-Use kritische Trefferwertung)
  - Zauberschaden: „Orb/Tome of the Arcane Tempest“ / „Kugel/Foliant des arkanen Sturms“ (Proc Zaubermacht bei
    schädlichen Zaubern, On-Use Tempowertung)
  - Heilung: „Chalice/Phial of the Mending Light“ / „Kelch/Phiole des heilenden Lichts“ (Proc Zaubermacht bei
    Heilzaubern, On-Use Tempowertung)
  - Stärke, Tank: „Badge/Stone of the Rampart“ / „Abzeichen/Stein des Schutzwalls“ (Proc Ausweichwertung bei erlittenen
    Nahkampftreffern, On-Use Rüstung)
  - Beweglichkeit, Tank: „Fetish/Rune of the Ursine Guardian“ / „Fetisch/Rune des Bärenwächters“ (Proc Beweglichkeit bei
    erlittenen Nahkampftreffern, On-Use Rüstung)
- 360 eigene Zauber (81000–81559), bestehende Item- und Spell-IDs bleiben.
- `sets.yaml`: `trinkets.procs` (Auslöser je Vorlage), `buffs.*.effect_en/de` statt `proc_en/de`, `buffs.*.stat`,
  `use.buffs` mit `buff` statt `stat`; `trinkets.min_level` und `reserved` entfallen.
- Generator: Rüstung beim On-Use, Umrechnung in Punkte über echte Schmuckstücke (im Bericht), Übersichtstabelle der
  Schmuckstücke, Proc-Vorlagen mit Skript werden abgelehnt.

## 2026-12-21: Schmuckstücke, Prototyp str_dps (Phase C)

Nötig: **Neubau**, Neustart und **neuer Client-Patch** (jetzt mit `Spell.dbc`, je Sprache verschieden), danach `Cache`
löschen.

- Zwei Schmuckstücke für Krieger-DPS, Vergelter und Todesritter-DPS ab Level 20 (16 Stufen): „Insignia of the
  Vanguard“ / „Insignie der Vorhut“ (Trefferwertung, Proc Stärke für 15 s) und „Fang of the Vanguard“ / „Reißzahn der
  Vorhut“ (kritische Trefferwertung, On-Use 20 s Angriffskraft bis 49, ab 50 Rüstungsdurchschlag, 2 min Abklingzeit,
  Kategorie 1141). Erhältlich beim Quartiermeister und mit `.heirloom give str_dps_trinkets`.
- 48 eigene Zauber (IDs 81000–81059) in `spell_dbc` und den Client-Patches, interne Abklingzeit des Procs (45 s) in
  `spell_proc`.
- Der Quartiermeister zeigt Gruppen erst ab ihrer niedrigsten Stufe, `.heirloom give` lehnt darunter ab.
- Abklingzeit beim Stufenwechsel: Wird ein On-Use-Schmuckstück umgewandelt (Levelaufstieg, Login, Erhalt, Post), läuft
  die Abklingzeit beim neuen Zauber weiter, die 20-s-Sperre der Kategorie 1141 ebenso. Neuer Schritt im Selbsttest.
- Zwei Teile desselben Sets und Slots lassen sich nicht gleichzeitig anlegen (Schmuckstücke, Ringe, alle Slots außer
  Einhandwaffen, die Sets ohne Schild doppelt bekommen). Meldung auf Deutsch oder Englisch je nach Client.
- README: Hinweis auf Konflikte mit anderen Patches, die die `Spell.dbc` ändern.
- Neue Tests in `tools/tests/test_trinkets.py`.

## 2026-12-21: Fünf Verzauberungsrollen entfernt

Nötig: nur Neustart. Kein Neubau, kein neuer Patch.

- Nach dem Playtest entfernt: Armschienen +1 Beweglichkeit und +5 Gesundheit, Brust Absorption (25), Schild +30 Rüstung,
  Waffe +7 Frostzauberschaden. Der Quartiermeister bietet jetzt 50 Rollen an. Bereits ausgegebene Rollen bleiben gültig.

## 2026-12-21: Erbstück-Quartiermeister (Phase B)

Nötig: **Neubau** und Neustart. Kein neuer Client-Patch.

- Neuer NPC „Heirloom Quartermaster“ / „Erbstück-Quartiermeister“ an 11 Orten: acht Startgebiete, Acherus, Shattrath,
  Dalaran (`tools/npcs.yaml`). Menü auf Deutsch oder Englisch je nach Client.
- Gibt fehlende Teile der Sets und Kategorien der eigenen Klasse in der Stufe des Levels aus. Was in irgendeiner Stufe
  angelegt, in Taschen, Bank oder Briefkasten liegt, zählt als vorhanden. Kein Platz im Rucksack: per Post.
- Verkauft 55 Verzauberungsrollen (`BaseLevel` 0, Auswahl in `tools/enchants.yaml`) in Untermenüs je Slot.
- Preise in der Config: `CustomHeirloom.Vendor.*` (je Teil) und `CustomHeirloom.Scrolls.*` (je Rolle), Kostenart
  keine, Gold oder Item. Standard: kostenlos.
- `tools/export_npcs.py` übernimmt Positionen nach `.npc move` in `tools/npcs.yaml`.
- `.heirloom check` prüft zusätzlich die Rollen und die Preise.
- `sets.yaml`: neues Pflichtfeld `role` je Set und Kategorie (Menütext).
- Tabelle `mod_custom_heirloom_set` bekommt `menu_en` und `menu_de` und wird bei jedem Einspielen neu angelegt; neue
  Tabelle `mod_custom_heirloom_enchant`.
- Neue Tests: Auswahl der Rollen nach den Regeln, falsche Auswahl bricht ab, 11 NPCs, C++ passt zu `npcs.yaml`,
  Menütexte, Rückschreiben der Positionen.

## 2026-12-21: Einheitliches Itemlevel

Nötig: nur Neustart, danach `Cache` löschen, damit der Tooltip das neue Itemlevel zeigt. Kein Neubau, kein neuer Patch.

- Alle Items derselben Stufe haben dasselbe Itemlevel, über alle Sets und Slots (Rüstung, Waffen, Schilde, Nebenhände,
  Hals, Ringe). Kurve: blaue Brustteile aller Rüstungsklassen, 8, 11, 15, 20, 24, 30, 36, 40, 45, 51, 55, 61, 65, 97,
  109, 115, 167, 179, 187, 200. Vorher lagen Hals und Ringe der Beweglichkeits-Kategorien auf Stufe 80 bei 194,
  Szepter und Zauberstäbe auf Stufe 60 bei 90.
- Werte, Rüstung, Schaden und IDs unverändert (2182 Zeilen geändert, nur `ItemLevel`).
- Neuer Test `test_same_tier_same_item_level`.

## 2026-12-21: 20 Stufen, Waffentempo, Hals und Ringe (Phase A)

Nötig: Neustart und **neuer Client-Patch**, danach `Cache` löschen. Kein Neubau, der C++-Code ist unverändert.

- Feste Stufenliste `global.tiers` statt Intervall: 1, 5, … 60, 64, 67, 70, 73, 76, 78, 80 (20 Stufen). Keine ID fällt
  weg, die Stufen ab Index 13 bekommen neue Level und Werte, 17 bis 19 sind neu. Vorhandene Items wechseln beim nächsten
  Login oder Levelaufstieg in die passende Stufe.
- Waffentempo je Set (`set_weapons.<Set>.delay`): Schurke Schwert 2,6 und Dolch 1,4, Krieger-DPS und Verstärker
  Einhandaxt 2,6, Todesritter-DPS Einhandschwert 2,6. DPS unverändert auf Original-Niveau.
- Schilde ohne Fraktionsoptik: warrior_tank 40–59 Stoneshell Guard statt Aegis of Stormwind, paladin_heal 1–19
  Shield of the Faith statt Commander's Crest (Löwenwappen), paladin_tank 40–59 Impenetrable Wall statt Draconian
  Deflector (Ork-Stil)
- Hals und zwei verschiedene Ringe (einzigartig anlegbar) in 6 Kategorien: `str_dps`, `agi_dps`, `caster_dps`,
  `healer`, `str_tank`, `agi_tank`. Feral-Druiden bekommen `agi_dps` und `agi_tank`. Erhältlich mit
  `.heirloom give <Kategorie>`. Werte: Original-Erbstück-Brust x Verhältnis Hals bzw. Ring zu Brust bei blauen Items.
  Bei den Tanks ist Ausdauer auf jedem Teil der höchste Wert, kein anderer über 60 % davon.
- `id_index` 25 bis 30 und Slots 26, 27 sind für Schmuckstücke reserviert.
- Neue Tests: Stufenliste, ID-Bereich, Waffentempo, Hals und Ringe (Klassen, einzigartig, Sprünge wie die Original-Brust,
  60-%-Regel bei Tanks).
  `test_released_ids_stay` prüft jetzt ID mit Set und Slot statt mit dem Level der Stufe.

## 2026-12-20: Alle 19 Sets mit Waffen und Optik

Nötig: Neubau, Neustart und **neuer Client-Patch**, danach `Cache` löschen.

- 18 weitere Sets freigegeben, zusammen 3254 Items. `warrior_tank` ist unverändert, mit denselben IDs.
- Optik in fünf Abschnitten (Todesritter drei) nach `docs/looks-vorschlag.md`, Waffen, Schilde und Nebenhände je Abschnitt.
  Keine Fraktionswappen. Übersicht mit allen Abweichungen: `docs/UEBERSICHT.md`
- Neuer Befehl `.heirloom give <Set>`: ganzes Set samt Waffen in der Stufe des eigenen Levels, dazu die neue Tabelle
  `mod_custom_heirloom_set`
- Roben: Der Generator übernimmt `InventoryType` 20, vorher waren sie als Optik nicht wählbar.
- `generate.py` ohne `--set` baut alle Sets statt nur `warrior_tank`. `prototype_set` entfällt.
- Neue Tests: keine Fraktionswappen, Abschnitte und Spielweisen unterscheiden sich sichtbar, Roben, vollständige Waffenwahl
- Anleitung für den Playtest: `docs/PLAYTEST.md`

## 2026-12-20: Absturz in `.heirloom selftest` behoben

Nötig: Neubau und Neustart. Kein neuer Client-Patch, keine geänderten Items.

- Der Selbsttest speicherte sein Test-Item über die synchrone Verbindung. Das Statement `CHAR_REP_ITEM_INSTANCE` ist nur
  für die asynchrone vorbereitet, deshalb stürzte der Server ab. Jetzt speichert er im Hintergrund wie der Kern.
- `.heirloom selftest` antwortet in der Serverkonsole „Nur im Spiel verwendbar“.
- Neuer Test `tools/tests/test_database_access.py` gegen Zugriffe über die falsche Verbindung

## 2026-12-20: Robustheit und Dokumentation

Nötig: Neubau und Neustart. Kein neuer Client-Patch, keine geänderten Items.

- Alle Aufrufe interner Kern-Funktionen liegen in einer Klasse (`src/HeirloomCore.*`). Das Verhalten ist unverändert.
- Neue GM-Befehle für Level 3: `.heirloom check` und `.heirloom selftest`
- Generator-Tests laufen mit pytest, neu in `tools/tests/test_rules.py`: keine sinkenden Werte, stabile IDs, keine
  ID-Kollisionen, Höchstzahl der Werte, DisplayIDs in beiden Clients vorhanden
- Dokumentation: README, `docs/ARCHITECTURE.md`, `docs/UPDATING.md`, `docs/SETS.md`, `docs/NEUE_ITEMS.md`

## 2026-12-20: Prototyp warrior_tank

- Modul: Erbstücke wechseln bei Levelaufstieg, Login, Erhalt und Entnahme aus der Post die Stufe und behalten GUID,
  Verzauberungen und Bindung. Sie passen sich auch nach unten an.
- Rüstung (9 Teile) mit 17 Stufen von 1 bis 80, Kette bis 39, Platte ab 40
- Einhandschwert und Schild, dazu `CustomHeirloom.TeachWeaponSkill` für fehlende Waffenfertigkeiten
- Werte gegen die Original-Erbstücke kalibriert, höchstens 5 je Item, keiner sinkt
- Optik in fünf Abschnitten: früh schlicht, spät episch
- Generator mit Bericht, Client-Patches für enUS und deDE, Generieren und Freigeben getrennt
- 18 weitere Sets in `tools/sets.yaml` vorbereitet, noch nicht freigegeben

## 2026-12-19: Projektbeginn

- Erste Set-Definition
