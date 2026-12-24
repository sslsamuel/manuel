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


def map_resources(systems: list[VehicleSystem]) -> list[str]:
    """Return unique provisional resources in the order systems were reported."""
    return list(dict.fromkeys(SYSTEM_RESOURCES[s] for s in systems))
