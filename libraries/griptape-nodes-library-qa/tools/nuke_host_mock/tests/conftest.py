"""Lets the tests import the mock as a plain module, the way it runs: python mock_host_engine.py."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
