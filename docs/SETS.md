# Aufbau der sets.yaml

Nachschlagewerk zu `tools/sets.yaml`. Eine Schritt-für-Schritt-Anleitung steht in [NEUE_ITEMS.md](NEUE_ITEMS.md).

## Feste Regeln

1. **`id_index` und `index` nie ändern und nie neu vergeben.** Daraus entstehen die Item-IDs, und die stehen in den
   Inventaren der Spieler. Eine geänderte Nummer macht aus einem Helm womöglich einen Gürtel eines anderen Sets.
2. **Freigegebene Sets, Slots und Waffenarten nie löschen, solange Spieler Items davon besitzen.** Der Server löscht Items ohne
   `item_template` beim Login. Auch die Nummer eines nie freigegebenen Sets lieber nicht wiederverwenden.
3. **Stufen (`global.tiers`):** Das Level einer Stufe darf sich ändern, ihre Position in der Liste nicht: Der Index
   (0 bis 19) ist Teil der Item-ID. Höchstens 20 Einträge, streng aufsteigend. Bis zum Umzug auf den echten Server
   dürfen Stufen hinten angehängt werden. **Danach ändern sich IDs nie mehr**: keine Stufe entfernen oder einfügen,
   nur Level anpassen. `item_id_start` nie ändern, `start_level` einer Klasse nie erhöhen (entfernt Stufen).
   Vorhandene Items wandelt der Server beim nächsten Login oder Levelaufstieg in die passende Stufe um.
4. **Waffenart und `inventory_type` einer freigegebenen Waffe nicht ändern.** Eine angelegte Waffe würde sonst in der
   Hand zu einer anderen Art. Das Tempo (`delay`) darf sich ändern: Die Umwandlung angelegter Waffen rechnet die Werte
   über `_ApplyItemMods` ab und wieder an, also auch das Tempo.
5. Frei änderbar sind Namen, `weights`, `looks`, `budget`, `theme`, `items` und `candidates`.
6. Einrückung mit Leerzeichen, nie mit Tabulatoren.

Die Tests prüfen Regel 1 bis 3 gegen den freigegebenen Stand (`test_released_ids_stay`: jede freigegebene ID bleibt mit
demselben Set und Slot) und die Stufenliste (`test_tier_list`).

## global

| Feld | Bedeutung |
|---|---|
| `tiers` | Level der Stufen, höchstens 20, streng aufsteigend, 1 bis 80. Der letzte Eintrag ist die Höchststufe |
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
| `index` | feste Nummer, 0 bis 49, gemeinsam mit `weapon_types` und `jewelry_slots` |
| `inventory_type` | WoW-Nummer des Ausrüstungsplatzes |
| `slot_factor` | Größe des Slots beim Verteilen der Sekundärwerte |

Der Generator unterstützt die 9 vorhandenen Rüstungsslots. Hals und Ringe stehen unter `jewelry_slots` und gehören zu
den Kategorien, nicht zu den Sets.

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
    role: { en: "Damage", de: "Schaden" }
    weights: { strength: 35, stamina: 18, crit: 15, hit: 12, expertise: 8, armor_penetration: 12 }
    looks:
      - { from: 1, display: null }
      - { from: 40, display: null, itemset: 511, items: { back: 13340 } }
```

| Feld | Bedeutung |
|---|---|
| `id_index` | feste Nummer des Sets, 0 bis 49, gemeinsam mit `categories`. Vergeben sind 0 bis 24, reserviert 25 bis 30, die nächste freie ist 31 |
| `class` | Name aus `classes` |
| `name_en`, `name_de` | Zusatz hinter dem Slot-Namen: „Helm des Schlachtrufs“ |
| `role` | Pflicht, `en` und `de`: Spielweise im Menü des Quartiermeisters, daraus wird „Schaden: Rüstung und Waffen des Schlachtrufs“. Kategorien haben das Feld ebenso („Stärke, Schaden: Hals und Ringe der Vorhut“). Höchstens 150 Zeichen samt Namen |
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
| `index` | feste Nummer, gemeinsam mit `slots` und `jewelry_slots` (vergeben: 0 bis 31, die nächste freie ist 32) |
| `class`, `subclass`, `inventory_type`, `sheath` | WoW-Nummern für Art, Platz und Trageposition |
| `reference` | ID des Original-Erbstücks für Schaden, Tempo und Budget. Fehlt bei Schild und Nebenhand |
| `budget` | `chest`: Werte nicht vom `reference`-Item, sondern Original-Erbstück-Brust x Verhältnis Wurfwaffe zu Brust bei blauen Items. Nur für Wurfwaffen, `reference` liefert dann nur den Schaden |
| `delay` | anderes Tempo in ms als beim Original. `set_weapons.<Set>.delay` geht vor |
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
| `delay` | Tempo in ms je Waffenart nur für dieses Set: `{ sword_1h: 2600 }`. Nur für Waffen mit `reference`. Die DPS bleibt auf Original-Niveau, der Schaden je Treffer folgt aus dem Tempo |
| `variants` | mindestens zwei Waffenarten aus `types`, von denen ein Charakter nur eine bekommt. Der Quartiermeister fragt, welche; `.heirloom give <Set> <Waffenart>` wählt sie, ohne Angabe gilt die erste. Zurzeit nur beim Jäger |

`<from>` muss ein `from` aus den `looks` des Sets sein. Sets ohne Waffen dürfen hier fehlen.

## jewelry_slots, categories, reserved

Hals und Ringe gibt es nicht je Set, sondern je Kategorie (z. B. `str_dps` für Krieger-DPS, Vergelter und
Todesritter-DPS). Jede Kategorie hat einen Hals und zwei verschiedene Ringe. Ein Charakter darf jede Kategorie tragen, zu
deren Sets seine Klasse gehört; Feral-Druiden gehören zu `agi_dps` und `agi_tank`.

| Feld (`jewelry_slots`) | Bedeutung |
|---|---|
| `index` | feste Nummer, wie bei `slots` |
| `inventory_type` | 2 = Hals, 11 = Ring |
| `unique` | einzigartig anlegbar. Die zwei Ringe sind verschiedene Items, also gleichzeitig tragbar |
| `name_en`, `name_de` | Name vor dem Kategorie-Zusatz |

| Feld (`categories`) | Bedeutung |
|---|---|
| `id_index` | feste Nummer, gemeinsam mit den Sets, nie ändern |
| `sets` | Sets, deren Klassen die Kategorie tragen. `AllowableClass` ist das Oder ihrer Klassenmasken |
| `name_en`, `name_de` | Zusatz hinter dem Slot-Namen: „Signet of the Vanguard“ |
| `chest` | Original-Erbstück-Brust (`armor`, `stat`), deren Budget-Kurve gilt |
| `weights` | Verteilung der Werte über Hals und beide Ringe |
| `stats` | Sekundärwerte je Slot (`neck`, `ring_a`, `ring_b`), höchstens 3. Ausdauer und Primärwert kommen immer dazu |
| `looks` | Item, dessen Icon das Teil auf allen Stufen bekommt, je Slot |

**Kalibrierung:** Budget = Original-Erbstück-Brust x Verhältnis Hals bzw. Ring zu Brust bei blauen (sonst grünen) Items,
Median über alle Stufen, `power_factor` wie bei der Rüstung. Kein Sprung zwischen zwei Stufen darf größer sein als der
Sprung der Original-Brust zwischen denselben Stufen. Hält der Median das nicht ein, nimmt der Generator das Verhältnis
je Stufe; hält auch das nicht, bricht er ab (Test `test_jewelry_follows_original_chest`). Keine Rüstung, Itemlevel wie alle
Items derselben Stufe (siehe [ARCHITECTURE](ARCHITECTURE.md#kalibrierung)).

`reserved` (optional) hält `id_index` oder Slot-Nummern (`index`) frei, der Generator vergibt sie nicht. Zurzeit ist
nichts reserviert.

## trinket_slots, trinkets

Je Kategorie zwei Schmuckstücke: eins mit Proc, eins mit On-Use, beide mit einem passiven Wert. Nur Wertebuffs, kein
Schaden, keine Heilung, keine Stapel. Alle sechs Kategorien, auf allen Stufen ab Level 1: Der Quartiermeister gibt
alles auf einmal, ein `trinkets.min_level` lehnt der Generator ab.

| Feld (`trinket_slots`) | Bedeutung |
|---|---|
| `index` | feste Nummer, wie bei `slots`: 26 = `trinket_proc`, 27 = `trinket_use` |
| `inventory_type` | 12 = Schmuckstück |
| `unique` | einzigartig anlegbar. Proc und On-Use sind verschiedene Items, also gleichzeitig tragbar |

| Feld (`trinkets`) | Bedeutung |
|---|---|
| `spell_id_start`, `spell_id_end` | eigener Spell-Bereich 81000–81999. Spell-ID = Start + `spell_index` x 100 + Art x 20 + Nummer der Stufe, Art 0 = Proc-Aura, 1 = Proc-Buff, 2 = On-Use-Buff. Nie ändern |
| `attack_interval` | angenommene Sekunden zwischen zwei Auslösern (Treffer, Zauber, erlittener Treffer), für die Wartezeit auf einen Proc |
| `use_factor` | On-Use im Schnitt so viel stärker als der Proc (1.25) |
| `measure` | echte Schmuckstücke für die Messung: `qualities`, `min_level` |
| `procs.<Auslöser>` | `aura` = Vorlage der Proc-Aura (Chance und `ProcFlags` aus `Spell.dbc`, Filter und interne Abklingzeit aus `spell_proc`, kein Skript erlaubt), `text_en/de` = Text beim Anlegen mit `{effect}` als Platzhalter für den Buff |
| `use.item` | Item, von dem Abklingzeit und Kategorie des On-Use kommen (2 min, Kategorie 1141 mit 20 s) |
| `buffs.<Name>` | `template` (Spell-ID des Originals: Dauer, Symbol, Aura), `stat` (erhöhter Wert, ohne Angabe der Name; so gibt es zwei Buffs desselben Werts mit anderer Vorlage, etwa `spell_power_heal`) und die Texte `text_en/de` (Tooltip), `aura_en/de` (Buff-Leiste), bei Proc-Buffs `effect_en/de` (Teil des Textes beim Anlegen). `$s1` und `$d` füllt der Client |
| `groups.<Kategorie>` | `id_index` (Items), `spell_index` (Spells), je `proc` und `use`: `passive` (Wert), beim Proc `trigger` (Name unter `procs`) und `buff`, beim On-Use `buffs` (Buff je Levelbereich `from`, der erste ab Level 1), `look` (Item für das Icon), `name_en/de` (Item), `spell_en/de` (Buff) |

**Kalibrierung:** Passiver Wert = Original-Erbstück-Brust x Verhältnis Schmuckstück zu Brust bei blauen Items (nur die
passiven Werte), wie beim Hals. Der Durchschnitt des Procs = passiver Wert x Median „Durchschnitt des Effekts / passiver
Wert“ echter Schmuckstücke (blau und episch ab Level 60, nur reine Wertebuffs). Durchschnitt = Höhe x Laufzeit, beim
Proc Laufzeit = Dauer / (interne Abklingzeit + `attack_interval` / Chance), beim On-Use Dauer / Abklingzeit. On-Use =
Proc x `use_factor`. Die Höhe im Spell folgt daraus, mindestens 1, ebenso der passive Wert. Alles in Punkten nach
`stat_costs`; Rüstung hat dort keinen Preis, der Generator misst ihn an echten On-Use-Schmuckstücken (Rüstung gegen
andere On-Use-Schmuckstücke mit gleichem Itemlevel, gleicher Dauer und Abklingzeit, Median; etwa 14 Rüstung je Punkt)
und zeigt die Rechnung im Bericht.

## slot_names_en, slot_names_de

Slot-Namen je Rüstungsklasse. Hals und Ringe haben ihre Namen in `jewelry_slots`.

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
