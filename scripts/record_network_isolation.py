"""Record the network-isolation evidence, including a deliberate trigger."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "evidence" / "logs"
LOGS.mkdir(parents=True, exist_ok=True)
ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")

TRIGGER = [
    "import socket, http.client",
    "from tests.conftest import _blocked, _make_guard, _make_http_guard",
    "socket.socket.connect = _make_guard(socket.socket.connect)",
    "socket.socket.connect_ex = _make_guard(socket.socket.connect_ex)",
    "socket.create_connection = _blocked",
    "http.client.HTTPConnection.connect = _make_http_guard(http.client.HTTPConnection.connect)",
    "try:",
    "    socket.create_connection(('example.com', 80), timeout=1)",
    "    print('create_connection: NOT BLOCKED (unexpected)')",
    "except RuntimeError as exc:",
    "    print('create_connection: RuntimeError -> ' + str(exc))",
    "sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)",
    "try:",
    "    sock.connect(('example.com', 80))",
    "    print('socket.connect: NOT BLOCKED (unexpected)')",
    "except RuntimeError as exc:",
    "    print('socket.connect: RuntimeError -> ' + str(exc))",
    "finally:",
    "    sock.close()",
    "conn = http.client.HTTPConnection('example.com', 80, timeout=1)",
    "try:",
    "    conn.connect()",
    "    print('HTTPConnection.connect: NOT BLOCKED (unexpected)')",
    "except RuntimeError as exc:",
    "    print('HTTPConnection.connect: RuntimeError -> ' + str(exc))",
    "finally:",
    "    conn.close()",
]


def main() -> int:
    lines = []
    lines.append("# Network isolation evidence")
    lines.append("#")
    lines.append("# 1) the whole suite runs with every outbound socket call blocked by")
    lines.append("#    tests/conftest.py (socket.socket.connect, socket.socket.connect_ex,")
    lines.append("#    socket.create_connection, http.client.HTTPConnection.connect).")
    lines.append("# 2) a deliberate outbound attempt is refused with RuntimeError.")
    lines.append("")

    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=str(ROOT), env=ENV, capture_output=True, text=True, encoding="utf-8",
    )
    lines.append("$ python -m pytest -q -p no:cacheprovider")
    lines.append(proc.stdout.strip())
    lines.append("EXIT=" + str(proc.returncode))
    lines.append("")

    lines.append("# deliberate trigger: an outbound connection must be refused")
    with tempfile.TemporaryDirectory() as tmp:
        runner = Path(tmp) / "runner.py"
        prelude = (
            "import sys" + chr(10) +
            "sys.path.insert(0, r" + repr(str(ROOT)) + ")" + chr(10)
        )
        runner.write_text(prelude + chr(10).join(TRIGGER) + chr(10), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(runner)], cwd=str(ROOT), env=ENV,
            capture_output=True, text=True, encoding="utf-8",
        )
        lines.append("$ python <temporary trigger script, not kept in the repository>")
        lines.append(result.stdout.strip())
        if result.stderr.strip():
            lines.append("STDERR: " + result.stderr.strip())
        lines.append("EXIT=" + str(result.returncode))
    lines.append("")
    lines.append("# note: loopback (127.0.0.1) stays allowed, because the Windows asyncio")
    lines.append("# event loop builds a local socketpair through socket.connect().")

    text = chr(10).join(lines) + chr(10)
    (LOGS / "network-isolation.txt").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
