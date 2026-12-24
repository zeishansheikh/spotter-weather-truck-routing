"""Route summarisation and recommendation ordering (pure functions).

Recommendation preference from the spec, in order:
  1. fewest Severe miles   (No Travel miles count double-weighted into this
     bucket too, since a No Travel segment is at least as bad as Severe;
     they are also reported separately)
  2. fewest High miles
  3. lowest average risk
  4. shortest travel time
"""
from .risk import HIGH, NO_TRAVEL, SEVERE


def summarise(checkpoints: list[dict], duration_s: float,
              distance_m: float) -> dict:
    """Aggregate checkpoint risk into per-route summary statistics.

    Each checkpoint represents the segment of road around it; its weight is
    `segment_miles` (distance to the neighbouring checkpoints, halved at the
    ends), precomputed by the sampler.
    """
    miles_by_level = [0.0] * 5
    weighted_risk = 0.0
    total_miles = 0.0
    for cp in checkpoints:
        miles = cp["segment_miles"]
        miles_by_level[cp["risk_level"]] += miles
        weighted_risk += miles * cp["risk_level"]
        total_miles += miles
    return {
        "distance_miles": round(distance_m / 1609.344, 1),
        "duration_hours": round(duration_s / 3600, 2),
        "miles_by_level": [round(m, 1) for m in miles_by_level],
        "severe_miles": round(miles_by_level[SEVERE], 1),
        "no_travel_miles": round(miles_by_level[NO_TRAVEL], 1),
        "high_miles": round(miles_by_level[HIGH], 1),
        "average_risk": round(weighted_risk / total_miles, 3) if total_miles else 0.0,
        "worst_level": max((cp["risk_level"] for cp in checkpoints), default=0),
    }


def recommendation_key(summary: dict) -> tuple:
    """Sort key implementing the spec's preference order (lower is better)."""
    return (
        summary["severe_miles"] + 2 * summary["no_travel_miles"],
        summary["high_miles"],
        summary["average_risk"],
        summary["duration_hours"],
    )


def recommend(summaries: list[dict]) -> int:
    """Index of the recommended route."""
    return min(range(len(summaries)),
               key=lambda i: recommendation_key(summaries[i]))
