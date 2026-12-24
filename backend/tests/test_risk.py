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


