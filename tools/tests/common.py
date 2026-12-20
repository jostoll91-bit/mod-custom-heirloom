"""Shared by all tests: paths, DBC access and one calculation of all sets per test run."""

import os
import struct
import sys
from argparse import Namespace
from functools import cache

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)

import generate  # noqa: E402

DBC = "/root/client-enUS/DBFilesClient"
DBC_DE = "/root/client-enUS/DBFilesClient-deDE"
ARGUMENTS = Namespace(conf=os.path.join(generate.CORE, "env/dist/etc/worldserver.conf"), base_dbc=f"{DBC}/Item.dbc")


def read_dbc(name, directory=DBC):
    with open(os.path.join(directory, name), "rb") as dbc:
        data = dbc.read()
    _, records, fields, size, _ = struct.unpack_from("<4s4I", data)
    return [struct.unpack_from(f"<{fields}I", data, 20 + i * size) for i in range(records)]


@cache
def calculated():
    """Config and the result of generate.calculate for every set. Tests must not change it."""
    config = generate.load_config()
    return config, generate.calculate(config, list(config["sets"]), ARGUMENTS)


def all_items(sets, weapons):
    return [item for items in sets.values() for item in items] + [
        item for items, _ in weapons.values() for item in items]
