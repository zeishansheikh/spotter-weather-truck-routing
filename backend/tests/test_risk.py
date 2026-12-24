import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from routing.recommend import recommend, summarise  # noqa: E402
from routing.risk import (HIGH, LOW, MODERATE, NO_TRAVEL, SEVERE,  # noqa: E402
                          classify, rain_risk, snow_risk, wind_risk)


# ------------------------------------------------------------- wind bands
def test_wind_bands():
    assert wind_risk(0, 0) == LOW
    assert wind_risk(24.9, 0) == LOW
    assert wind_risk(25, 0) == MODERATE
    assert wind_risk(34.9, 0) == MODERATE
    assert wind_risk(35, 0) == HIGH
    assert wind_risk(44.9, 0) == HIGH
    assert wind_risk(45, 0) == SEVERE
    assert wind_risk(54.9, 0) == SEVERE
    assert wind_risk(55, 0) == NO_TRAVEL
    assert wind_risk(80, 0) == NO_TRAVEL


def test_wind_load_rules():
    # 45-54 mph + >30,000 lb -> No Travel (boundary: exactly 30,000 stays Severe)
    assert wind_risk(45, 30_000) == SEVERE
    assert wind_risk(45, 30_001) == NO_TRAVEL
    assert wind_risk(54, 45_000) == NO_TRAVEL
    # 35-44 mph + >40,000 lb -> Severe (boundary: exactly 40,000 stays High)
    assert wind_risk(35, 40_000) == HIGH
    assert wind_risk(35, 40_001) == SEVERE
    assert wind_risk(44, 80_000) == SEVERE
    # Load never downgrades, and >=55 is No Travel for any load incl. empty.
    assert wind_risk(20, 80_000) == LOW
    assert wind_risk(55, 0) == NO_TRAVEL


def test_rain_bands():
    assert rain_risk(0.09) == LOW
    assert rain_risk(0.10) == MODERATE
    assert rain_risk(0.25) == HIGH
    assert rain_risk(0.50) == SEVERE
    assert rain_risk(1.00) == SEVERE      # spec: No Travel is >1.00
    assert rain_risk(1.01) == NO_TRAVEL


def test_snow_bands():
    assert snow_risk(0.49) == LOW
    assert snow_risk(0.5) == MODERATE
    assert snow_risk(1.0) == HIGH
    assert snow_risk(2.0) == SEVERE
    assert snow_risk(3.0) == SEVERE       # spec: No Travel is >3.0
    assert snow_risk(3.01) == NO_TRAVEL


def test_classify_takes_worst_factor():
    result = classify(wind_mph=10, rain_in_hr=0.6, snow_in_hr=0, load_lb=0)
    assert result.level == SEVERE and result.dominant_factor == "rain"
    result = classify(wind_mph=50, rain_in_hr=0, snow_in_hr=0, load_lb=35_000)
    assert result.level == NO_TRAVEL and result.dominant_factor == "wind"


# ---------------------------------------------------------- recommendation
def _summary(severe=0, no_travel=0, high=0, avg=0.0, hours=5.0):
    return {"severe_miles": severe, "no_travel_miles": no_travel,
            "high_miles": high, "average_risk": avg, "duration_hours": hours}


def test_recommend_prefers_fewest_severe_miles():
    routes = [_summary(severe=50, hours=4), _summary(severe=10, hours=9)]
    assert recommend(routes) == 1


def test_recommend_no_travel_counts_worst():
    routes = [_summary(no_travel=30), _summary(severe=50)]
    assert recommend(routes) == 1  # 30 No-Travel miles outweigh 50 Severe


def test_recommend_tiebreaks_in_spec_order():
    # Equal severe -> fewest High miles wins, even if slower.
    assert recommend([_summary(high=80, hours=4),
                      _summary(high=20, hours=8)]) == 1
    # Equal severe+high -> lowest average risk wins.
    assert recommend([_summary(avg=1.5, hours=4),
                      _summary(avg=0.8, hours=8)]) == 1
    # Everything equal -> shortest travel time wins.
    assert recommend([_summary(hours=8), _summary(hours=5)]) == 1


def test_summarise_miles_by_level():
    checkpoints = [
        {"risk_level": LOW, "segment_miles": 25},
        {"risk_level": HIGH, "segment_miles": 25},
        {"risk_level": SEVERE, "segment_miles": 25},
        {"risk_level": NO_TRAVEL, "segment_miles": 25},
    ]
    summary = summarise(checkpoints, duration_s=4 * 3600, distance_m=100 * 1609.344)
    assert summary["miles_by_level"] == [25, 0, 25, 25, 25]
    assert summary["average_risk"] == (0 + 2 + 3 + 4) / 4
    assert summary["worst_level"] == NO_TRAVEL
    assert summary["duration_hours"] == 4.0
