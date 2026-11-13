"""Illustrative, catalog-backed assessment of placed city infrastructure."""

import math
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from fastapi import HTTPException

from backend.models.building import Building
from backend.utils.catalog import (
    INFRASTRUCTURE_SERVICE_ROLES as SERVICE_ROLES,
    INFRASTRUCTURE_SYSTEMS as SYSTEMS,
)
METRICS = frozenset({"wellbeing", "wealth", "happiness"})
CONSEQUENCES = {
    "water": "Residents may lack clean water, increasing health risks.",
    "food": "Residents may lack reliable access to food.",
    "energy": "Power shortages may disrupt households and economic activity.",
    "wastewater": "Untreated wastewater may increase health and environmental risks.",
    "waste": "Unmanaged waste may increase health and environmental risks.",
    "housing": "Households may experience overcrowding or lack housing.",
    "healthcare": "Residents may face delays in obtaining medical care.",
    "emergency_response": "Emergency response may be delayed or overwhelmed.",
    "transportation": "Residents may have limited access to transport.",
    "education": "Residents may have limited access to education.",
    "public_safety": "Public safety services may be overstretched.",
    "green_space": "Residents may have fewer opportunities for recreation and green space.",
}


def validate_penalties(value: Any) -> dict[str, dict[str, float]]:
    """Validate configurable maximum deductions for complete service deficits."""
    if not isinstance(value, Mapping) or any(
        service not in SYSTEMS or not isinstance(weights, Mapping)
        for service, weights in value.items()
    ):
        raise HTTPException(422, "Infrastructure penalties are invalid")
    result: dict[str, dict[str, float]] = {}
    for service, weights in value.items():
        result[service] = {}
        for metric, weight in weights.items():
            if (
                metric not in METRICS
                or isinstance(weight, bool)
                or not isinstance(weight, (int, float))
                or not math.isfinite(weight)
                or weight < 0
            ):
                raise HTTPException(422, "Infrastructure penalties are invalid")
            result[service][metric] = float(weight)
    return result


class InfrastructureAssessment:
    """Aggregate only placed, catalog-classified providers and their capacities."""

    def __init__(
        self,
        buildings: Mapping[str, Building],
        placements: Sequence[Any],
        counts: Counter[str],
        river: Sequence[int],
        effective_capacity: Callable[[str], float],
        penalties: Mapping[str, Mapping[str, float]],
    ) -> None:
        """Cache the fixed city inventory and mastery-scaled service capacities."""
        self.buildings = buildings
        self.penalties = penalties
        self.capacities = dict.fromkeys(SERVICE_ROLES, 0.0)
        self.providers: dict[str, list[str]] = {role: [] for role in SERVICE_ROLES}
        self.inventory = []
        self.unclassified = []
        left_bank = False
        right_bank = False
        for key in sorted(buildings):
            building = buildings[key]
            metadata = building.metadata_json
            if not isinstance(metadata, dict):
                raise HTTPException(503, f"Building metadata is invalid: {key}")
            roles = metadata.get("infrastructureServices", [])
            if (
                not isinstance(roles, list)
                or any(not isinstance(role, str) or role not in SERVICE_ROLES for role in roles)
                or len(roles) != len(set(roles))
            ):
                raise HTTPException(503, f"Building infrastructure services are invalid: {key}")
            if "infrastructureServices" not in metadata and counts[key]:
                self.unclassified.append(key)
            for role in roles:
                self.providers[role].append(key)
                if counts[key]:
                    self.capacities[role] += effective_capacity(key)
        if self.unclassified:
            raise HTTPException(
                503,
                "Building infrastructure classification is missing: "
                + ", ".join(sorted(self.unclassified)),
            )
        for placement in placements:
            building = buildings[placement.type]
            roles = building.metadata_json.get("infrastructureServices", [])
            if "river_crossing" not in roles:
                left_bank |= placement.x < river[placement.y]
                right_bank |= placement.x > river[placement.y]
            self.inventory.append({
                "id": placement.type,
                "name": building.name,
                "category": building.metadata_json.get("category"),
                "x": placement.x,
                "y": placement.y,
                "services": building.metadata_json.get("infrastructureServices", []),
            })
        self.crossing_needed = left_bank and right_bank
        self.crossing_present = any(counts[key] for key in self.providers["river_crossing"])

    def assess(
        self, population: int, housing: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Return service deficits, recommendations, and score deductions."""
        systems: dict[str, Any] = {}
        recommendations: list[dict[str, Any]] = []
        recommended: dict[str, dict[str, Any]] = {}
        deductions = dict.fromkeys(METRICS, 0.0)
        for name, (priority, roles) in SYSTEMS.items():
            demand = housing["households"] if name == "housing" else population
            capacity = (
                housing["housing_units"] if name == "housing"
                else min(self.capacities[role] for role in roles)
            )
            deficit = max(0.0, demand - capacity) / max(demand, 1)
            systems[name] = {
                "priority": priority,
                "demand": demand,
                "capacity": capacity,
                "deficit_ratio": deficit,
                "sufficient": deficit == 0,
            }
            if name == "transportation":
                systems[name]["river_crossing_required"] = self.crossing_needed
                systems[name]["river_crossing_present"] = self.crossing_present
                if self.crossing_needed and not self.crossing_present:
                    systems[name]["sufficient"] = False
            if roles:
                systems[name]["components"] = {
                    role: self.capacities[role] for role in roles
                }
            for metric, weight in self.penalties.get(name, {}).items():
                deductions[metric] += weight * deficit
            if not deficit:
                continue
            if name == "housing":
                candidates = [
                    key for key, building in self.buildings.items()
                    if building.metadata_json.get("residentMultiplier", 0) > 0
                ]
                missing_roles = [("housing", candidates)]
            else:
                missing_roles = [
                    (role, self.providers[role])
                    for role in roles if self.capacities[role] < demand
                ]
            for role, candidates in missing_roles:
                candidate = self._candidate(candidates, role)
                if candidate is None:
                    continue
                building = self.buildings[candidate]
                role_capacity = capacity if name == "housing" else self.capacities[role]
                gap = max(0.0, demand - role_capacity)
                if candidate in recommended:
                    recommendation = recommended[candidate]
                    recommendation["services"].append(role)
                    recommendation["gaps"][role] = gap
                    recommendation["reason"] += (
                        f" {role.replace('_', ' ').capitalize()} capacity is also below demand."
                    )
                    recommendation["consequence"] += f" {CONSEQUENCES[role]}"
                    continue
                recommendation = {
                    "building_id": candidate,
                    "building_name": building.name,
                    "category": building.metadata_json.get("category"),
                    "priority": priority,
                    "service": role,
                    "services": [role],
                    "demand": demand,
                    "available_capacity": role_capacity,
                    "gap": gap,
                    "gaps": {role: gap},
                    "reason": f"{role.replace('_', ' ').capitalize()} capacity is below demand.",
                    "expected_benefit": f"Increases {role.replace('_', ' ')} capacity.",
                    "consequence": CONSEQUENCES[role],
                    "unlock_lesson": building.metadata_json.get("unlockLesson"),
                }
                recommendations.append(recommendation)
                recommended[candidate] = recommendation
        if self.crossing_needed and not self.crossing_present:
            candidate = self._candidate(self.providers["river_crossing"], "river_crossing")
            if candidate is not None and candidate not in recommended:
                building = self.buildings[candidate]
                recommendations.append({
                    "building_id": candidate,
                    "building_name": building.name,
                    "category": building.metadata_json.get("category"),
                    "priority": "MEDIUM",
                    "service": "river_crossing",
                    "services": ["river_crossing"],
                    "demand": 1,
                    "available_capacity": 0,
                    "gap": 1,
                    "gaps": {"river_crossing": 1},
                    "reason": "Buildings occupy both river banks without a crossing.",
                    "expected_benefit": "Connects the two banks and avoids isolation.",
                    "consequence": "The two banks remain isolated in the simulation.",
                    "unlock_lesson": building.metadata_json.get("unlockLesson"),
                })
        priority_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        recommendations.sort(key=lambda item: priority_order[item["priority"]])
        return {
            "population": population,
            "inventory": self.inventory,
            "systems": systems,
            "recommendations": recommendations,
            "penalties": deductions,
            "survival_services_sufficient": (
                None if self.unclassified else all(
                    systems[name]["sufficient"]
                    for name in ("housing", "water", "food", "energy", "sanitation")
                )
            ),
            "unclassified_buildings": sorted(self.unclassified),
            "limitations": [
                "Capacities and demand are illustrative population equivalents.",
                "Network access, external supplies, staffing, geography, congestion and service dependencies are not modeled.",
            ],
        }

    def _candidate(self, candidates: Sequence[str], role: str) -> str | None:
        """Select a direct provider using nominal capacity per energy cost."""
        options = []
        for key in candidates:
            metadata = self.buildings[key].metadata_json
            capacity = metadata.get(
                "residentMultiplier" if role == "housing" else "capacity", 0
            )
            cost = metadata.get("cost", 0)
            if (
                isinstance(capacity, (int, float)) and not isinstance(capacity, bool)
                and math.isfinite(capacity) and capacity > 0
                and isinstance(cost, (int, float)) and not isinstance(cost, bool)
                and math.isfinite(cost) and cost >= 0
            ):
                options.append((cost / capacity, key))
        return min(options)[1] if options else None
