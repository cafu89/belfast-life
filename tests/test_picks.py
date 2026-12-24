"""Runs the shortlist's JavaScript tests, so one `pytest` covers the app's rules too."""
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(not shutil.which("node"), reason="Node is not installed")
def test_shortlist_rules():
    r = subprocess.run(["node", "--test", str(Path(__file__).with_name("picks.test.mjs"))], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
