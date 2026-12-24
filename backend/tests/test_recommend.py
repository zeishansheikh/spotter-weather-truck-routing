import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from routing.recommend import (  # noqa: E402
    DEPARTURE_OFFSETS,
    evaluate_departure_window,
    explain_recommendation,
    recommend,
    score_route_checkpoints,
    select_best_departure,
    summarise,
)
from routing.risk import HIGH, LOW, MODERATE, NO_TRAVEL, SEVERE  # noqa: E402


def _summary(
    severe=0.0,
    no_travel=0.0,
    high=0.0,
    avg=0.0,
    hours=5.0,
    worst_level=LOW,
    worst_checkpoint=None,
):
    return {
        "severe_miles": severe,
        "no_travel_miles": no_travel,
        "high_miles": high,
        "average_risk": avg,
        "duration_hours": hours,
        "worst_level": worst_level,
        "worst_checkpoint": worst_checkpoint,
    }


def _fake_weather_at(series, when):
    epoch = int(when.timestamp())
    hour = epoch - (epoch % 3600)
    if epoch % 3600 >= 1800:
        hour += 3600
    if hour in series:
        return series[hour]
    nearest = min(series, key=lambda h: abs(h - hour))
    return series[nearest]


# -------------------------------------------- recommendation ordering tie-breaks
def test_recommend_tiebreaks_full_order():
    # No Travel counts double against Severe: 10 NT (20) < 25 Severe (25)
    assert recommend([
        _summary(severe=25, high=0, avg=0.2, hours=3),
        _summary(no_travel=10, high=100, avg=2.0, hours=9),
    ]) == 1

    # Equal severe+2*no_travel -> fewest High miles wins
    assert recommend([
        _summary(severe=10, high=40, avg=1.0, hours=3),
        _summary(severe=10, high=15, avg=1.8, hours=8),
    ]) == 1

    # Equal severe+2*no_travel and High -> lowest average risk wins
    assert recommend([
        _summary(severe=10, high=20, avg=1.2, hours=3),
        _summary(severe=10, high=20, avg=0.9, hours=8),
    ]) == 1

    # Equal risk metrics -> shortest duration wins
    assert recommend([
        _summary(severe=10, high=20, avg=1.0, hours=6.5),
        _summary(severe=10, high=20, avg=1.0, hours=5.2),
    ]) == 1

    # Complete tie -> first route index (deterministic)
    assert recommend([
        _summary(severe=0, high=0, avg=0.0, hours=5.0),
        _summary(severe=0, high=0, avg=0.0, hours=5.0),
    ]) == 0


# -------------------------------------------------- departure-window selection
def test_select_best_departure_prefers_safest():
    options = [
        {"offset_hours": -6, "severe_miles": 0, "no_travel_miles": 0,
         "high_miles": 25, "average_risk": 1.0, "worst_level": HIGH},
        {"offset_hours": 0, "severe_miles": 25, "no_travel_miles": 0,
         "high_miles": 0, "average_risk": 1.5, "worst_level": SEVERE},
        {"offset_hours": 6, "severe_miles": 0, "no_travel_miles": 0,
         "high_miles": 0, "average_risk": 0.2, "worst_level": MODERATE},
    ]
    assert select_best_departure(options) == 6


def test_select_best_departure_ties_break_closest_to_zero():
    # Tie between -6, 0, and +6 -> 0 wins
    options = [
        {"offset_hours": -6, "severe_miles": 0, "no_travel_miles": 0,
         "high_miles": 0, "average_risk": 0.0, "worst_level": LOW},
        {"offset_hours": 0, "severe_miles": 0, "no_travel_miles": 0,
         "high_miles": 0, "average_risk": 0.0, "worst_level": LOW},
        {"offset_hours": 6, "severe_miles": 0, "no_travel_miles": 0,
         "high_miles": 0, "average_risk": 0.0, "worst_level": LOW},
    ]
    assert select_best_departure(options) == 0

    # Tie between -6 and +3 (0 is worse) -> +3 is closer to 0
    options = [
        {"offset_hours": -6, "severe_miles": 0, "no_travel_miles": 0,
         "high_miles": 0, "average_risk": 0.5, "worst_level": MODERATE},
        {"offset_hours": 0, "severe_miles": 25, "no_travel_miles": 0,
         "high_miles": 0, "average_risk": 1.5, "worst_level": SEVERE},
        {"offset_hours": 3, "severe_miles": 0, "no_travel_miles": 0,
         "high_miles": 0, "average_risk": 0.5, "worst_level": MODERATE},
        {"offset_hours": 12, "severe_miles": 0, "no_travel_miles": 0,
         "high_miles": 0, "average_risk": 0.5, "worst_level": MODERATE},
    ]
    assert select_best_departure(options) == 3

    # Empty options fallback
    assert select_best_departure([]) == 0


def test_evaluate_departure_window_reuses_series_and_preserves_offsets():
    base = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
    base_epoch = int(base.timestamp())

    # Route 0 is calm at +6h and +12h, windy (Severe) around 0h.
    # Route 1 is calm at -6h..-3h, snowy (High) around 0h, calm later.
    r0_series = {}
    r1_series = {}
    for h in range(-12, 25):
        ep = base_epoch + h * 3600
        if -1 <= h <= 2:
            r0_series[ep] = (48.0, 0.0, 0.0)   # Severe wind (load 0)
            r1_series[ep] = (10.0, 0.0, 1.2)   # High snow
        elif h == 3:
            r0_series[ep] = (10.0, 0.0, 0.0)   # Calm
            r1_series[ep] = (10.0, 0.0, 0.0)   # Calm
        else:
            r0_series[ep] = (10.0, 0.0, 0.0)
            r1_series[ep] = (12.0, 0.0, 0.0)

    route_checkpoints = [
        [{"lat": 41.0, "lon": -87.0, "distance_miles": 0.0,
          "eta_offset_s": 0, "segment_miles": 25.0}],
        [{"lat": 41.2, "lon": -87.2, "distance_miles": 0.0,
          "eta_offset_s": 0, "segment_miles": 25.0}],
    ]
    route_weather = [[r0_series], [r1_series]]
    route_meta = [(4 * 3600, 100 * 1609.344), (5 * 3600, 110 * 1609.344)]

    options, best_offset = evaluate_departure_window(
        route_checkpoints, route_weather, route_meta,
        base, load_lb=0, weather_at_fn=_fake_weather_at,
    )

    assert [o["offset_hours"] for o in options] == list(DEPARTURE_OFFSETS)
    expected_keys = {
        "offset_hours", "departure", "best_route_id",
        "severe_miles", "no_travel_miles", "high_miles",
        "average_risk", "worst_level",
    }
    for opt in options:
        assert set(opt.keys()) == expected_keys
        expected_iso = (base + timedelta(hours=opt["offset_hours"])).isoformat()
        assert opt["departure"] == expected_iso

    # At offset 0, Route 1 (High) beats Route 0 (Severe)
    at_zero = next(o for o in options if o["offset_hours"] == 0)
    assert at_zero["best_route_id"] == 1
    assert at_zero["worst_level"] == HIGH

    # Offsets -6, -3, +3, +6, +12 are all Low; tie closest to 0 picks -3 (or +3).
    assert abs(best_offset) == 3

    # Original checkpoint dicts keep eta_offset_s intact
    assert "eta_offset_s" in route_checkpoints[0][0]
    assert "eta_offset_s" in route_checkpoints[1][0]

    # score_route_checkpoints strips eta_offset_s from returned dicts only
    scored = score_route_checkpoints(
        route_checkpoints[0], [r0_series], base, 0, _fake_weather_at)
    assert "eta_offset_s" not in scored[0]
    assert scored[0]["risk_level"] == SEVERE
    assert scored[0]["dominant_factor"] == "wind"
    assert "eta_offset_s" in route_checkpoints[0][0]


# -------------------------------------------------------- recommendation_reason
def test_explain_recommendation_all_low():
    summaries = [
        _summary(hours=5.2, worst_level=LOW),
        _summary(hours=4.6, worst_level=LOW),
        _summary(hours=5.0, worst_level=LOW),
    ]
    reason = explain_recommendation(summaries, 1)
    assert "Low risk" in reason
    assert "Route 2" in reason
    assert "4.6 h" in reason
    assert "5–5.2 h" in reason


def test_explain_recommendation_severe_with_factor():
    summaries = [
        _summary(
            severe=25.0, no_travel=0.0, high=0.0, avg=1.2, hours=4.5,
            worst_level=SEVERE,
            worst_checkpoint={
                "distance_miles": 125.0,
                "eta": "2026-12-24T15:00:00+00:00",
                "risk_name": "Severe",
                "dominant_factor": "wind",
            },
        ),
        _summary(
            severe=0.0, no_travel=0.0, high=0.0, avg=0.2, hours=4.9,
            worst_level=MODERATE,
            worst_checkpoint={
                "distance_miles": 50.0,
                "eta": "2026-12-24T13:00:00+00:00",
                "risk_name": "Moderate",
                "dominant_factor": "rain",
            },
        ),
    ]
    reason = explain_recommendation(summaries, 1)
    assert "Route 2" in reason
    assert "Route 1" in reason
    assert "25 mi Severe" in reason
    assert "wind" in reason
    assert "125" in reason
    assert "4.9 h" in reason


def test_explain_recommendation_high_and_duration_and_single():
    # High miles tie-break
    high_summaries = [
        _summary(high=50.0, avg=0.8, hours=4.0, worst_level=HIGH,
                 worst_checkpoint={"distance_miles": 75.0,
                                   "risk_name": "High",
                                   "dominant_factor": "snow"}),
        _summary(high=10.0, avg=0.4, hours=4.4, worst_level=HIGH,
                 worst_checkpoint={"distance_miles": 25.0,
                                   "risk_name": "High",
                                   "dominant_factor": "rain"}),
    ]
    reason = explain_recommendation(high_summaries, 1)
    assert "High-risk miles" in reason
    assert "10 mi" in reason and "50 mi" in reason
    assert "snow" in reason

    # Duration tie-break when risk metrics match (Moderate)
    dur_summaries = [
        _summary(avg=0.5, hours=6.0, worst_level=MODERATE),
        _summary(avg=0.5, hours=5.3, worst_level=MODERATE),
    ]
    dur_reason = explain_recommendation(dur_summaries, 1)
    assert "Route 2" in dur_reason
    assert "5.3 h" in dur_reason and "6 h" in dur_reason

    # Null-safe when worst_checkpoint is missing despite High+ worst_level
    no_wc = [
        _summary(severe=25.0, worst_level=SEVERE, worst_checkpoint=None),
        _summary(severe=0.0, worst_level=LOW, worst_checkpoint=None),
    ]
    assert "Route 2" in explain_recommendation(no_wc, 1)

    # Single-route edge case
    single = explain_recommendation([_summary(hours=3.5, worst_level=LOW)], 0)
    assert "Route 1" in single
    assert "3.5 h" in single


# ----------------------------------------------- peak / worst summary aggregation
def test_summarise_peaks_and_worst_checkpoint():
    checkpoints = [
        {
            "distance_miles": 0.0, "segment_miles": 12.5,
            "eta": "2026-12-24T12:00:00+00:00",
            "wind_mph": 18.2, "rain_in_hr": 0.32, "snow_in_hr": 0.0,
            "risk_level": HIGH, "risk_name": "High",
            "dominant_factor": "rain",
        },
        {
            "distance_miles": 25.0, "segment_miles": 25.0,
            "eta": "2026-12-24T12:30:00+00:00",
            "wind_mph": 48.6, "rain_in_hr": 0.05, "snow_in_hr": 0.0,
            "risk_level": SEVERE, "risk_name": "Severe",
            "dominant_factor": "wind",
        },
        {
            "distance_miles": 50.0, "segment_miles": 12.5,
            "eta": "2026-12-24T13:00:00+00:00",
            "wind_mph": 12.0, "rain_in_hr": 0.0, "snow_in_hr": 0.75,
            "risk_level": MODERATE, "risk_name": "Moderate",
            "dominant_factor": "snow",
        },
    ]
    summary = summarise(checkpoints, duration_s=3600, distance_m=50 * 1609.344)
    assert summary["peak_wind_mph"] == 48.6
    assert summary["peak_rain_in_hr"] == 0.32
    assert summary["peak_snow_in_hr"] == 0.75
    assert summary["worst_checkpoint"] == {
        "distance_miles": 25.0,
        "eta": "2026-12-24T12:30:00+00:00",
        "risk_name": "Severe",
        "dominant_factor": "wind",
    }


def test_summarise_empty_checkpoints_null_safe():
    summary = summarise([], duration_s=0, distance_m=0)
    assert summary["peak_wind_mph"] == 0.0
    assert summary["peak_rain_in_hr"] == 0.0
    assert summary["peak_snow_in_hr"] == 0.0
    assert summary["worst_checkpoint"] is None
    assert summary["worst_level"] == LOW
    assert summary["average_risk"] == 0.0
