"""Pure weather-risk classification, exactly as specified in the assessment.

Risk levels are ordered integers so routes can be compared numerically:
    0 Low, 1 Moderate, 2 High, 3 Severe, 4 No Travel
"""
from dataclasses import dataclass

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = range(5)
LEVEL_NAMES = ["Low", "Moderate", "High", "Severe", "No Travel"]


def _band(value: float, thresholds: tuple[float, float, float, float]) -> int:
    """Return the band for `value` given ascending exclusive upper bounds.

    thresholds = (low_max, moderate_max, high_max, severe_max); anything at
    or above severe_max is No Travel. Boundaries follow the spec tables,
    e.g. wind 25 mph is Moderate (Low is <25) and 55 mph is No Travel.
    """
    for level, upper in enumerate(thresholds):
        if value < upper:
            return level
    return NO_TRAVEL


def wind_risk(wind_mph: float, load_lb: float) -> int:
    """Wind risk including the load-weight escalation rules."""
    level = _band(wind_mph, (25, 35, 45, 55))
    if wind_mph >= 55:
        return NO_TRAVEL  # any load
    if 45 <= wind_mph < 55 and load_lb > 30_000:
        return NO_TRAVEL
    if 35 <= wind_mph < 45 and load_lb > 40_000:
        return max(level, SEVERE)
    return level


def rain_risk(rain_in_hr: float) -> int:
    # Spec: No Travel is >1.00 in/hr, so exactly 1.00 stays Severe.
    if rain_in_hr > 1.00:
        return NO_TRAVEL
    return _band(rain_in_hr, (0.10, 0.25, 0.50, 1.00 + 1e-9))


def snow_risk(snow_in_hr: float) -> int:
    # Spec: No Travel is >3.0 in/hr, so exactly 3.0 stays Severe.
    if snow_in_hr > 3.0:
        return NO_TRAVEL
    return _band(snow_in_hr, (0.5, 1.0, 2.0, 3.0 + 1e-9))


@dataclass(frozen=True)
class RiskResult:
    level: int
    wind_level: int
    rain_level: int
    snow_level: int

    @property
    def name(self) -> str:
        return LEVEL_NAMES[self.level]

    @property
    def dominant_factor(self) -> str:
        factors = [("wind", self.wind_level), ("rain", self.rain_level),
                   ("snow", self.snow_level)]
        return max(factors, key=lambda f: f[1])[0]


def classify(wind_mph: float, rain_in_hr: float, snow_in_hr: float,
             load_lb: float) -> RiskResult:
    """Overall risk is the worst of wind (load-adjusted), rain and snow."""
    w = wind_risk(wind_mph, load_lb)
    r = rain_risk(rain_in_hr)
    s = snow_risk(snow_in_hr)
    return RiskResult(level=max(w, r, s), wind_level=w, rain_level=r,
                      snow_level=s)
