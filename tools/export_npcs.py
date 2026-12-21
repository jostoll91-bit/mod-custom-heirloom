#!/usr/bin/env python3
"""Reads the positions of the quartermasters from the world database and writes them back into npcs.yaml.

For after `.npc move` in the game: the server saves the new position in `creature`, but the next release of the
module SQL would put the old one from npcs.yaml back. Without --yes only the differences are shown.
Afterwards: generate.py, tests, release.py.
"""

import argparse
import os

from generate import CORE
from heirloom.db import WorldDB
from heirloom.npcs import NPCS, POSITION_LINE, format_position, load_npcs

# Below this nobody would notice the difference in the game, and the database rounds floats
TOLERANCE = 0.05


def read_positions(db, npcs):
    """guid -> (map, [x, y, z, o]) of every spawn of the quartermaster, also those outside of npcs.yaml."""
    rows = db.query("SELECT guid, map, position_x, position_y, position_z, orientation FROM creature "
                    f"WHERE id = {npcs['quartermaster']['entry']}")
    return {int(row["guid"]): (int(row["map"]), [round(float(row[key]), 2) for key in (
        "position_x", "position_y", "position_z", "orientation")]) for row in rows}


def changes(npcs, positions):
    """(guid, old, new) of moved spawns, and messages about spawns that cannot be taken over."""
    moved, problems = [], []
    known = {spawn["guid"]: spawn for spawn in npcs["spawns"]}
    for guid, spawn in known.items():
        if guid not in positions:
            problems.append(f"guid {guid} ({spawn['place']}) fehlt in der Datenbank, bleibt wie in npcs.yaml")
            continue
        map_id, position = positions[guid]
        if map_id != spawn["map"]:
            problems.append(f"guid {guid} ({spawn['place']}) steht auf Map {map_id} statt {spawn['map']}, "
                            "bitte von Hand prüfen")
            continue
        if any(abs(a - b) > TOLERANCE for a, b in zip(position, spawn["position"])):
            moved.append((guid, spawn["position"], position))
    for guid in sorted(set(positions) - set(known)):
        problems.append(f"guid {guid} (Map {positions[guid][0]}) steht nicht in npcs.yaml, etwa nach .npc add: "
                        "von Hand mit einer freien guid aus guid_range eintragen")
    return moved, problems


def rewrite(text, moved):
    """Replaces the position line that follows the guid line of each moved spawn."""
    new = {guid: position for guid, _, position in moved}
    lines, guid = text.split("\n"), None
    for i, line in enumerate(lines):
        if line.startswith("  - guid: "):
            guid = int(line.split(":")[1])
        elif guid in new and POSITION_LINE.match(line):
            lines[i] = format_position(new.pop(guid))
    if new:
        raise SystemExit(f"npcs.yaml: keine position-Zeile für guid {sorted(new)}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yes", action="store_true", help="npcs.yaml schreiben (ohne nur den Unterschied zeigen)")
    parser.add_argument("--conf", default=os.path.join(CORE, "env/dist/etc/worldserver.conf"))
    arguments = parser.parse_args()

    npcs = load_npcs()
    with WorldDB(arguments.conf) as db:
        moved, problems = changes(npcs, read_positions(db, npcs))
    for message in problems:
        print(f"Hinweis: {message}")
    for guid, old, new in moved:
        print(f"guid {guid}: {old} -> {new}")
    if not moved:
        print("Keine verschobenen Quartiermeister.")
        return
    if not arguments.yes:
        print("\nNichts geschrieben. Mit --yes in npcs.yaml übernehmen.")
        return
    with open(NPCS, encoding="utf-8") as source:
        text = source.read()
    with open(NPCS, "w", encoding="utf-8", newline="\n") as target:
        target.write(rewrite(text, moved))
    print(f"\n{len(moved)} Positionen in {NPCS} übernommen. Weiter mit generate.py, Tests und release.py.")


if __name__ == "__main__":
    main()
