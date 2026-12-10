"""Pure, testable weather and load-weight risk classification logic."""

from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


RISK_LABELS: dict[RiskLevel, str] = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}


def classify_wind_risk(wind_mph: float) -> RiskLevel:
    """Classify wind speed (mph) into a base risk level."""
    if wind_mph >= 55.0:
        return RiskLevel.NO_TRAVEL
    if wind_mph >= 45.0:
        return RiskLevel.SEVERE
    if wind_mph >= 35.0:
        return RiskLevel.HIGH
    if wind_mph >= 25.0:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def classify_rain_risk(rain_in_hr: float) -> RiskLevel:
    """Classify rainfall rate (in/hr) into a base risk level."""
    if rain_in_hr > 1.00:
        return RiskLevel.NO_TRAVEL
    if rain_in_hr > 0.50:
        return RiskLevel.SEVERE
    if rain_in_hr > 0.25:
        return RiskLevel.HIGH
    if rain_in_hr >= 0.10:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def classify_snow_risk(snow_in_hr: float) -> RiskLevel:
    """Classify snowfall rate (in/hr) into a base risk level."""
    if snow_in_hr > 3.0:
        return RiskLevel.NO_TRAVEL
    if snow_in_hr > 2.0:
        return RiskLevel.SEVERE
    if snow_in_hr > 1.0:
        return RiskLevel.HIGH
    if snow_in_hr >= 0.5:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def apply_load_overrides(
    base_risk: RiskLevel, wind_mph: float, load_weight_lbs: float
) -> tuple[RiskLevel, bool]:
    """Escalate base risk when high winds combine with heavy truck loads.

    Rules:
    - wind >= 55 mph -> No Travel (any load)
    - wind 45-54 mph AND load > 30,000 lb -> No Travel
    - wind 35-44 mph AND load > 40,000 lb -> Severe
    """
    final_risk = base_risk

    if wind_mph >= 55.0:
        final_risk = RiskLevel.NO_TRAVEL
    elif 45.0 <= wind_mph < 55.0 and load_weight_lbs > 30_000:
        final_risk = RiskLevel.NO_TRAVEL
    elif 35.0 <= wind_mph < 45.0 and load_weight_lbs > 40_000:
        final_risk = max(final_risk, RiskLevel.SEVERE)

    return final_risk, final_risk > base_risk


def evaluate_checkpoint_risk(
    wind_mph: float,
    rain_in_hr: float,
    snow_in_hr: float,
    load_weight_lbs: float,
) -> dict:
    """Compute base weather risk, apply load overrides, and return structured risk info."""
    wind_risk = classify_wind_risk(wind_mph)
    rain_risk = classify_rain_risk(rain_in_hr)
    snow_risk = classify_snow_risk(snow_in_hr)

    # Worst of wind, rain, or snow determines the base checkpoint risk
    base_risk = max(wind_risk, rain_risk, snow_risk)
    final_risk, escalated_by_load = apply_load_overrides(
        base_risk, wind_mph, load_weight_lbs
    )

    return {
        "risk_score": int(final_risk),
        "risk_level": RISK_LABELS[final_risk],
        "base_risk_level": RISK_LABELS[base_risk],
        "escalated_by_load": escalated_by_load,
    }
