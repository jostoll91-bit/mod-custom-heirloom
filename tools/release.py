#!/usr/bin/env python3
"""Shows how the generated SQL differs from the released SQL and releases it with --yes.

The worldserver imports everything in data/sql/db-world at its next start, so only this script may write there.
"""

import argparse
import difflib
import os
import re
import shutil

TOOLS = os.path.dirname(os.path.abspath(__file__))
SQL_NAME = "mod_custom_heirloom_items.sql"
GENERATED = os.path.join(TOOLS, "output", SQL_NAME)
RELEASED = os.path.join(os.path.dirname(TOOLS), "data/sql/db-world", SQL_NAME)

INSERT = re.compile(r"^INSERT INTO `(\w+)` \((.+)\) VALUES$")
VALUE = re.compile(r"'(?:[^'\\]|''|\\.)*'|[^,\s()]+")


def parse(text):
    """(table, id) -> {column: value}, and all lines that are not rows."""
    rows, other = {}, []
    table = columns = None
    for line in text.splitlines():
        match = INSERT.match(line)
        if match:
            table, columns = match.group(1), re.findall(r"`(\w+)`", match.group(2))
        if not table or not line.startswith("("):
            other.append(line)
            continue
        values = VALUE.findall(line.rstrip(",;")[1:-1])
        if len(values) != len(columns) or (table, values[0]) in rows:
            raise SystemExit(f"Zeile nicht lesbar: {line[:80]}")
        rows[table, values[0]] = dict(zip(columns, values))
        if line.endswith(";"):
            table = None
    return rows, other


def show_diff(old_text, new_text):
    old, old_other = parse(old_text)
    new, new_other = parse(new_text)
    for line in difflib.unified_diff(old_other, new_other, "freigegeben", "generiert", lineterm="", n=0):
        print(line)

    removed = [key for key in old if key not in new]
    added = [key for key in new if key not in old]
    changed = [key for key in new if key in old and new[key] != old[key]]
    for sign, keys in (("-", removed), ("+", added)):
        for table, entry in keys:
            row = (old if sign == "-" else new)[table, entry]
            print(f"{sign} {table} {entry}: " + ", ".join(
                f"{column} {value}" for column, value in row.items() if value not in ("0", "''")))
    for key in changed:
        columns = dict.fromkeys([*old[key], *new[key]])
        print(f"~ {key[0]} {key[1]}: " + ", ".join(
            f"{column} {old[key].get(column, '(fehlt)')} -> {new[key].get(column, '(fehlt)')}"
            for column in columns if old[key].get(column) != new[key].get(column)))

    print(f"\nZeilen: {len(changed)} geändert, {len(added)} neu, {len(removed)} entfernt")
    if any(table == "item_template" for table, _ in removed):
        print("ACHTUNG: Items fallen weg. Der Server löscht sie beim Login aus den Inventaren.")
    patched = sorted({table for table, _ in [*removed, *added, *changed] if table in ("item_dbc", "spell_dbc")})
    if patched:
        print(f"Neuer Client-Patch nötig: {' und '.join(patched)} ändern sich, die MPQs liegen in tools/output/.")
    else:
        print("Kein neuer Client-Patch nötig.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yes", action="store_true", help="freigeben (ohne diese Option nur den Diff zeigen)")
    arguments = parser.parse_args()

    if not os.path.exists(GENERATED):
        raise SystemExit(f"{GENERATED} fehlt, zuerst tools/generate.py ausführen")
    with open(GENERATED, encoding="utf-8") as source:
        new = source.read()
    old = ""
    if os.path.exists(RELEASED):
        with open(RELEASED, encoding="utf-8") as source:
            old = source.read()
    if new == old:
        print("Kein Unterschied zum freigegebenen Stand.")
        return

    show_diff(old, new)
    if not arguments.yes:
        print("\nNichts freigegeben. Mit --yes freigeben.")
        return
    shutil.copyfile(GENERATED, RELEASED)
    print(f"\nFreigegeben: {RELEASED}\nDer Worldserver spielt die Datei beim nächsten Start ein.")


if __name__ == "__main__":
    main()
