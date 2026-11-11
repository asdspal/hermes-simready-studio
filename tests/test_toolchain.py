"""Toolchain verification: versions the plan depends on."""

import sqlite3
import sys

import fastapi
from pxr import Usd


def test_required_versions():
    assert tuple(Usd.GetVersion()) >= (0, 26, 11), Usd.GetVersion()
    assert sqlite3.sqlite_version.startswith("3.51"), sqlite3.sqlite_version
    assert sys.version_info >= (3, 11), sys.version_info
    assert fastapi.__version__ == "0.133.1", fastapi.__version__
