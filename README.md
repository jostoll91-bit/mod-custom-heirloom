# mod-custom-heirloom

AzerothCore-Modul (WotLK 3.3.5a) für eigene Erbstück-Sets. Ein Erbstück wächst mit: Alle 5 Level wechselt es auf die
nächste Stufe, mit festen, an den Original-Erbstücken kalibrierten Werten. Verzauberungen, Sockel, Bindung und
Transmogrifikation bleiben dabei erhalten. Einen XP-Bonus gibt es bewusst nicht.

Stand: 19 Sets für alle Klassen und Spielweisen, jeweils 9 Rüstungsteile und die passenden Waffen, zusammen 3969 Items.
Die Optik wechselt in fünf Abschnitten (ab Stufe 1, 20, 40, 60 und 70, Todesritter ab 55, 60 und 70). Dazu Hals und zwei
Ringe in sechs Kategorien. Im Spiel gibt der [Erbstück-Quartiermeister](#erbstück-quartiermeister) fehlende Teile und
Verzauberungsrollen aus.

| Dokument | Inhalt |
|---|---|
| [docs/PLAYTEST.md](docs/PLAYTEST.md) | **Playtest: Sets holen und Optik-Abschnitte durchschalten** |
| [docs/UEBERSICHT.md](docs/UEBERSICHT.md) | Optik und Waffen aller Sets, Waffen-DPS im Vergleich |
| [docs/NEUE_ITEMS.md](docs/NEUE_ITEMS.md) | **Anleitung: selbst Items und Sets hinzufügen, mit Beispiel** |
| [docs/SETS.md](docs/SETS.md) | Nachschlagewerk zu allen Feldern der `sets.yaml` |
| [docs/VERZAUBERUNGEN.md](docs/VERZAUBERUNGEN.md) | Alle Verzauberungen mit `BaseLevel` 0, Auswahl des Quartiermeisters |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Funktionsweise und Designentscheidungen |
| [docs/UPDATING.md](docs/UPDATING.md) | AzerothCore aktualisieren, Build-Fehler, Modul sicher abschalten |
| [docs/PLAN.md](docs/PLAN.md) | Planung, Recherche und Testplan im Spiel |
| [CHANGELOG.md](CHANGELOG.md) | Änderungen |

## Voraussetzungen

- AzerothCore für 3.3.5a, aus dem Quellcode gebaut. Getestete Version: siehe [docs/UPDATING.md](docs/UPDATING.md).
- Datenbank-Updater aktiv (`Updates.EnableDatabases = 7` in der `worldserver.conf`, Standard).
- Clients 3.3.5a, enUS oder deDE. Jeder Client braucht den Patch.
- Nur für den Generator: Python 3 mit PyYAML, `mysql`-Client, `smpq` und die extrahierten Client-DBCs
  (Standardpfad `/root/client-enUS/DBFilesClient/`, für andere Pfade `--base-dbc`). Für die Tests zusätzlich pytest.
  Unter Debian: `apt install python3-yaml python3-pytest smpq default-mysql-client`

## Installation

1. Das Repository nach `modules/mod-custom-heirloom` im AzerothCore-Ordner klonen. Der Ordnername muss genau so
   lauten, weil der Name der Ladefunktion daraus entsteht.
2. Sicherung der Datenbanken `acore_world` und `acore_characters` anlegen.
3. Bauen: `./acore.sh compiler build` im AzerothCore-Ordner.
4. Optional `env/dist/etc/modules/mod_custom_heirloom.conf.dist` als `mod_custom_heirloom.conf` kopieren und anpassen.
5. Worldserver starten. Er spielt `data/sql/db-world/mod_custom_heirloom_items.sql` selbst ein. Im Log steht
   `>> Loaded 4569 custom heirloom tiers for 240 set slots`.
6. Client-Patches verteilen (nächster Abschnitt).
7. Im Spiel `.heirloom check` und `.heirloom selftest` ausführen.

## Client-Patches verteilen

Ohne Patch kennt der Client die Items nicht: Sie erscheinen mit Fragezeichen und lassen sich nicht richtig anlegen.
`tools/generate.py` erzeugt zwei Dateien in `tools/output/` (nicht im Repository):

| Client | Datei | Zielordner im WoW-Verzeichnis |
|---|---|---|
| enUS | `patch-enUS-4.MPQ` | `Data/enUS/` |
| deDE | `patch-deDE-4.MPQ` | `Data/deDE/` |

1. WoW beenden.
2. Die passende Datei in den Zielordner kopieren, eine ältere Version überschreiben.
3. Den Ordner `Cache` im WoW-Verzeichnis löschen. Sonst zeigen Tooltips alte Werte und Namen.
4. WoW starten.

Beide Dateien enthalten dieselbe `Item.dbc` und je eine eigene `Spell.dbc` (Zauber der Schmuckstücke, mit den Texten
der jeweiligen Sprache). Deshalb gehört jede Datei nur zu ihrem Client. Die Item-Namen kommen vom Server, in der Sprache
des Clients. Ein neuer Patch ist nötig, wenn Items oder Zauber dazukommen oder sich Optik, Art oder die Höhe eines
Effekts ändert. Das meldet `tools/release.py`. Bei reinen Werteänderungen an Items genügt es, `Cache` zu löschen.

**Andere Patches mit `Spell.dbc`:** Ändert ein anderer Patch im Client ebenfalls die `Spell.dbc`, gewinnt der mit dem
höheren Namen (z. B. `patch-enUS-5.MPQ` vor `-4`), und die Zauber der anderen Seite fehlen. Dann zeigen die
Schmuckstücke keinen Tooltip-Text und das On-Use lässt sich nicht benutzen, oder der andere Patch verliert seine
Zauber. Beide Änderungen müssen dann in eine gemeinsame `Spell.dbc`. `patch-enUS-M.MPQ` enthält keine `Spell.dbc`.

## Konfiguration

Datei: `env/dist/etc/modules/mod_custom_heirloom.conf`. Die Optionen in dieser Tabelle kennen nur 1 (an) und 0 (aus),
die Preise stehen unter [Erbstück-Quartiermeister](#erbstück-quartiermeister).

| Option | Standard | Wirkung |
|---|---|---|
| `CustomHeirloom.Enable` | 1 | Passt Erbstücke an das Level an. Bei 0 bleiben die Items benutzbar, behalten aber ihre Stufe. |
| `CustomHeirloom.UpgradeOnLevelChange` | 1 | Anpassen bei jeder Level-Änderung: angelegt, Taschen, Bank, Post. |
| `CustomHeirloom.UpgradeOnLogin` | 1 | Anpassen beim Login. |
| `CustomHeirloom.IncludeMail` | 1 | Level-Änderung und Login passen auch Items im Briefkasten an. Beim Entnehmen geschieht das immer. |
| `CustomHeirloom.AllowDowngrade` | 1 | Senkt die Stufe, wenn der Besitzer ein niedrigeres Level hat (Twink). Bei 0 ist das Item dann nicht anlegbar. |
| `CustomHeirloom.Announce` | 1 | Chatmeldung, wie viele Items angepasst wurden. |
| `CustomHeirloom.TeachWeaponSkill` | 1 | Lehrt die passende Waffen- oder Schildfertigkeit beim Erhalt eines Erbstücks, auch aus der Post, und beim Login. Nur, wenn die Klasse das Item benutzen darf und die Fertigkeit lernen kann. Gelerntes bleibt nach dem Abschalten. |
| `CustomHeirloom.Debug` | 0 | Schreibt jede Anpassung ins Log (Logger `module`). |

### Empfohlene Server-Einstellung

`AlwaysMaxWeaponSkill = 1` in der `worldserver.conf` (das Modul ändert sie nicht): Frisch gelernte Waffenfertigkeiten
starten auf dem Maximum des Levels statt bei 1 und bleiben beim Levelaufstieg auf dem Maximum. Sonst verfehlt ein
Charakter nach einem späten Wechsel der Waffenart oft. Die Einstellung gilt serverweit, auch für Bots. Sie hebt beim
Levelaufstieg auch die Verteidigung an: Bleibt die zurück (z. B. nach `.levelup`), sinken Block-, Ausweich- und
Parierchance, Blocken bis auf 0 %. Für vorhandene Charaktere hilft einmalig `.maxskill`.

## Erbstück-Quartiermeister

Ein freundlicher NPC (Eintrag 950000, „Heirloom Quartermaster“ / „Erbstück-Quartiermeister“) an 11 Orten: in den acht
Startgebieten, in Acherus (neben Lord Thorval), in Shattrath (neben Khadgar auf der Terrasse des Lichts) und in Dalaran
(neben Erzmagier Pentarus am Krasus' Landeplatz). Positionen und Vorlage: `tools/npcs.yaml`.

Das Menü folgt der Sprache des Clients (deDE deutsch, sonst englisch):

- **Sets und Kategorien der eigenen Klasse**, z. B. „Tank: Rüstung und Waffen des Bollwerks“ und „Stärke, Tank: Hals und
  Ringe des Schutzwalls“, jeweils mit der Zahl der fehlenden Teile. Fehlend heißt: kein Teil desselben Sets und Slots in
  irgendeiner Stufe, weder angelegt noch in Taschen, Bank oder Briefkasten. Einhandwaffen zählen doppelt, wenn das Set
  keinen Schild hat (wie bei `.heirloom give`). Die Teile kommen in der Stufe des Levels, angelegt auf leere Plätze, sonst
  in den Rucksack, der Rest per Post vom Quartiermeister.
  Einen Jäger fragt er vorher nach Bogen, Gewehr oder Armbrust und gibt nur diese; wer eine der drei schon hat, bekommt keine
  weitere.
- **Verzauberungsrollen**, Untermenüs je Slot (Umhang, Brust, Armschienen, Handschuhe, Stiefel, Schild, Waffe,
  Zweihandwaffe), Auswahl aus `tools/enchants.yaml`. Eine Rolle geht in den Rucksack, ohne Platz per Post. Mehr als 20
  Rollen in einem Slot verteilt das Menü auf Seiten (Kern und Client zeigen höchstens 32 Einträge je Menü).

Preise (Standard: kostenlos), jeweils je Teil bzw. je Rolle. Bezahlt wird erst nach der Ausgabe; reicht es nicht, gibt
es nichts. Bei Gold zeigt das Bestätigungsfenster den Preis, der Client graut die Schaltfläche aus, wenn das Geld fehlt.

| Option | Standard | Wirkung |
|---|---|---|
| `CustomHeirloom.Vendor.CostType` | 0 | Preis fehlender Set-Teile: 0 kostenlos, 1 Gold, 2 Item |
| `CustomHeirloom.Vendor.CostAmount` | 0 | Kupfer (10000 = 1 Gold) bzw. Anzahl Items je Teil; 0 = kostenlos |
| `CustomHeirloom.Vendor.CostItem` | 0 | Item, das bei CostType 2 aus den Taschen genommen wird (nicht aus der Bank) |
| `CustomHeirloom.Scrolls.CostType`, `.CostAmount`, `.CostItem` | 0 | dasselbe für eine Verzauberungsrolle |

Ein ungültiger CostType oder ein nicht vorhandenes Preis-Item steht beim Start im Log und in `.heirloom check`; der
Quartiermeister gibt dann von dieser Art nichts aus, statt sie zu verschenken.

**NPC verschieben:** im Spiel `.npc move`, danach `python3 tools/export_npcs.py` (zeigt den Unterschied), mit `--yes` in
`tools/npcs.yaml` übernehmen, dann wie immer generieren, testen und freigeben. Ohne diesen Schritt setzt die nächste
Freigabe die alten Positionen wieder ein. Einen weiteren Ort mit einer freien `guid` aus `guid_range` in
`tools/npcs.yaml` eintragen, nicht mit `.npc add`.

**Rollen ändern:** Zauber-IDs in `tools/enchants.yaml` eintragen oder streichen (Liste aller möglichen:
[docs/VERZAUBERUNGEN.md](docs/VERZAUBERUNGEN.md)). Der Generator lehnt Zauber ab, die nicht `BaseLevel` 0 haben, nicht
zum Slot passen oder keine für alle nutzbare Rolle haben.

## GM-Befehle

Alle Befehle brauchen GM-Level 3. `selftest` und `give` gehen nur im Spiel, die Serverkonsole antwortet „Nur im Spiel
verwendbar“. `check` und `selftest` melden je Prüfpunkt **OK** oder **FEHLER**.

| Befehl | Wirkung |
|---|---|
| `.heirloom check` | Ändert nichts. Prüft, ob jeder Eintrag der Zuordnungstabelle in `item_template` und `item_dbc` steht, in der Datenbank und im laufenden Server, ob das Modul aktiv ist, ob alle Verzauberungsrollen geladen sind und ob die Preise gültig sind. Geht auch in der Serverkonsole (ohne Punkt: `heirloom check`). |
| `.heirloom selftest` | Testet die Umwandlung am eigenen Charakter mit einem Test-Item und entfernt es danach wieder, dazu die Übertragung der Abklingzeit eines On-Use-Schmuckstücks auf die neue Stufe. Das Ergebnis erscheint, sobald die Datenbank gespeichert hat. |
| `.heirloom give <Set> [<Variante>]` | Gibt dem eigenen Charakter das ganze Set samt Waffen in der Stufe seines Levels, z. B. `.heirloom give mage`. Ohne Namen listet er die Sets der eigenen Klasse. Hals und Ringe heißen wie die Kategorie (`str_dps`), Schmuckstücke `<Kategorie>_trinkets` (`str_dps_trinkets`). Jäger wählen die Fernkampfwaffe mit `.heirloom give hunter gun` oder `crossbow`, ohne Angabe gibt es den Bogen (`bow`). |

`give` lehrt die Waffenfertigkeiten, legt an, was auf einen leeren Platz passt, und legt den Rest in den Rucksack (nicht
in weitere Taschen). Einhandwaffen gibt es doppelt, wenn das Set keinen Schild hat. Sets anderer Klassen lehnt er ab.

Der Selbsttest braucht **einen leeren Rüstungsplatz**, zu dem es ein Erbstück gibt (z. B. Umhang ablegen). Eigene Items
fasst er nicht an. Der Charakter muss leben und außerhalb des Kampfes sein, Klasse und Level sind egal. Den genauen
Ablauf und was der Test nicht abdeckt, beschreibt [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#selbsttest).

Items erzeugen: `.additem 950040` (Brust, Stufe 1). Das Item springt sofort auf die Stufe, die zum Level passt.

## Wichtig

Zwei Teile desselben Sets und Slots (z. B. zwei Stufen desselben Rings) lassen sich nicht gleichzeitig anlegen,
ausgenommen Einhandwaffen. Die Abklingzeit eines On-Use-Schmuckstücks läuft beim Stufenwechsel weiter.

**Erbstücke nie einfach aus der Datenbank entfernen.** Findet der Server zu einem Item keinen Eintrag in
`item_template`, löscht er es beim Login endgültig aus dem Inventar. Vor dem Entfernen des Moduls
[docs/UPDATING.md](docs/UPDATING.md#modul-sicher-abschalten) lesen.
