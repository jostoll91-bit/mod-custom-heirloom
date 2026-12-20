# Änderungen

Neueste zuerst. Jeder Eintrag nennt, ob ein Neubau, ein neuer Client-Patch oder nur ein Neustart nötig ist.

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
