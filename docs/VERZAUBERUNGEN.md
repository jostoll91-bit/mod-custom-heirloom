# Verzauberungen mit BaseLevel 0 (Phase B)

Quelle: `Spell.dbc` (enUS/deDE), Effekt 53 (ENCHANT_ITEM), `BaseLevel` 0, nur Zauber des Berufs Verzaubern
(`SkillLineAbility`, Fertigkeit 333). Texte aus `SpellItemEnchantment.dbc`, Rollen aus `item_template`
(Klasse 0, Unterklasse 6, `spellid_1` = Zauber).

Ergebnis: 136 Verzauberungen für die geplanten Slots, jede mit genau einer Rolle. Alle Rollen haben
`RequiredLevel` 0, alle Zauber `MaxLevel` 0. Vier weitere für Ringe fehlen, weil Ringe nicht geplant sind.

Spalte *Auswahl*: Rolle steht in `tools/enchants.yaml` und beim Erbstück-Quartiermeister (Stand 2026-12-21,
50 Rollen; Regeln im Kopf von `tools/enchants.yaml`). Nach dem Playtest entfernt: Armschienen +1 Beweglichkeit und
+5 Gesundheit, Brust Absorption (25), Schild +30 Rüstung, Waffe +7 Frostzauberschaden.

Spalte *ab Lvl*: Stufe, ab der der Charakter die Verzauberung nutzt (`SpellItemEnchantment.MinLevel`), sonst leer.

## Umhang (18)

| Auswahl | Wirkung (en) | Wirkung (de) | Zauber | Rolle | Rolle Lvl | ab Lvl |
|---|---|---|---|---|---|---|
| **ja** | 2% Reduced Threat | 2% verringerte Bedrohung | 25084 | 38894 | 0 |  |
|  | +1 Agility | +1 Beweglichkeit | 13419 | 38789 | 0 |  |
| **ja** | +3 Agility | +3 Beweglichkeit | 13882 | 38835 | 0 |  |
|  | +1 All Resistances | +1 alle Widerstandsarten | 7454 | 38770 | 0 |  |
|  | +3 All Resistances | +3 alle Widerstandsarten | 13794 | 38826 | 0 |  |
| **ja** | +5 All Resistances | +5 alle Widerstandsarten | 20014 | 38858 | 0 |  |
|  | +10 Armor | +10 Rüstung | 7771 | 38775 | 0 |  |
|  | +20 Armor | +20 Rüstung | 13421 | 38790 | 0 |  |
|  | +30 Armor | +30 Rüstung | 13635 | 38806 | 0 |  |
|  | +50 Armor | +50 Rüstung | 13746 | 38825 | 0 |  |
| **ja** | +70 Armor | +70 Rüstung | 20015 | 38859 | 0 |  |
| **ja** | +12 Dodge Rating | +12 Ausweichwertung | 25086 | 38895 | 0 |  |
|  | +5 Fire Resistance | +5 Feuerwiderstand | 7861 | 38784 | 0 |  |
|  | +7 Fire Resistance | +7 Feuerwiderstand | 13657 | 38815 | 0 |  |
|  | +15 Fire Resistance | +15 Feuerwiderstand | 25081 | 38891 | 0 |  |
| **ja** | Increased Stealth | Verstohlenheit erhöht | 25083 | 38893 | 0 |  |
|  | +15 Nature Resistance | +15 Naturwiderstand | 25082 | 38892 | 0 |  |
|  | +10 Shadow Resistance | +10 Schattenwiderstand | 13522 | 38795 | 0 |  |

## Brust (18)

| Auswahl | Wirkung (en) | Wirkung (de) | Zauber | Rolle | Rolle Lvl | ab Lvl |
|---|---|---|---|---|---|---|
|  | Absorption (10) | Absorption (10) | 7426 | 38767 | 0 |  |
|  | Absorption (25) | Absorption (25) | 13538 | 38798 | 0 |  |
|  | +1 All Stats | +1 alle Werte | 13626 | 38804 | 0 |  |
|  | +2 All Stats | +2 alle Werte | 13700 | 38824 | 0 |  |
|  | +3 All Stats | +3 alle Werte | 13941 | 38847 | 0 |  |
| **ja** | +4 All Stats | +4 alle Werte | 20025 | 38865 | 0 |  |
|  | +5 Health | +5 Gesundheit | 7420 | 38766 | 0 |  |
|  | +15 Health | +15 Gesundheit | 7748 | 38773 | 0 |  |
|  | +25 Health | +25 Gesundheit | 7857 | 38782 | 0 |  |
|  | +35 Health | +35 Gesundheit | 13640 | 38808 | 0 |  |
|  | +50 Health | +50 Gesundheit | 13858 | 38833 | 0 |  |
| **ja** | +100 Health | +100 Gesundheit | 20026 | 38866 | 0 |  |
|  | +5 Mana | +5 Mana | 7443 | 38769 | 0 |  |
|  | +20 Mana | +20 Mana | 7776 | 38776 | 0 |  |
|  | +30 Mana | +30 Mana | 13607 | 38799 | 0 |  |
|  | +50 Mana | +50 Mana | 13663 | 38818 | 0 |  |
|  | +65 Mana | +65 Mana | 13917 | 38841 | 0 |  |
| **ja** | +100 Mana | +100 Mana | 20028 | 38867 | 0 |  |

## Armschienen (25)

| Auswahl | Wirkung (en) | Wirkung (de) | Zauber | Rolle | Rolle Lvl | ab Lvl |
|---|---|---|---|---|---|---|
|  | +1 Agility | +1 Beweglichkeit | 7779 | 38777 | 0 |  |
|  | +2 Defense Rating | +2 Verteidigungswertung | 7428 | 38768 | 0 |  |
|  | +3 Defense Rating | +3 Verteidigungswertung | 13646 | 38811 | 0 |  |
| **ja** | +5 Defense Rating | +5 Verteidigungswertung | 13931 | 38842 | 0 |  |
|  | +5 Health | +5 Gesundheit | 7418 | 38679 | 0 |  |
|  | +3 Intellect | +3 Intelligenz | 13622 | 38803 | 0 |  |
|  | +5 Intellect | +5 Intelligenz | 13822 | 38829 | 0 |  |
| **ja** | +7 Intellect | +7 Intelligenz | 20008 | 38852 | 0 |  |
| **ja** | Mana Regen 5 per 5 sec. | Alle 5 Sek. 5 Mana | 23801 | 38881 | 0 |  |
| **ja** | +15 Spell Power | +15 Zaubermacht | 23802 | 38882 | 0 |  |
|  | +1 Spirit | +1 Willenskraft | 7766 | 38774 | 0 |  |
|  | +3 Spirit | +3 Willenskraft | 7859 | 38783 | 0 |  |
|  | +5 Spirit | +5 Willenskraft | 13642 | 38809 | 0 |  |
|  | +7 Spirit | +7 Willenskraft | 13846 | 38832 | 0 |  |
| **ja** | +9 Spirit | +9 Willenskraft | 20009 | 38853 | 0 |  |
|  | +1 Stamina | +1 Ausdauer | 7457 | 38771 | 0 |  |
|  | +3 Stamina | +3 Ausdauer | 13501 | 38793 | 0 |  |
|  | +5 Stamina | +5 Ausdauer | 13648 | 38812 | 0 |  |
|  | +7 Stamina | +7 Ausdauer | 13945 | 38849 | 0 |  |
| **ja** | +9 Stamina | +9 Ausdauer | 20011 | 38855 | 0 |  |
|  | +1 Strength | +1 Stärke | 7782 | 38778 | 0 |  |
|  | +3 Strength | +3 Stärke | 13536 | 38797 | 0 |  |
|  | +5 Strength | +5 Stärke | 13661 | 38817 | 0 |  |
|  | +7 Strength | +7 Stärke | 13939 | 38846 | 0 |  |
| **ja** | +9 Strength | +9 Stärke | 20010 | 38854 | 0 |  |

## Handschuhe (19)

| Auswahl | Wirkung (en) | Wirkung (de) | Zauber | Rolle | Rolle Lvl | ab Lvl |
|---|---|---|---|---|---|---|
|  | +2% Mount Speed | +2% Reittiertempo | 13947 | 38850 | 0 |  |
| **ja** | +2% Threat | +2% Bedrohung | 25072 | 38885 | 0 |  |
|  | +5 Agility | +5 Beweglichkeit | 13815 | 38827 | 0 |  |
|  | +7 Agility | +7 Beweglichkeit | 20012 | 38856 | 0 |  |
| **ja** | +15 Agility | +15 Beweglichkeit | 25080 | 38890 | 0 |  |
| **ja** | +20 Fire Spell Power | +20 Feuerzaubermacht | 25078 | 38888 | 0 |  |
|  | +2 Fishing | +2 Angeln | 13620 | 38802 | 0 |  |
|  | +5 Fishing | +5 Angeln | 71692 | 50816 | 0 |  |
| **ja** | +20 Frost Spell Power | +20 Frostzaubermacht | 25074 | 38887 | 0 |  |
| **ja** | +10 Haste Rating | +10 Tempowertung | 13948 | 38851 | 0 |  |
|  | +2 Herbalism | +2 Kräuterkunde | 13617 | 38801 | 0 |  |
|  | +5 Herbalism | +5 Kräuterkunde | 13868 | 38834 | 0 |  |
|  | +2 Mining | +2 Bergbau | 13612 | 38800 | 0 |  |
|  | +5 Mining | +5 Bergbau | 13841 | 38831 | 0 |  |
| **ja** | +20 Shadow Spell Power | +20 Schattenzaubermacht | 25073 | 38886 | 0 |  |
|  | +5 Skinning | +5 Kürschnerei | 13698 | 38823 | 0 |  |
| **ja** | +16 Spell Power | +16 Zaubermacht | 25079 | 38889 | 0 |  |
|  | +5 Strength | +5 Stärke | 13887 | 38836 | 0 |  |
| **ja** | +7 Strength | +7 Stärke | 20013 | 38857 | 0 |  |

## Stiefel (12)

| Auswahl | Wirkung (en) | Wirkung (de) | Zauber | Rolle | Rolle Lvl | ab Lvl |
|---|---|---|---|---|---|---|
|  | +1 Agility | +1 Beweglichkeit | 7867 | 38786 | 0 |  |
|  | +3 Agility | +3 Beweglichkeit | 13637 | 38807 | 0 |  |
|  | +5 Agility | +5 Beweglichkeit | 13935 | 38844 | 0 |  |
| **ja** | +7 Agility | +7 Beweglichkeit | 20023 | 38863 | 0 |  |
| **ja** | +5 Hit Rating | +5 Trefferwertung | 63746 | 45628 | 0 |  |
| **ja** | Minor Speed Increase | Schwache Temposteigerung | 13890 | 38837 | 0 |  |
|  | +3 Spirit | +3 Willenskraft | 13687 | 38819 | 0 |  |
| **ja** | +5 Spirit | +5 Willenskraft | 20024 | 38864 | 0 |  |
|  | +1 Stamina | +1 Ausdauer | 7863 | 38785 | 0 |  |
|  | +3 Stamina | +3 Ausdauer | 13644 | 38810 | 0 |  |
|  | +5 Stamina | +5 Ausdauer | 13836 | 38830 | 0 |  |
| **ja** | +7 Stamina | +7 Ausdauer | 20020 | 38862 | 0 |  |

## Schild (11)

| Auswahl | Wirkung (en) | Wirkung (de) | Zauber | Rolle | Rolle Lvl | ab Lvl |
|---|---|---|---|---|---|---|
|  | +30 Armor | +30 Rüstung | 13464 | 38791 | 0 |  |
|  | +8 Frost Resistance | +8 Frostwiderstand | 13933 | 38843 | 0 |  |
| **ja** | +4 Mana and Health every 5 sec | Alle 5 Sek. 4 Gesundheit und Mana | 20016 | 38860 | 0 |  |
| **ja** | +10 Shield Block Rating | +10 Blockwertung | 13689 | 38820 | 0 |  |
|  | +3 Spirit | +3 Willenskraft | 13485 | 38792 | 0 |  |
|  | +5 Spirit | +5 Willenskraft | 13659 | 38816 | 0 |  |
| **ja** | +7 Spirit | +7 Willenskraft | 13905 | 38839 | 0 |  |
|  | +1 Stamina | +1 Ausdauer | 13378 | 38787 | 0 |  |
|  | +3 Stamina | +3 Ausdauer | 13631 | 38805 | 0 |  |
|  | +5 Stamina | +5 Ausdauer | 13817 | 38828 | 0 |  |
| **ja** | +7 Stamina | +7 Ausdauer | 20017 | 38861 | 0 |  |

## Waffe (Einhand und Zweihand) (23)

| Auswahl | Wirkung (en) | Wirkung (de) | Zauber | Rolle | Rolle Lvl | ab Lvl |
|---|---|---|---|---|---|---|
| **ja** | +15 Agility | +15 Beweglichkeit | 23800 | 38880 | 0 |  |
|  | +2 Beastslaying | +2 Wildtiertötung | 7786 | 38779 | 0 |  |
|  | +6 Beastslaying | +6 Wildtiertötung | 13653 | 38813 | 0 |  |
| **ja** | Blade Ward | Klingenbarrikade | 64441 | 46026 | 0 | 75 |
| **ja** | Blood Draining | Blutsauger | 64579 | 46098 | 0 | 75 |
| **ja** | Crusader | Kreuzfahrer | 20034 | 38873 | 0 |  |
|  | Demonslaying | Dämonentöten | 13915 | 38840 | 0 |  |
|  | +6 Elemental Slayer | +6 Elementartöter | 13655 | 38814 | 0 |  |
| **ja** | Fiery Weapon | Feurige Waffe | 13898 | 38838 | 0 |  |
|  | +7 Frost Spell Damage | +7 Frostzauberschaden | 21931 | 38876 | 0 |  |
| **ja** | Icy Weapon | Eisige Waffe | 20029 | 38868 | 0 |  |
| **ja** | +22 Intellect | +22 Intelligenz | 23804 | 38884 | 0 |  |
| **ja** | Lifestealing | Lebensdiebstahl | 20032 | 38871 | 0 |  |
|  | +29 Spell Power | +29 Zaubermacht | 22750 | 38878 | 0 |  |
| **ja** | +30 Spell Power | +30 Zaubermacht | 22749 | 38877 | 0 |  |
| **ja** | +20 Spirit | +20 Willenskraft | 23803 | 38883 | 0 |  |
| **ja** | +15 Strength | +15 Stärke | 23799 | 38879 | 0 |  |
| **ja** | Unholy Weapon | Unheilige Waffe | 20033 | 38872 | 0 |  |
|  | +1  Weapon Damage | +1 Waffenschaden | 7788 | 38780 | 0 |  |
|  | +2 Weapon Damage | +2 Waffenschaden | 13503 | 38794 | 0 |  |
|  | +3 Weapon Damage | +3 Waffenschaden | 13693 | 38821 | 0 |  |
|  | +4 Weapon Damage | +4 Waffenschaden | 13943 | 38848 | 0 |  |
| **ja** | +5 Weapon Damage | +5 Waffenschaden | 20031 | 38870 | 0 |  |

## Nur Zweihand (10)

| Auswahl | Wirkung (en) | Wirkung (de) | Zauber | Rolle | Rolle Lvl | ab Lvl |
|---|---|---|---|---|---|---|
| **ja** | +25 Agility | +25 Beweglichkeit | 27837 | 38896 | 0 |  |
|  | +3 Intellect | +3 Intelligenz | 7793 | 38781 | 0 |  |
| **ja** | +9 Intellect | +9 Intelligenz | 20036 | 38875 | 0 |  |
|  | +3 Spirit | +3 Willenskraft | 13380 | 38788 | 0 |  |
| **ja** | +9 Spirit | +9 Willenskraft | 20035 | 38874 | 0 |  |
|  | +2 Weapon Damage | +2 Waffenschaden | 7745 | 38772 | 0 |  |
|  | +3 Weapon Damage | +3 Waffenschaden | 13529 | 38796 | 0 |  |
|  | +5 Weapon Damage | +5 Waffenschaden | 13695 | 38822 | 0 |  |
|  | +7 Weapon Damage | +7 Waffenschaden | 13937 | 38845 | 0 |  |
| **ja** | +9 Weapon Damage | +9 Waffenschaden | 20030 | 38869 | 0 |  |
