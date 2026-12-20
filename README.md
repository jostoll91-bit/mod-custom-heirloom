# mod-custom-heirloom

AzerothCore-Modul (WotLK 3.3.5a) für eigene Erbstück-Sets. Ein Erbstück wächst mit: Alle 5 Level wechselt es auf die
nächste Stufe, mit festen, an den Original-Erbstücken kalibrierten Werten. Verzauberungen, Sockel, Bindung und
Transmogrifikation bleiben dabei erhalten. Einen XP-Bonus gibt es bewusst nicht.

Stand: 19 Sets für alle Klassen und Spielweisen, jeweils 9 Rüstungsteile und die passenden Waffen, zusammen 3254 Items.
Die Optik wechselt in fünf Abschnitten (ab Stufe 1, 20, 40, 60 und 70, Todesritter ab 55, 60 und 70).

| Dokument | Inhalt |
|---|---|
| [docs/PLAYTEST.md](docs/PLAYTEST.md) | **Playtest: Sets holen und Optik-Abschnitte durchschalten** |
| [docs/UEBERSICHT.md](docs/UEBERSICHT.md) | Optik und Waffen aller Sets, Waffen-DPS im Vergleich |
| [docs/NEUE_ITEMS.md](docs/NEUE_ITEMS.md) | **Anleitung: selbst Items und Sets hinzufügen, mit Beispiel** |
| [docs/SETS.md](docs/SETS.md) | Nachschlagewerk zu allen Feldern der `sets.yaml` |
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
   `>> Loaded 3254 custom heirloom tiers for 205 set slots`.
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

Beide Dateien haben denselben Inhalt (`Item.dbc`), nur Name und Ordner unterscheiden sich. Die Item-Namen kommen vom
Server, in der Sprache des Clients. Ein neuer Patch ist nur nötig, wenn Items dazukommen oder sich Optik oder Art
ändert. Das meldet `tools/release.py`. Bei reinen Werteänderungen genügt es, `Cache` zu löschen.

## Konfiguration

Datei: `env/dist/etc/modules/mod_custom_heirloom.conf`. Alle Optionen kennen nur 1 (an) und 0 (aus).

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

## GM-Befehle

Alle Befehle brauchen GM-Level 3. `selftest` und `give` gehen nur im Spiel, die Serverkonsole antwortet „Nur im Spiel
verwendbar“. `check` und `selftest` melden je Prüfpunkt **OK** oder **FEHLER**.

| Befehl | Wirkung |
|---|---|
| `.heirloom check` | Ändert nichts. Prüft, ob jeder Eintrag der Zuordnungstabelle in `item_template` und `item_dbc` steht, in der Datenbank und im laufenden Server, und ob das Modul aktiv ist. Geht auch in der Serverkonsole (ohne Punkt: `heirloom check`). |
| `.heirloom selftest` | Testet die Umwandlung am eigenen Charakter mit einem Test-Item und entfernt es danach wieder. Das Ergebnis erscheint, sobald die Datenbank gespeichert hat. |
| `.heirloom give <Set>` | Gibt dem eigenen Charakter das ganze Set samt Waffen in der Stufe seines Levels, z. B. `.heirloom give mage`. Ohne Namen listet er die Sets der eigenen Klasse. |

`give` lehrt die Waffenfertigkeiten, legt an, was auf einen leeren Platz passt, und legt den Rest in den Rucksack (nicht
in weitere Taschen). Einhandwaffen gibt es doppelt, wenn das Set keinen Schild hat. Sets anderer Klassen lehnt er ab.

Der Selbsttest braucht **einen leeren Rüstungsplatz**, zu dem es ein Erbstück gibt (z. B. Umhang ablegen). Eigene Items
fasst er nicht an. Der Charakter muss leben und außerhalb des Kampfes sein, Klasse und Level sind egal. Den genauen
Ablauf und was der Test nicht abdeckt, beschreibt [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#selbsttest).

Items erzeugen: `.additem 950040` (Brust, Stufe 1). Das Item springt sofort auf die Stufe, die zum Level passt.

## Wichtig

**Erbstücke nie einfach aus der Datenbank entfernen.** Findet der Server zu einem Item keinen Eintrag in
`item_template`, löscht er es beim Login endgültig aus dem Inventar. Vor dem Entfernen des Moduls
[docs/UPDATING.md](docs/UPDATING.md#modul-sicher-abschalten) lesen.
