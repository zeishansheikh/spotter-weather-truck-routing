"""Route summarisation, departure-window evaluation and recommendation logic.

Pure functions (no I/O or Django imports). Recommendation preference from the
spec, in order:
  1. fewest Severe miles   (No Travel miles count double-weighted into this
     bucket too, since a No Travel segment is at least as bad as Severe;
     they are also reported separately)
  2. fewest High miles
  3. lowest average risk
  4. shortest travel time
"""
from datetime import datetime, timedelta

from .risk import HIGH, LEVEL_NAMES, LOW, NO_TRAVEL, SEVERE, classify

DEPARTURE_OFFSETS = (-6, -3, 0, 3, 6, 12)


def _fmt_num(value: float) -> str:
    """Format a number concisely without trailing decimal zeros."""
    return f"{round(float(value), 3):g}"


def _severity_label(summary: dict) -> str:
    """Human-readable severe/no-travel mileage summary for one route."""
    no_travel = summary.get("no_travel_miles", 0)
    severe = summary.get("severe_miles", 0)
    if no_travel > 0:
        return (f"{_fmt_num(no_travel)} mi No Travel, "
                f"{_fmt_num(severe)} mi Severe")
    return f"{_fmt_num(severe)} mi Severe"


def summarise(checkpoints: list[dict], duration_s: float,
              distance_m: float) -> dict:
    """Aggregate checkpoint risk and peak weather into route summary stats.

    Each checkpoint represents the segment of road around it; its weight is
    `segment_miles` (distance to the neighbouring checkpoints, halved at the
    ends), precomputed by the sampler. Missing weather/metadata keys are
    handled safely so callers passing minimal checkpoint dicts still work.
    """
    miles_by_level = [0.0] * 5
    weighted_risk = 0.0
    total_miles = 0.0
    for cp in checkpoints:
        miles = cp["segment_miles"]
        miles_by_level[cp["risk_level"]] += miles
        weighted_risk += miles * cp["risk_level"]
        total_miles += miles

    peak_wind = max((cp.get("wind_mph", 0.0) for cp in checkpoints), default=0.0)
    peak_rain = max((cp.get("rain_in_hr", 0.0) for cp in checkpoints), default=0.0)
    peak_snow = max((cp.get("snow_in_hr", 0.0) for cp in checkpoints), default=0.0)

    worst_checkpoint = None
    if checkpoints:
        worst_cp = max(
            checkpoints,
            key=lambda cp: (
                cp["risk_level"],
                cp.get("wind_mph", 0.0),
                cp.get("rain_in_hr", 0.0),
                cp.get("snow_in_hr", 0.0),
            ),
        )
        worst_checkpoint = {
            "distance_miles": worst_cp.get("distance_miles"),
            "eta": worst_cp.get("eta"),
            "risk_name": worst_cp.get(
                "risk_name", LEVEL_NAMES[worst_cp["risk_level"]]),
            "dominant_factor": worst_cp.get("dominant_factor"),
        }

    return {
        "distance_miles": round(distance_m / 1609.344, 1),
        "duration_hours": round(duration_s / 3600, 2),
        "miles_by_level": [round(m, 1) for m in miles_by_level],
        "severe_miles": round(miles_by_level[SEVERE], 1),
        "no_travel_miles": round(miles_by_level[NO_TRAVEL], 1),
        "high_miles": round(miles_by_level[HIGH], 1),
        "average_risk": round(weighted_risk / total_miles, 3) if total_miles else 0.0,
        "worst_level": max((cp["risk_level"] for cp in checkpoints), default=0),
        "peak_wind_mph": round(peak_wind, 1),
        "peak_rain_in_hr": round(peak_rain, 3),
        "peak_snow_in_hr": round(peak_snow, 3),
        "worst_checkpoint": worst_checkpoint,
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


def score_route_checkpoints(
    checkpoints: list[dict],
    series_list: list[dict],
    departure: datetime,
    load_lb: float,
    weather_at_fn,
) -> list[dict]:
    """Return new checkpoint dicts scored for a given departure time.

    Leaves the input `checkpoints` untouched (preserving `eta_offset_s`) so
    the same sampled route can be evaluated across multiple departure offsets.
    """
    scored = []
    for cp, series in zip(checkpoints, series_list):
        eta = departure + timedelta(seconds=cp["eta_offset_s"])
        wind, rain, snow = weather_at_fn(series, eta)
        risk = classify(wind, rain, snow, load_lb)
        entry = {k: v for k, v in cp.items() if k != "eta_offset_s"}
        entry.update({
            "eta": eta.isoformat(),
            "wind_mph": round(wind, 1),
            "rain_in_hr": round(rain, 3),
            "snow_in_hr": round(snow, 3),
            "risk_level": risk.level,
            "risk_name": risk.name,
            "dominant_factor": risk.dominant_factor,
        })
        scored.append(entry)
    return scored


def select_best_departure(departure_options: list[dict]) -> int:
    """Return `offset_hours` of the safest departure option.

    Uses the same safety ordering as route recommendations (duration_hours
    if present), breaking ties toward the offset closest to 0 hours.
    """
    if not departure_options:
        return 0
    best = min(
        departure_options,
        key=lambda opt: (
            opt["severe_miles"] + 2 * opt["no_travel_miles"],
            opt["high_miles"],
            opt["average_risk"],
            opt.get("duration_hours", 0.0),
            abs(opt["offset_hours"]),
        ),
    )
    return best["offset_hours"]


def evaluate_departure_window(
    route_checkpoints: list[list[dict]],
    route_weather: list[list[dict]],
    route_meta: list[tuple[float, float]],
    base_departure: datetime,
    load_lb: float,
    weather_at_fn,
    offsets: tuple[int, ...] = DEPARTURE_OFFSETS,
) -> tuple[list[dict], int]:
    """Evaluate all routes across departure hour offsets using fetched weather.

    `route_meta` holds `(duration_s, distance_m)` per route. Returns
    `(departure_options, best_departure_offset_hours)`.
    """
    options = []
    for offset in offsets:
        offset_departure = base_departure + timedelta(hours=offset)
        summaries = []
        for checkpoints, series_list, (duration_s, distance_m) in zip(
                route_checkpoints, route_weather, route_meta):
            scored = score_route_checkpoints(
                checkpoints, series_list, offset_departure, load_lb,
                weather_at_fn)
            summaries.append(summarise(scored, duration_s, distance_m))
        best_idx = recommend(summaries)
        best_summary = summaries[best_idx]
        options.append({
            "offset_hours": offset,
            "departure": offset_departure.isoformat(),
            "best_route_id": best_idx,
            "severe_miles": best_summary["severe_miles"],
            "no_travel_miles": best_summary["no_travel_miles"],
            "high_miles": best_summary["high_miles"],
            "average_risk": best_summary["average_risk"],
            "worst_level": best_summary["worst_level"],
        })
    return options, select_best_departure(options)


def explain_recommendation(summaries: list[dict], recommended_idx: int) -> str:
    """Return a factual 1-2 sentence explanation for why a route won."""
    rec = summaries[recommended_idx]
    rec_name = f"Route {recommended_idx + 1}"
    others = [(i, s) for i, s in enumerate(summaries) if i != recommended_idx]

    if not others:
        text = (f"{rec_name} is the only route evaluated "
                f"(avg risk {_fmt_num(rec['average_risk'])}, "
                f"{_fmt_num(rec['duration_hours'])} h).")
        wc = rec.get("worst_checkpoint")
        if rec.get("worst_level", LOW) >= HIGH and wc and wc.get("dominant_factor"):
            text += (f" Worst exposure is {wc['risk_name']} "
                     f"({wc['dominant_factor']}) at mile "
                     f"{_fmt_num(wc['distance_miles'])}.")
        return text

    runner_idx, runner = min(others, key=lambda pair: recommendation_key(pair[1]))
    runner_name = f"Route {runner_idx + 1}"

    if all(s.get("worst_level", LOW) == LOW for s in summaries):
        other_hours = [s["duration_hours"] for _, s in others]
        min_h, max_h = min(other_hours), max(other_hours)
        if rec["average_risk"] < runner["average_risk"]:
            return (
                f"All routes stay at Low risk throughout. {rec_name} is "
                f"selected with the lowest average risk "
                f"({_fmt_num(rec['average_risk'])} vs "
                f"{_fmt_num(runner['average_risk'])} on {runner_name})."
            )
        if min_h == max_h:
            cmp_hours = (f"vs {_fmt_num(min_h)} h on {runner_name}"
                         if len(others) == 1
                         else f"vs {_fmt_num(min_h)} h on alternatives")
        else:
            cmp_hours = f"vs {_fmt_num(min_h)}–{_fmt_num(max_h)} h on alternatives"
        if rec["duration_hours"] < runner["duration_hours"]:
            return (
                f"All routes stay at Low risk throughout. {rec_name} is "
                f"selected because it is the fastest "
                f"({_fmt_num(rec['duration_hours'])} h {cmp_hours})."
            )
        return (
            f"All routes stay at Low risk throughout and tie on travel time "
            f"({_fmt_num(rec['duration_hours'])} h), so {rec_name} is selected."
        )

    rec_sev = rec["severe_miles"] + 2 * rec["no_travel_miles"]
    run_sev = runner["severe_miles"] + 2 * runner["no_travel_miles"]

    used_duration = False
    if rec_sev < run_sev:
        first = (f"{rec_name} has less severe-or-worse exposure "
                 f"({_severity_label(rec)} vs {_severity_label(runner)} "
                 f"on {runner_name}).")
    elif rec["high_miles"] < runner["high_miles"]:
        first = (f"{rec_name} has fewer High-risk miles "
                 f"({_fmt_num(rec['high_miles'])} mi vs "
                 f"{_fmt_num(runner['high_miles'])} mi on {runner_name}).")
    elif rec["average_risk"] < runner["average_risk"]:
        first = (f"{rec_name} has a lower average risk "
                 f"({_fmt_num(rec['average_risk'])} vs "
                 f"{_fmt_num(runner['average_risk'])} on {runner_name}).")
    else:
        used_duration = True
        first = (f"Routes tie on risk metrics, so {rec_name} wins on shorter "
                 f"drive time ({_fmt_num(rec['duration_hours'])} h vs "
                 f"{_fmt_num(runner['duration_hours'])} h on {runner_name}).")

    any_high_plus = any(s.get("worst_level", LOW) >= HIGH for s in summaries)
    details = []
    if any_high_plus:
        worst_idx, worst_s = max(
            [(recommended_idx, rec)] + others,
            key=lambda pair: (
                pair[1].get("worst_level", LOW),
                pair[1]["severe_miles"] + 2 * pair[1]["no_travel_miles"],
                pair[1]["high_miles"],
            ),
        )
        wc = worst_s.get("worst_checkpoint")
        if wc and wc.get("dominant_factor"):
            mile_part = (f" near mile {_fmt_num(wc['distance_miles'])}"
                         if wc.get("distance_miles") is not None else "")
            details.append(
                f"Worst exposure is {wc.get('risk_name', LEVEL_NAMES[worst_s['worst_level']])} "
                f"({wc['dominant_factor']}){mile_part} on Route {worst_idx + 1}"
            )
    if not used_duration:
        if rec["average_risk"] != runner["average_risk"] and rec_sev >= run_sev and rec["high_miles"] >= runner["high_miles"]:
            details.append(
                f"drive time is {_fmt_num(rec['duration_hours'])} h vs "
                f"{_fmt_num(runner['duration_hours'])} h on {runner_name}"
            )
        else:
            details.append(
                f"avg risk {_fmt_num(rec['average_risk'])} vs "
                f"{_fmt_num(runner['average_risk'])} and drive time "
                f"{_fmt_num(rec['duration_hours'])} h vs "
                f"{_fmt_num(runner['duration_hours'])} h on {runner_name}"
            )

    if not details:
        return first
    second = "; ".join(details)
    second = second[0].upper() + second[1:] + "."
    return f"{first} {second}"
