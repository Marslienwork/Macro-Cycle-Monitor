import os

os.environ["PYTHONUTF8"] = "1"

import socket
import sys

import pytest

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


@pytest.fixture(autouse=True)
def _block_network(monkeypatch):
    """Tests must never touch the network (CLAUDE.md data rule 6)."""

    def guard(*args, **kwargs):
        raise RuntimeError("network access is blocked in tests")

    monkeypatch.setattr(socket.socket, "connect", guard)
    monkeypatch.setattr(socket, "create_connection", guard)
