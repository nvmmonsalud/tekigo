"""Shared test setup: repo root on sys.path and a no-network guard (tests must pass offline)."""
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class _NoNetwork(socket.socket):
    def connect(self, *a, **k):
        raise OSError("network disabled in oracle tests")

    def connect_ex(self, *a, **k):
        raise OSError("network disabled in oracle tests")


socket.socket = _NoNetwork
socket.create_connection = lambda *a, **k: (_ for _ in ()).throw(OSError("network disabled in oracle tests"))
