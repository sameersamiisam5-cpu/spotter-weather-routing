"""Route scoring and recommendation logic."""

from .risk import RiskLevel


def summarize_route_risk(checkpoints: list[dict], total_distance_miles: float) -> dict:
    """Aggregate risk mileage and distance-weighted average risk score for a route.

    Each checkpoint represents the corridor segment up to the next checkpoint
    (with the final checkpoint covering any remaining distance to destination).
    """
    if not checkpoints:
        return {
            "no_travel_miles": 0.0,
            "severe_miles": 0.0,
            "high_miles": 0.0,
            "moderate_miles": 0.0,
            "low_miles": 0.0,
            "average_risk": 0.0,
            "max_risk_level": "Low",
        }

    bucket_miles = {
        RiskLevel.LOW: 0.0,
        RiskLevel.MODERATE: 0.0,
        RiskLevel.HIGH: 0.0,
        RiskLevel.SEVERE: 0.0,
        RiskLevel.NO_TRAVEL: 0.0,
    }
    weighted_risk_sum = 0.0
    max_score = 0

    for idx, cp in enumerate(checkpoints):
        if idx + 1 < len(checkpoints):
            seg_miles = max(0.0, checkpoints[idx + 1]["distance_miles"] - cp["distance_miles"])
        else:
            seg_miles = max(0.0, total_distance_miles - cp["distance_miles"])

        score = RiskLevel(cp["risk_score"])
        bucket_miles[score] += seg_miles
        weighted_risk_sum += seg_miles * int(score)
        if int(score) > max_score:
            max_score = int(score)

    denom = total_distance_miles if total_distance_miles > 0 else 1.0
    avg_risk = round(weighted_risk_sum / denom, 3)

    from .risk import RISK_LABELS

    return {
        "no_travel_miles": round(bucket_miles[RiskLevel.NO_TRAVEL], 1),
        "severe_miles": round(bucket_miles[RiskLevel.SEVERE], 1),
        "high_miles": round(bucket_miles[RiskLevel.HIGH], 1),
        "moderate_miles": round(bucket_miles[RiskLevel.MODERATE], 1),
        "low_miles": round(bucket_miles[RiskLevel.LOW], 1),
        "average_risk": avg_risk,
        "max_risk_level": RISK_LABELS[RiskLevel(max_score)],
    }


def _recommendation_sort_key(route: dict) -> tuple:
    """Tie-break order:
    1. Fewest No Travel miles (safety guard above Severe)
    2. Fewest Severe-risk miles
    3. Fewest High-risk miles
    4. Lowest average risk score
    5. Shortest travel time
    """
    summary = route["risk_summary"]
    return (
        summary["no_travel_miles"],
        summary["severe_miles"],
        summary["high_miles"],
        summary["average_risk"],
        route["duration_seconds"],
    )


def recommend_route(routes: list[dict]) -> tuple[int, str]:
    """Select the safest/fastest route using the deterministic tie-break rules.

    Returns (recommended_index, human_readable_reason).
    """
    if not routes:
        raise ValueError("At least one route is required for recommendation.")

    best_idx = min(range(len(routes)), key=lambda i: _recommendation_sort_key(routes[i]))
    best = routes[best_idx]
    s = best["risk_summary"]

    if s["no_travel_miles"] > 0:
        reason = (
            f"All routes encounter No Travel conditions; {best['name']} minimizes "
            f"No Travel exposure ({s['no_travel_miles']} mi)."
        )
    elif s["severe_miles"] == 0 and s["high_miles"] == 0:
        reason = (
            f"Zero Severe or High-risk miles with lowest average risk "
            f"({s['average_risk']:.2f}) and {best['duration_minutes']} min travel time."
        )
    else:
        reason = (
            f"Safest corridor: {s['severe_miles']} Severe mi, {s['high_miles']} High mi, "
            f"avg risk {s['average_risk']:.2f} ({best['duration_minutes']} min)."
        )

    return best_idx, reason
