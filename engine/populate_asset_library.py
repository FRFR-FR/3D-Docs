"""Compatibility entry point for the human/animal/vehicle-only asset pipeline."""
from __future__ import annotations

import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
runpy.run_path(
    str(ROOT / "engine" / "populate_human_animal_vehicle_library.py"),
    run_name="__main__",
)
