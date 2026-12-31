"""Reset deterministic backend data before the E2E server starts."""

import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
runpy.run_module("backend.main")["seed"](reset=True)
