"""The module must not run statements on a connection that the core has not prepared them for.

The core prepares each statement for the asynchronous connection, the synchronous one or both. Using the wrong one
does not fail at compile time, it crashes the server (ASSERT in MySQLConnection::Execute).
"""

import os
import re
from functools import cache

import pytest
from common import generate

SOURCE = os.path.join(generate.MODULE, "src")
DEFINITIONS = os.path.join(generate.CORE, "src/server/database/Database/Implementation")
DATABASE = r"\b(?:World|Character|Login)Database\s*\.\s*"
# How a statement is run -> flag that has to be among those of its definition
SYNCHRONOUS = ("Query", "DirectExecute")
ASYNCHRONOUS = ("Execute", "AsyncQuery", "Append", "ExecuteOrAppend", "SetPreparedQuery")
HARMLESS = {"BeginTransaction", "CommitTransaction", "AsyncCommitTransaction", "GetPreparedStatement"}


@cache
def statement_flags():
    flags = {}
    for name in ("CharacterDatabase.cpp", "WorldDatabase.cpp", "LoginDatabase.cpp"):
        with open(os.path.join(DEFINITIONS, name), encoding="utf-8") as code:
            for statement, flag in re.findall(r"PrepareStatement\(\s*(\w+)\s*,.*?,\s*CONNECTION_(\w+)\s*\)\s*;",
                                              code.read(), re.S):
                flags[statement] = {"ASYNC", "SYNCH"} if flag == "BOTH" else {flag}
    return flags


def without_comments(code):
    """Keeps strings, they may contain // or /*."""
    return re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', lambda match: match.group(1) or "", code, flags=re.S)


def find_problems(code):
    code, flags, problems = without_comments(code), statement_flags(), []

    for call in re.finditer(DATABASE + r"(\w+)\s*\(\s*([^\s,);]*)", code):
        method, argument = call.groups()
        if method == "DirectCommitTransaction":
            problems.append("DirectCommitTransaction: the save functions of the core add asynchronous statements")
        elif method not in HARMLESS and method not in (*SYNCHRONOUS, *ASYNCHRONOUS):
            problems.append(f"{method}: unknown database call")

    # Every prepared statement: assigned to a variable or passed on directly
    used_names = set()
    for match in re.finditer(r"(?:(\w+)\s*=\s*)?" + DATABASE + r"GetPreparedStatement\(\s*(\w+)\s*\)", code):
        variable, statement = match.groups()
        if statement not in flags:
            problems.append(f"{statement}: not defined in the core")
            continue
        if variable:
            used_names.add(variable)
            rest = code[match.end():]
            end = re.search(rf"\b{variable}\s*=[^=]", rest)
            calls = re.findall(rf"\b(\w+)\s*\(\s*(?:[^();]*,\s*)?{variable}\s*\)", rest[:end.start() if end else None])
        else:
            calls = re.findall(r"(\w+)\s*\(\s*(?:[^();]*,\s*)?$", code[:match.start()])
        if not calls:
            problems.append(f"{statement}: no use found")
        for method in calls:
            needed = "SYNCH" if method in SYNCHRONOUS else "ASYNC" if method in ASYNCHRONOUS else None
            if needed not in flags[statement]:
                problems.append(f"{statement}: {method} needs {needed}, prepared for {sorted(flags[statement])}")

    # Any other argument has to be plain SQL, which needs no preparation
    for method, argument in re.findall(DATABASE + r"(Query|DirectExecute|Execute|AsyncQuery)\s*\(\s*([^\s,);]*)", code):
        if not (argument.startswith('"') or argument in used_names or re.match(DATABASE, argument)):
            problems.append(f"{method}({argument}): neither plain SQL nor a known prepared statement")
    return problems


def module_files():
    for name in sorted(os.listdir(SOURCE)):
        with open(os.path.join(SOURCE, name), encoding="utf-8") as code:
            yield name, code.read()


def test_definitions_are_found():
    flags = statement_flags()
    assert len(flags) > 500
    # What Item::SaveToDB uses. This is why the module may only queue its transactions.
    for statement in ("CHAR_REP_ITEM_INSTANCE", "CHAR_UPD_ITEM_INSTANCE", "CHAR_DEL_ITEM_INSTANCE"):
        assert flags[statement] == {"ASYNC"}


def test_module_uses_the_right_connection():
    assert {name: find_problems(code) for name, code in module_files() if find_problems(code)} == {}


def test_database_is_only_used_in_heirloom_core():
    users = {name for name, code in module_files() if re.search(DATABASE, without_comments(code))}
    assert users == {"HeirloomCore.cpp"}


STATEMENT = "auto* stmt = CharacterDatabase.GetPreparedStatement({});\n"


@pytest.mark.parametrize("code", [
    # The crash of 2026-12-20
    "auto trans = CharacterDatabase.BeginTransaction(); item->SaveToDB(trans); "
    "CharacterDatabase.DirectCommitTransaction(trans);",
    STATEMENT.format("CHAR_DEL_ITEM_INSTANCE") + "CharacterDatabase.DirectExecute(stmt);",
    STATEMENT.format("CHAR_DEL_ITEM_INSTANCE") + "stmt->SetData(0, guid);\nCharacterDatabase.Query(stmt);",
    STATEMENT.format("CHAR_SEL_ITEM_REFUNDS") + "trans->Append(stmt);",
    STATEMENT.format("CHAR_NO_SUCH_STATEMENT") + "CharacterDatabase.Query(stmt);",
    "CharacterDatabase.DirectExecute(CharacterDatabase.GetPreparedStatement(CHAR_DEL_ITEM_INSTANCE));",
    "CharacterDatabase.Query(unknown);",
])
def test_wrong_connection_is_found(code):
    assert find_problems(code)


@pytest.mark.parametrize("code", [
    'CharacterDatabase.Query("SELECT 1 FROM `item_instance` WHERE `guid` = {}", guid);',
    STATEMENT.format("CHAR_SEL_ITEM_REFUNDS") + "CharacterDatabase.Query(stmt);",
    STATEMENT.format("CHAR_DEL_ITEM_INSTANCE") + "trans->Append(stmt);\nCharacterDatabase.CommitTransaction(trans);",
    "// CharacterDatabase.DirectCommitTransaction(trans);",
])
def test_right_connection_is_accepted(code):
    assert not find_problems(code)


def test_commands_get_their_character_through_the_console_check():
    code = without_comments(dict(module_files())["HeirloomScripts.cpp"])
    assert code.count("GetPlayer()") == 1
    assert re.search(r"IsConsole\(\) \? nullptr : handler->GetPlayer\(\)", code)
