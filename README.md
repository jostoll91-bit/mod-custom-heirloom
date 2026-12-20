# mod-custom-heirloom

AzerothCore-Modul (WotLK 3.3.5a) für eigene Erbstück-Sets, deren Stufe sich dem Level des Charakters anpasst.

## Konfiguration

Alle Optionen stehen mit Beschreibung in `conf/mod_custom_heirloom.conf.dist`. Für Waffen wichtig:

- `CustomHeirloom.TeachWeaponSkill` (Standard 1): Das Modul lehrt die passende Waffen- oder Schildfertigkeit, wenn ein
  Charakter eine Erbstück-Waffe aus diesem Modul erhält (auch aus der Post). Beim Login holt es das nach, falls eine
  im Besitz ist und die Fertigkeit fehlt. Es lehrt nur Fertigkeiten, die die Klasse grundsätzlich lernen kann.

## Empfohlene Server-Einstellungen

In der `worldserver.conf` (das Modul ändert sie nicht):

- `AlwaysMaxWeaponSkill = 1`: Frisch gelernte Waffenfertigkeiten starten auf dem Maximum des Levels statt bei 1 und
  bleiben beim Levelaufstieg auf dem Maximum. Sonst verfehlt ein Charakter nach einem späten Wechsel der Waffenart oft.
  Die Einstellung gilt serverweit, auch für Bots.

## Generator

- `tools/generate.py`: berechnet die Items aus `tools/sets.yaml`, schreibt nur nach `tools/output/`
- `tools/release.py`: zeigt den Unterschied zum freigegebenen Stand, `--yes` gibt frei
- `tools/tests/test_generator.py`: prüft die Items aller Sets (braucht Weltdatenbank und extrahierte Client-DBCs)
