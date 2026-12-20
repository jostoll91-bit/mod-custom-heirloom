# Aufbau der sets.yaml

Nachschlagewerk zu `tools/sets.yaml`. Eine Schritt-für-Schritt-Anleitung steht in [NEUE_ITEMS.md](NEUE_ITEMS.md).

## Feste Regeln

1. **`id_index` und `index` nie ändern und nie neu vergeben.** Daraus entstehen die Item-IDs, und die stehen in den
   Inventaren der Spieler. Eine geänderte Nummer macht aus einem Helm womöglich einen Gürtel eines anderen Sets.
2. **Freigegebene Sets, Slots und Waffenarten nie löschen, solange Spieler Items davon besitzen.** Der Server löscht Items ohne
   `item_template` beim Login. Auch die Nummer eines nie freigegebenen Sets lieber nicht wiederverwenden.
3. **`tier_interval`, `min_level`, `max_level` und `item_id_start` nach der ersten Freigabe nicht mehr ändern.** Sie
   verschieben die IDs aller Stufen. Dasselbe gilt für `start_level` einer Klasse: Ein höherer Wert entfernt Stufen.
4. **Waffenart, `inventory_type` und `delay` einer freigegebenen Waffe nicht ändern.** Eine angelegte Waffe würde sonst in der
   Hand zu einer anderen Art.
5. Frei änderbar sind Namen, `weights`, `looks`, `budget`, `theme`, `items` und `candidates`.
6. Einrückung mit Leerzeichen, nie mit Tabulatoren.

Die Tests prüfen Regel 1 bis 3 gegen den freigegebenen Stand (`test_released_ids_stay`).

## global

| Feld | Bedeutung |
|---|---|
| `tier_interval` | Abstand der Stufen in Leveln |
| `min_level`, `max_level` | erste und letzte Stufe |
| `item_id_start` | Anfang des ID-Bereichs |
| `quality` | 7 = Erbstück. Nicht nur Optik: Damit können Krieger, Paladine, Jäger und Schamanen die Rüstung ab 40 ohne Rüstungsfertigkeit tragen |
| `account_bound` | `true` = an den Account gebunden |
| `same_name_all_tiers`, `xp_bonus` | nur zur Dokumentation, der Generator wertet sie nicht aus |

## budget

| Feld | Bedeutung |
|---|---|
| `reference` | `heirloom` = Original-Erbstücke, `blue` = blaue Items |
| `reference_quality`, `reference_level_window` | Qualität der Vergleichs-Items (3 = blau) und erlaubter Level-Abstand |
| `power_factor` | Stärke der Rüstung, 1.0 = wie die Referenz, 1.1 = 10 % stärker |
| `weapon_power_factor` | dasselbe für Waffen, Schilde und Nebenhände |
| `max_stats_per_item` | höchstens so viele Werte je Item (3 bis 10), Ausdauer und Primärwert zählen mit |
| `stat_exponent` | Form der Budget-Formel, an echten Items gemessen, nicht ändern |
| `armor` | nur zur Dokumentation |
| `stat_costs` | Kosten eines Punkts. Werte ohne Eintrag kosten `default` |
| `stat_min_level` | ab dieser Stufe erscheint der Wert, vorher geht sein Anteil an die übrigen |

Änderungen an `budget` wirken auf **alle** Sets.

## slots

| Feld | Bedeutung |
|---|---|
| `index` | feste Nummer, 0 bis 49, gemeinsam mit `weapon_types` |
| `inventory_type` | WoW-Nummer des Ausrüstungsplatzes |
| `slot_factor` | Größe des Slots beim Verteilen der Sekundärwerte |

Der Generator unterstützt die 9 vorhandenen Rüstungsslots. Schmuck, Ringe und Halsketten gehen nicht durch einen neuen
Eintrag allein, dafür fehlen Referenz, Namen und Optik-Suche im Code.

## classes

| Feld | Bedeutung |
|---|---|
| `mask` | Klassen-Bit für `AllowableClass` |
| `start_level` | erste Stufe (Todesritter 55) |
| `armor` | Rüstungsklasse ab Level: `cloth`, `leather`, `mail`, `plate` |

## sets

```yaml
  warrior_dps:                       # interner Name, für set_weapons und .heirloom give
    id_index: 1
    class: warrior
    name_en: "of the Battle Cry"
    name_de: "des Schlachtrufs"
    weights: { strength: 35, stamina: 18, crit: 15, hit: 12, expertise: 8, armor_penetration: 12 }
    looks:
      - { from: 1, display: null }
      - { from: 40, display: null, itemset: 511, items: { back: 13340 } }
```

| Feld | Bedeutung |
|---|---|
| `id_index` | feste Nummer des Sets, 0 bis 49. Vergeben sind 0 bis 18, die nächste freie ist 19 |
| `class` | Name aus `classes` |
| `name_en`, `name_de` | Zusatz hinter dem Slot-Namen: „Helm des Schlachtrufs“ |
| `weights` | Verteilung der Werte im ganzen Set. Nur das Verhältnis zählt, die Summe muss nicht 100 sein |
| `looks` | Optik je Levelbereich, siehe unten |

**Werte für `weights`:** `strength`, `agility`, `intellect`, `spirit`, `stamina`, `defense`, `dodge`, `parry`, `block`,
`block_value`, `hit`, `crit`, `haste`, `expertise`, `attack_power`, `armor_penetration`, `spell_power`, `mp5`.

- `stamina` ist Pflicht und auf jedem Item, ebenso der höchste Wert aus Stärke, Beweglichkeit und Intelligenz.
- Alle übrigen sind Sekundärwerte. Davon trägt ein Item höchstens 3 (bei `max_stats_per_item: 5`).

### looks

Jeder Eintrag gilt ab `from` bis zum nächsten. Der erste beginnt bei `start_level` der Klasse. Wechselt die Klasse bei 40
die Rüstungsklasse, muss bei 40 ein neuer Eintrag beginnen.

| Feld | Bedeutung |
|---|---|
| `from` | ab dieser Stufe |
| `display` | Pflicht: `null` = über `itemset`, `items` oder automatisch wählen. Sonst feste DisplayIDs für alle 9 Slots: `{ head: 12345, … }` |
| `itemset` | optional: Nummer eines Original-Sets, dessen Optik übernommen wird |
| `items` | optional: einzelne Teile nach ID des Original-Items, `{ back: 18495 }`. Geht vor `itemset` |

Rüstungsklasse und Slot der Vorlage müssen passen (ein Platten-Helm für den Platten-Bereich), Umhänge sind immer Stoff.
Es wird nur das Aussehen übernommen, nie die Werte. Roben gelten als `chest`: Das Item bekommt dann auf diesen Stufen
`InventoryType` 20 (Robe) statt 5, sonst zeigt der Client nur ein Oberteil. Der Platz am Charakter ist derselbe.
Optiken mit Allianz- oder Horde-Texturen lehnen die Tests ab (`test_looks_exist_without_faction_crests`).

## weapon_types

| Feld | Bedeutung |
|---|---|
| `index` | feste Nummer, gemeinsam mit `slots` (vergeben: 0 bis 22) |
| `class`, `subclass`, `inventory_type`, `sheath` | WoW-Nummern für Art, Platz und Trageposition |
| `reference` | ID des Original-Erbstücks für Schaden, Tempo und Budget. Fehlt bei Schild und Nebenhand |
| `delay` | anderes Tempo in ms als beim Original |
| `dps`, `damage_type`, `ammo_type`, `ranged_mod` | Sonderfälle für Zauberstab und Bogen |
| `model` | Anfang des Modellnamens, filtert artfremde Optiken |
| `name_en`, `name_de` | Name der Waffe vor dem Set-Zusatz |

`staff` und `caster_mace` sind **Zauberwaffen**: Ihre Originale haben feste Zaubermacht, die immer dazukommt. Für Sets ohne
Zauberwerte sind sie ungeeignet.

## set_weapons

| Feld | Bedeutung |
|---|---|
| `types` | Waffenarten des Sets. Später ergänzen ist erlaubt, entfernen nicht |
| `theme` | englische Wortanfänge, die bei den Optik-Vorschlägen bevorzugt werden |
| `items` | gewählte Optik: `{ <from>: { <Waffenart>: <ID des Original-Items> } }`. Ohne Auswahl gilt der erste Vorschlag. Die Trageposition der Vorlage darf abweichen, das Item behält die seiner Waffenart |
| `candidates` | eigene Vorschlagsliste statt der automatischen, gleicher Aufbau mit Listen von IDs |

`<from>` muss ein `from` aus den `looks` des Sets sein. Sets ohne Waffen dürfen hier fehlen.

## slot_names_en, slot_names_de

Slot-Namen je Rüstungsklasse.

## Nach jeder Änderung

1. Generieren: `python3 tools/generate.py` (baut **alle** Sets, `--set` nur zum Ausprobieren)
2. `tools/output/bericht.md` ansehen
3. Tests: `python3 -m pytest tools/tests`
4. Unterschied ansehen: `python3 tools/release.py`
5. Freigeben: `python3 tools/release.py --yes`
6. Committen und pushen
7. Worldserver neu starten, `.heirloom check`
8. Meldet `release.py` „Neuer Client-Patch nötig“: MPQs auf alle Clients verteilen. Immer: Ordner `Cache` der Clients löschen.

| Geändert | Neustart | Neuer Patch | Cache löschen |
|---|---|---|---|
| Werte, Namen | ja | nein | ja |
| Optik | ja | ja | ja |
| neues Set oder neue Waffe | ja | ja | ja |
