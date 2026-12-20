"""Read-only access to the world database through the mysql client."""

import os
import re
import subprocess
import tempfile


class WorldDB:
    """Context manager. The password only ever lives in a 0600 option file that is deleted on exit."""

    def __init__(self, conf_path):
        with open(conf_path, encoding="utf-8") as conf:
            match = re.search(r'^WorldDatabaseInfo\s*=\s*"([^"]+)"', conf.read(), re.MULTILINE)
        if not match:
            raise SystemExit(f"WorldDatabaseInfo fehlt in {conf_path}")
        self._info = match.group(1).split(";")[:5]
        self._option_file = None

    def __enter__(self):
        host, port, user, password, _ = self._info

        def quote(value):
            return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'

        handle, self._option_file = tempfile.mkstemp(prefix="heirloom-", suffix=".cnf")  # created with mode 0600
        with os.fdopen(handle, "w", encoding="utf-8") as option_file:
            option_file.write(f"[client]\nhost={quote(host)}\nport={port}\nuser={quote(user)}\n"
                              f"password={quote(password)}\n")
        return self

    def __exit__(self, *_):
        os.unlink(self._option_file)

    def query(self, sql):
        """Returns a list of dicts, all values as strings."""
        # --defaults-extra-file has to be the first argument
        result = subprocess.run(
            ["mysql", f"--defaults-extra-file={self._option_file}", "--batch", "--default-character-set=utf8mb4",
             self._info[4], "-e", "SET SESSION TRANSACTION READ ONLY; " + sql],
            capture_output=True, encoding="utf-8")
        if result.returncode:
            raise SystemExit(f"Datenbankabfrage fehlgeschlagen: {result.stderr.strip()}")
        lines = result.stdout.splitlines()
        if not lines:
            return []
        header = lines[0].split("\t")
        return [dict(zip(header, line.split("\t"))) for line in lines[1:]]
