# mod-custom-heirloom

AzerothCore-Modul (WotLK 3.3.5a) für eigene Erbstück-Sets.
Projektziel und zentrale Set-Definition: siehe `tools/sets.yaml`.

## Sprache und Umgebung

- Dem Nutzer immer auf Deutsch antworten.
- **"Der Klon"** ist die VM, auf der Claude läuft: der Testserver des Nutzers. Das Repo ist dieses Modul.
- **"Der echte Server"** ist die Original-VM, von der der Klon stammt. Darauf gibt es keinen Zugriff.
- Alle Entwicklung und alle Tests laufen auf dem Klon. Erst das fertige Modul zieht auf den echten Server um
  (Anleitung später in `docs/DEPLOY.md`).

## Dokumentation

Vor Änderungen lesen und nach Änderungen aktuell halten:

- `README.md`: Installation, alle Konfigurationsoptionen, Client-Patches, GM-Befehle
- `docs/ARCHITECTURE.md`: Funktionsweise, Designentscheidungen, Datenfluss, Selbsttest
- `docs/UPDATING.md`: zuletzt getesteter AzerothCore-Commit, alle Berührungspunkte mit dem Kern, Update-Checkliste,
  Modul sicher abschalten
- `docs/SETS.md`: alle Felder der `sets.yaml` und die festen Regeln
- `docs/NEUE_ITEMS.md`: Anleitung des Nutzers für neue Items und Sets
- `docs/UEBERSICHT.md`: Optik und Waffen aller Sets, Waffen-DPS im Vergleich. `docs/looks-vorschlag.md`: Vorgaben des Nutzers dazu
- `docs/PLAYTEST.md`: Anleitung des Nutzers zum Testen aller Sets im Spiel
- `docs/VERZAUBERUNGEN.md`: alle Verzauberungen mit BaseLevel 0, Auswahl für den Quartiermeister markiert
- `docs/PLAN.md`: Planung, Recherche, Testplan im Spiel
- `CHANGELOG.md`: bei jeder Änderung ergänzen, die Spieler, Daten oder Bedienung betrifft

## Umgebung

- **AzerothCore-Quellcode:** `/root/azerothcore-wotlk`
- **Build-Verzeichnis:** `/root/azerothcore-wotlk/var/build/obj`
- **Build:** `./acore.sh compiler build` im Verzeichnis `/root/azerothcore-wotlk`
- **Server installiert nach:** `/root/azerothcore-wotlk/env/dist` (Programme in `bin/`, Konfiguration in `etc/`)
- **DBC-Dateien des Servers:** `/root/azerothcore-wotlk/env/dist/bin/dbc`
  (`DataDir = "."`, also relativ zum Startverzeichnis `bin/`); die Texte darin sind englisch
- **Datenbanken:** `acore_world`, `acore_auth`, `acore_characters` auf localhost (127.0.0.1:3306).
  Zugangsdaten stehen in `/root/azerothcore-wotlk/env/dist/etc/worldserver.conf`.
- **Server läuft als:** tmux-Sitzungen `world-session` (Worldserver) und `auth-session` (Authserver),
  gestartet vom Nutzer über `/root/start.sh`.
  Ist ein Neustart nötig, dem Nutzer Bescheid sagen und ihn nicht selbst starten.
- **Clients:** zwei Sprachen, beide 3.3.5a: enUS (Client des Nutzers) und deDE (Client des Bruders)
- **Extrahierte Client-DBCs** (wirksame Version nach Ladereihenfolge, nicht im Repo):
  enUS unter `/root/client-enUS/DBFilesClient/`, deDE unter `/root/client-enUS/DBFilesClient-deDE/`
- **Client-Patch:** wird zweimal gebaut, als `patch-enUS-4.MPQ` (gehört nach `Data/enUS/`) und als `patch-deDE-4.MPQ`
  (gehört nach `Data/deDE/`). Beide enthalten dieselbe `Item.dbc` und je eine eigene `Spell.dbc` (Schmuckstücke, seit
  Phase C), die Patches sind also nicht mehr identisch
- **Client-Archive:** nicht mehr auf der VM, nur noch die extrahierten DBCs (siehe oben)
- **Patch M:** Auf dem enUS-Client des Nutzers ist `patch-enUS-M.MPQ` vorhanden, ein reiner Karten-Patch ohne `Item.dbc`.
  Er kollidiert nicht mit unserem Patch und kann ignoriert werden. Seine vier Karten-DBCs (`WorldMapArea`,
  `WorldMapTransforms`, `DungeonMap`, `DungeonMapChunk`) sind in den extrahierten DBCs nicht enthalten.
  Inhaltsliste: `/root/client-enUS/patch-enUS-M-inhalt.txt`
- **Entfernte Altlasten:** Die Items 70000 und 70001 (Reste eines früheren Versuchs) wurden am 2026-12-20 aus
  `acore_world.item_template` gelöscht. Das Backup liegt unter `/root/backup/`.

## Regeln

- Aufrufe interner Kern-Funktionen (Item, Player, Mail, Datenbank, DBC-Stores) gehören nur in `src/HeirloomCore.cpp`.
  Neue Aufrufe und Hooks in die Tabellen von `docs/UPDATING.md` eintragen.
- Datenbank: schreiben nur über Transaktionen mit `CommitTransaction`/`AsyncCommitTransaction`, nie
  `DirectCommitTransaction` oder `DirectExecute` (Serverabsturz). Regeln in `docs/ARCHITECTURE.md`, Abschnitt
  Datenbankzugriffe.
- Befehle, die einen Charakter brauchen, holen ihn über `GetPlayerOrRefuse`.
- Nach Änderungen am Generator, an `sets.yaml` oder am C++-Code: `python3 -m pytest tools/tests` (rund 1 Minute).
- Vor dem Freigeben `generate.py` ohne `--set` aufrufen (baut alle Sets), sonst fehlen Sets in SQL und Patch.
- Item-Namen: Der englische Name (`name_en` + `slot_names_en` aus `tools/sets.yaml`) kommt nach `item_template.name`,
  der deutsche (`name_de` + `slot_names_de`) nach `item_template_locale` mit `locale` = `'deDE'`.
- Für DBCs ohne Texte (wie `Item.dbc`) reicht eine gemeinsame Grundlage: `/root/client-enUS/DBFilesClient/Item.dbc`.
  DBCs mit Texten (`Spell.dbc`) baut der Generator je Sprache auf ihrer eigenen Grundlage
  (`DBFilesClient/` bzw. `DBFilesClient-deDE/`), jede kommt nur in den Patch ihrer Sprache.
- Keine Passwörter oder Zugangsdaten in dieses Repository schreiben, es landet auf GitHub.

## Generieren und Freigeben

- `tools/generate.py` schreibt SQL, `Item.dbc`, MPQs und Bericht nur nach `tools/output/` (nicht im Repo).
- `tools/release.py` zeigt den Diff zum freigegebenen Stand, `tools/release.py --yes` kopiert das SQL nach
  `data/sql/db-world/`. Der Worldserver spielt diesen Ordner beim nächsten Start automatisch ein.
- **Freigeben (`--yes`) nur nach ausdrücklichem Okay des Nutzers.** Vorher den Diff zeigen.
- Hat sich C++-Code geändert, nur zusammen mit dem passenden Build freigeben.
- Dateien in `data/sql/db-world/` nie von Hand oder auf anderem Weg ändern.
- Quartiermeister: Rollen in `tools/enchants.yaml`, NPC und Positionen in `tools/npcs.yaml`. Hat der Nutzer NPCs im
  Spiel verschoben (`.npc move`), vor dem nächsten Freigeben `tools/export_npcs.py` laufen lassen, sonst setzt die
  Freigabe die alten Positionen wieder ein.

## Git

- Nach jedem Commit mit `git push origin main` pushen. Die Anmeldedaten sind über den Credential-Helper gespeichert.
- Kein Force-Push (kein `--force`, kein `--force-with-lease`), kein Umschreiben bereits gepushter Commits
  (kein `rebase`, kein `amend` auf gepushte Commits).
- Keine Änderungen an der Git-Konfiguration, an der Remote-URL oder an den gespeicherten Zugangsdaten.
- Vor jedem Commit mit `git status` und `git diff --cached` prüfen, dass keine Zugangsdaten, Backups, MPQs oder DBCs
  mit hineinrutschen.
- Schlägt ein Push fehl, keine Umgehung versuchen, sondern dem Nutzer Bescheid sagen.
