"""Deterministic mapping from supported vehicle systems to provisional resources (FR-08).

The model never chooses a resource; it only reports systems, and this table
(owned by the garage) decides. Resource names are illustrative for the PoC.
"""

from __future__ import annotations

from app.schemas import VehicleSystem

SYSTEM_RESOURCES: dict[VehicleSystem, str] = {
    VehicleSystem.BRAKES: "Brake-system technician (diagnostic bay)",
    VehicleSystem.STEERING_SUSPENSION: "Steering/suspension technician (alignment bay)",
    VehicleSystem.ENGINE: "Engine diagnostic technician (diagnostic bay)",
    VehicleSystem.COOLING: "Engine diagnostic technician (diagnostic bay)",
    VehicleSystem.ELECTRICAL: "Auto-electrician (electrical bay)",
    VehicleSystem.CLIMATE_CONTROL: "Air-conditioning technician (climate-control bay)",
    VehicleSystem.EXHAUST_EMISSIONS: "General technician (ramp bay)",
    VehicleSystem.TRANSMISSION_CLUTCH: "Transmission technician (ramp bay)",
    VehicleSystem.TYRES_WHEELS: "Tyre technician (tyre bay)",
    VehicleSystem.LIGHTING: "Auto-electrician (electrical bay)",
}

URGENT_RESOURCE = "Senior technician: urgent manual review before any booking"
CLARIFICATION_RESOURCE = "Service advisor: contact customer for clarification"

# Every resource staff may choose when editing a sheet.
RESOURCE_OPTIONS: tuple[str, ...] = tuple(dict.fromkeys([*SYSTEM_RESOURCES.values(), URGENT_RESOURCE, CLARIFICATION_RESOURCE]))

# Garage-defined STANDARD INITIAL ASSESSMENT slot per system, in minutes (D-020).
# This is the time a garage would book to assess the reported problem — not a
# prediction of repair time, which would need real job-outcome data. Values are
# illustrative placeholders for the PoC, not figures from a real garage.
ASSESSMENT_SLOT_MINUTES: dict[VehicleSystem, int] = {
    VehicleSystem.BRAKES: 60,
    VehicleSystem.STEERING_SUSPENSION: 60,
    VehicleSystem.ENGINE: 90,
    VehicleSystem.COOLING: 60,
    VehicleSystem.ELECTRICAL: 60,
    VehicleSystem.CLIMATE_CONTROL: 60,
    VehicleSystem.EXHAUST_EMISSIONS: 30,
    VehicleSystem.TRANSMISSION_CLUTCH: 90,
    VehicleSystem.TYRES_WHEELS: 30,
    VehicleSystem.LIGHTING: 30,
}
SLOT_OPTIONS: tuple[int, ...] = (30, 60, 90, 120)


def map_resources(systems: list[VehicleSystem]) -> list[str]:
    """Return unique provisional resources in the order systems were reported."""
    return list(dict.fromkeys(SYSTEM_RESOURCES[s] for s in systems))


def standard_slot_minutes(systems: list[VehicleSystem]) -> int | None:
    """Longest standard assessment slot among the reported systems (one visit covers all)."""
    return max((ASSESSMENT_SLOT_MINUTES[s] for s in systems), default=None)
