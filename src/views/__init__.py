"""Modular dashboard view renderers for Air Sensor Control System."""

from src.views.calibration import render_screen_calibration
from src.views.decision import render_screen_decision
from src.views.faults import render_screen_fault_diagnosis
from src.views.overview import render_screen_overview
from src.views.stress_lab import render_screen_stress_lab

__all__ = [
    "render_screen_calibration",
    "render_screen_decision",
    "render_screen_fault_diagnosis",
    "render_screen_overview",
    "render_screen_stress_lab",
]
