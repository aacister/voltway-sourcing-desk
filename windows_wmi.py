"""Keeps Python from asking Windows' WMI service about the computer it runs on.

Python 3.12 makes this query from native code that can crash the whole process when WMI answers
slowly. Many libraries set it off through `platform`, which has another way to find the same facts.
"""

import sys
from importlib import import_module


def avoid_wmi() -> None:
    """Refuse the query from now on, so that `platform` falls back. Does nothing off Windows."""
    if sys.platform == "win32":
        vars(import_module("_wmi"))["exec_query"] = _refuse


def _refuse(query: str) -> str:
    """Take the place of the query."""
    raise OSError("WMI is not asked")
