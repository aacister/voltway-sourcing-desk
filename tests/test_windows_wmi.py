"""Tests that no program of ours can hit the crash in Python's query to Windows' WMI."""

import subprocess
import sys

import pytest

ASK = "import {program}, platform; platform.uname(); import _wmi; _wmi.exec_query('SELECT')"


@pytest.mark.skipif(sys.platform != "win32", reason="Only Windows has WMI")
@pytest.mark.parametrize("program", ["agents", "backend", "supplier_sim"])
def test_wmi_is_never_asked(program: str) -> None:
    ask = [sys.executable, "-c", ASK.format(program=program)]
    done = subprocess.run(ask, capture_output=True, text=True, check=False)
    assert "OSError: WMI is not asked" in done.stderr
