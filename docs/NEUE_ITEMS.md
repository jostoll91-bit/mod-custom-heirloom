# Anleitung: eigene Items und Sets hinzufügen

Von der Idee bis zum Item im Spiel. Programmieren ist nicht nötig: Alles steht in `tools/sets.yaml`, den Rest
erledigt der Generator. Was jedes Feld bedeutet, steht in [SETS.md](SETS.md).

**Was geht:** Rüstungssets (9 Teile) und Waffen, Schilde und Nebenhände für jede Klasse. Du legst Klasse, Namen, Verteilung
der Werte und Optik fest. Die genauen Zahlen berechnet der Generator, immer für alle Stufen auf einmal.

**Was nicht geht:** ein einzelnes Item mit von Hand gewählten Zahlen, Ringe, Schmuck, Halsketten, Relikte und Wurfwaffen.

## Drei goldene Regeln

1. **`id_index` und `index` nie ändern**, wenn ein Set einmal freigegeben ist.
2. **Vor dem Freigeben immer alle Sets generieren**, also `generate.py` ohne `--set`. Mit `--set <Name>` fehlen die übrigen
   Sets im SQL und im Client-Patch, das ist nur zum Ausprobieren.
3. Zeigt `release.py` die Meldung **„ACHTUNG: Items fallen weg“**, nicht freigeben. Meist wurde mit `--set` generiert.

## Der Ablauf in Kurzform

```bash
cd /root/azerothcore-wotlk/modules/mod-custom-heirloom
nano tools/sets.yaml                                                  # 1. Set eintragen oder ändern
python3 tools/generate.py                                             # 2. berechnen
less tools/output/bericht.md                                          # 3. Ergebnis ansehen
python3 -m pytest tools/tests                                         # 4. prüfen (rund 1 Minute)
python3 tools/release.py                                              # 5. Unterschied ansehen
python3 tools/release.py --yes                                        # 6. freigeben
# 7. Sicherung anlegen, Worldserver neu starten   8. Patches verteilen   9. im Spiel testen   10. committen
```

Bis Schritt 5 kann nichts kaputtgehen: Server und Datenbank bleiben unberührt, beliebig oft wiederholen ist erlaubt.
Schritt 6 wirkt beim nächsten Serverstart.

## Beispiel 1: ein vorhandenes Set ansehen

Alle 19 Sets sind freigegeben. Was sie tragen, steht in [UEBERSICHT.md](UEBERSICHT.md), die Zahlen eines Sets im Bericht.
Nur ein Set zu berechnen geht schneller und schreibt mit `--check` keine Dateien:

```bash
python3 tools/generate.py --set warrior_dps --check | less
```

## Beispiel 2: ein ganz neues Set

Wir bauen ein Bären-Set für Druiden: viel Ausdauer, Beweglichkeit und Ausweichen, dazu eine Stangenwaffe.

### Schritt 1: Set eintragen

**a) Freie Nummer suchen.**

```bash
grep -E '^    id_index:|^  id_index:' tools/sets.yaml
```

Vergeben sind 0 bis 18 (Sets), 19 bis 24 (Hals und Ringe) und 25 (Schmuckstücke `str_dps`), 26 bis 30 sind für die
übrigen Schmuckstücke reserviert (`reserved` in `sets.yaml`). Die nächste freie Nummer ist also **31**, die letzte mögliche 49.

**b) Unter `sets:` eintragen**, zum Beispiel direkt nach `druid_feral`. Die Einrückung (2 und 4 Leerzeichen) ist wichtig:

```yaml
  druid_bear:
    id_index: 31
    class: druid
    name_en: "of the Great Bear"
    name_de: "des Großen Bären"
    role: { en: "Bear", de: "Bär" }
    weights: { stamina: 32, agility: 30, dodge: 14, hit: 8, expertise: 10, armor_penetration: 6 }
    looks: [ { from: 1, display: null }, { from: 40, display: null, itemset: 185 } ]
```

- `name_de` steht hinter dem Slot-Namen: „Weste des Großen Bären“.
- `role` (Pflicht) erscheint im Menü des Quartiermeisters: „Bär: Rüstung und Waffen des Großen Bären“.
- `weights`: Nur das Verhältnis zählt. Ausdauer muss dabei sein, dazu Stärke, Beweglichkeit oder Intelligenz.
- `looks`: bis 39 wählt der Generator selbst, ab 40 sieht das Set aus wie Item-Set 185
  („Wildheart Raiment“).

**c) Unter `set_weapons:` die Waffe eintragen:**

```yaml
  druid_bear:         { types: [polearm], theme: [bear, wild, beast, nature, claw, guard] }
```

Ein Stab (`staff`) ginge hier nicht: Er bringt immer Zaubermacht mit, und der Generator bricht mit „mehr als 5 Werte“ ab.

### Schritt 2: Berechnen

```bash
python3 tools/generate.py
```

Ausgabe: `4429 Items, Item.dbc 46096 -> 50525 Einträge` und die Liste der Dateien in `tools/output/`. Das sind die 4229
vorhandenen Items und 200 neue (9 Rüstungsteile und 1 Waffe, je 20 Stufen).

### Schritt 3: Bericht ansehen

`tools/output/bericht.md` enthält für jedes Set:

- **Verteilung der Sekundärwerte:** welcher Slot was trägt, und ob das ganze Set die Gewichte trifft
- **Vergleich mit Original-Erbstücken:** Die Spalte „Budget“ ist der faire Vergleich.
- je Slot alle Stufen mit ID, Rüstung und Werten
- **Optik-Vorschläge** für Waffen mit Links zu Wowhead. Das Kreuz bei „genutzt“ zeigt die aktuelle Wahl.

Gefällt etwas nicht: YAML ändern, Schritt 2 wiederholen.

### Schritt 4: Prüfen

```bash
python3 -m pytest tools/tests
```

Am Ende muss `passed` ohne `failed` stehen. Die Tests prüfen immer alle Sets der YAML, auch die nicht freigegebenen.

### Schritt 5: Unterschied ansehen

```bash
python3 tools/release.py | tail -5
```

```
Zeilen: 0 geändert, 681 neu, 0 entfernt
Neuer Client-Patch nötig: item_dbc ändert sich, die MPQs liegen in tools/output/.

Nichts freigegeben. Mit --yes freigeben.
```

Genau so soll es aussehen: **0 geändert, 0 entfernt**, also bleiben die vorhandenen Sets unberührt. 681 sind 170 Items in je
4 Tabellen und eine Zeile für das Set selbst. Ohne `| tail -5` erscheint jede einzelne Zeile.

### Schritt 6: Freigeben

```bash
python3 tools/release.py --yes
```

### Schritt 7: Sicherung und Neustart

```bash
mysqldump -u <Benutzer> -p --single-transaction acore_characters | gzip > /root/backup/acore_characters_$(date +%F).sql.gz
```

Danach den Worldserver neu starten. Bauen ist nicht nötig, es hat sich kein C++-Code geändert. Im Log muss jetzt
`>> Loaded 4429 custom heirloom tiers for 233 set slots` stehen.

### Schritt 8: Patches verteilen

`tools/output/patch-enUS-4.MPQ` nach `Data/enUS/` und `tools/output/patch-deDE-4.MPQ` nach `Data/deDE/` kopieren,
auf jedem Client den Ordner `Cache` löschen. Genauer in der [README](../README.md#client-patches-verteilen).

### Schritt 9: Im Spiel testen

1. `.heirloom check`: alles OK?
2. `.heirloom selftest`: alles OK? (vorher einen Rüstungsplatz leeren)
3. Items holen: `.heirloom give druid_bear` gibt das ganze Set. Einzeln mit `.additem`, die ID rechnet sich so: **950000 + id_index x 1000 + index x 20**. Für `druid_bear` (31) beginnt der Bereich
   bei 981000:

   | Teil | index | Befehl |
   |---|---|---|
   | Kopf | 0 | `.additem 981000` |
   | Schultern | 1 | `.additem 981020` |
   | Brust | 2 | `.additem 981040` |
   | Gürtel | 3 | `.additem 981060` |
   | Beine | 4 | `.additem 981080` |
   | Füße | 5 | `.additem 981100` |
   | Handgelenke | 6 | `.additem 981120` |
   | Hände | 7 | `.additem 981140` |
   | Rücken | 8 | `.additem 981160` |
   | Stangenwaffe | 17 | `.additem 981340` |

   Das ist jeweils Stufe 1. Das Item springt sofort auf die Stufe, die zum Level des Charakters passt.
4. Anlegen, verzaubern, `.levelup 5`: Neue Werte, Verzauberung noch da, Aussehen richtig?

### Schritt 10: Committen

```bash
git add tools/sets.yaml data/sql/db-world/mod_custom_heirloom_items.sql CHANGELOG.md
git commit -m "Neues Set druid_bear"
git push origin main
```

Vorher im `CHANGELOG.md` eine Zeile ergänzen.

## Beispiel 3: Optik ändern

**Rüstung:** Auf Wowhead (WotLK) ein Original-Set suchen. Die Nummer steht in der Adresse (`item-set=185`). Eintragen:

```yaml
    looks:
      - { from: 1, display: null }
      - { from: 40, display: null, itemset: 185, items: { back: 18495 } }
```

`items` ersetzt einzelne Teile, hier den Umhang, denn die meisten Sets haben keinen. Die Zahl ist die ID des
Original-Items. Bei mehr Abschnitten wie bei `warrior_tank` einfach weitere Zeilen mit `from` ergänzen.

**Waffe:** einen Vorschlag aus dem Bericht nehmen oder ein anderes Original-Item derselben Waffenart:

```yaml
  druid_bear:         { types: [polearm], theme: [bear, wild], items: { 40: { polearm: 27903 } } }
```

Die `40` muss ein `from` aus den `looks` sein. Danach ab Schritt 2 weiter. Optik-Änderungen brauchen einen neuen Patch.

## Beispiel 4: Werte ändern

Mehr Ausweichen: in `weights` `dodge` erhöhen. Alle Teile stärker oder schwächer: `budget.power_factor`, das wirkt aber auf
alle Sets. Danach ab Schritt 2 weiter, ein Patch ist nicht nötig, nur `Cache` löschen. Spieler behalten ihre Items, die
Werte ändern sich mit.

Bei gewollten Änderungen an `warrior_tank` schlägt `test_tank_matches_released_sql` fehl, bis sie
freigegeben ist. Das ist Absicht: Der Test schützt vor versehentlichen Änderungen.

## Beispiel 5: einem Set eine Waffe hinzufügen

In `set_weapons` die Waffenart an `types` anhängen, z. B. `types: [sword_1h, shield, axe_1h]`. Die Arten stehen unter
`weapon_types`. Bestehende IDs ändern sich nicht. Die Sekundärwerte der anderen Waffen des Sets können sich verschieben,
das zeigt Schritt 5.

## Fehlermeldungen des Generators

| Meldung | Ursache und Lösung |
|---|---|
| `Jedes Set braucht ein eigenes id_index` | Nummer fehlt oder ist doppelt |
| `Unbekanntes Set: …` | Name bei `--set` anders geschrieben als in der YAML |
| `unbekannte Werte […]` | Tippfehler in `weights`, erlaubte Namen stehen in [SETS.md](SETS.md#sets) |
| `mehr als 5 Werte` | Zauberwaffe (`staff`, `caster_mace`) in einem Set ohne Zauberwerte: andere Waffenart wählen |
| `Zu viele Sekundärwerte für max_stats_per_item` | weniger verschiedene Werte in `weights` |
| `Item-Set … hat keine passenden Teile` | Das Set hat eine andere Rüstungsklasse |
| `Item … passt nicht als Optik für …` | falscher Slot, falsche Rüstungsklasse, oder der Umhang ist kein Stoff |
| `Keine Optik für … gefunden` | Teil unter `items` selbst angeben |
| `ID-Bereich … enthält fremde Items` | In der Datenbank liegen andere Items in diesem Bereich. Auch nach einer **Namensänderung** eines freigegebenen Sets, siehe unten |
| `yaml.scanner.ScannerError`, `yaml.parser.ParserError` | Einrückung, Klammer oder Anführungszeichen, die Zeile steht dabei |

### Ein freigegebenes Set umbenennen

Der Generator erkennt eigene Items am englischen Namen. Ändert sich `name_en` oder ein Name in `slot_names_en`, hält er
die alten Einträge in der Datenbank für fremde und bricht ab. `name_de` lässt sich ohne Weiteres ändern. Den englischen
Namen am besten vor der ersten Freigabe endgültig festlegen.

## Rückgängig machen

- **Noch nicht freigegeben:** `git restore tools/sets.yaml`
- **Freigegeben, Server noch nicht gestartet:** `git restore data/sql/db-world/ tools/sets.yaml`
- **Schon gestartet:** Das Set wieder aus der YAML zu nehmen, entfernt die Items nicht aus der Datenbank, und gelöschte
  Zeilen kosten Spieler ihre Items. Besser das Set stehen lassen und nicht mehr vergeben. Für alles andere:
  [UPDATING.md](UPDATING.md#modul-sicher-abschalten).
