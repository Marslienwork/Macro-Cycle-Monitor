"""Smoke test: the package and its subpackages import cleanly (no network)."""


def test_package_imports():
    import macro_cycle
    import macro_cycle.fetchers  # noqa: F401

    assert isinstance(macro_cycle.__version__, str)


def test_utf8_mode_env_set():
    import os

    assert os.environ.get("PYTHONUTF8") == "1"
