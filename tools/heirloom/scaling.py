"""Values of the original heirlooms at a given level, calculated like Player::_ApplyItemBonuses."""

import os
import struct
from collections import namedtuple

from .calibrate import ARMOR_SUBCLASS, STAT_NAME

Heirloom = namedtuple("Heirloom", "entry name slot subclass distribution mask")

# Bit of item_template.ScalingStatValue -> column of ScalingStatValues.dbc
MULTIPLIER_COLUMN = {0x1: 2, 0x2: 3, 0x4: 4, 0x8: 17, 0x10: 5, 0x40000: 18}
ARMOR_COLUMN = {0x20: 6, 0x40: 7, 0x80: 8, 0x100: 9, 0x80000: 19, 0x100000: 20, 0x200000: 21, 0x400000: 22,
                0x800000: 23}
ROBE, CHEST = 20, 5
RESILIENCE = 35


def _read(path, fields):
    with open(path, "rb") as dbc:
        data = dbc.read()
    magic, records, columns, size, _ = struct.unpack_from("<4s4I", data)
    if magic != b"WDBC" or columns != fields:
        raise SystemExit(f"{path}: unerwartetes Format")
    return [struct.unpack_from(f"<{fields}i", data, 20 + i * size) for i in range(records)]


class OriginalHeirlooms:
    def __init__(self, db, dbc_dir, slots):
        self._distributions = {row[0]: row for row in _read(os.path.join(dbc_dir, "ScalingStatDistribution.dbc"), 22)}
        self._values = {row[1]: row for row in _read(os.path.join(dbc_dir, "ScalingStatValues.dbc"), 24)}
        types = {definition["inventory_type"]: slot for slot, definition in slots.items()}
        types[ROBE] = types.get(CHEST)
        rows = db.query("SELECT entry, name, subclass, InventoryType, ScalingStatDistribution, ScalingStatValue "
                        "FROM item_template "
                        "WHERE Quality = 7 AND class = 4 AND subclass BETWEEN 1 AND 4 AND ScalingStatDistribution > 0 "
                        "AND ScalingStatValue > 0 AND entry < 900000 ORDER BY entry")
        self.items = []
        for row in rows:
            slot = types.get(int(row["InventoryType"]))
            if slot:
                self.items.append(Heirloom(int(row["entry"]), row["name"], slot, int(row["subclass"]),
                                           self._distributions[int(row["ScalingStatDistribution"])],
                                           int(row["ScalingStatValue"])))

    def matching(self, kind, stat_type):
        """All heirlooms of an armor class that carry the given stat."""
        return [item for item in self.items
                if item.subclass == ARMOR_SUBCLASS[kind] and stat_type in item.distribution[1:11]]

    def for_slot(self, slot, kind, stat_type):
        """Prefers the given stat, then items without resilience (the others are PvP variants)."""
        fitting = [item for item in self.items if item.slot == slot and item.subclass == ARMOR_SUBCLASS[kind]]
        return min(fitting, key=lambda item: (stat_type not in item.distribution[1:11],
                                              RESILIENCE in item.distribution[1:11], item.entry), default=None)

    def at(self, item, level):
        row = self._values[min(level, item.distribution[21])]

        def column(columns):
            return next((row[index] for bit, index in columns.items() if item.mask & bit), 0)

        stats = {}
        for stat, modifier in zip(item.distribution[1:11], item.distribution[11:21]):
            value = column(MULTIPLIER_COLUMN) * modifier // 10000 if stat >= 0 else 0
            if value:
                stats[STAT_NAME.get(stat, "resilience" if stat == RESILIENCE else str(stat))] = value
        return column(ARMOR_COLUMN), stats
