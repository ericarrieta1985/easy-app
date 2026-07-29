from __future__ import annotations

from datetime import date


def calculate_fte_months(
    start: date,
    end: date,
    hours_per_week: float,
    standard_hours_per_week: float = 40.0,
) -> float:
    """
    Calculate Full-Time Equivalent months between two dates.

    Example: 20 hrs/week from 2022-01-01 to 2023-01-01 => 6.0 FTE months
    (12 calendar months at 50% FTE).
    """
    if end <= start:
        return 0.0
    if hours_per_week <= 0 or standard_hours_per_week <= 0:
        return 0.0

    fte_fraction = hours_per_week / standard_hours_per_week
    total_days = (end - start).days
    calendar_months = total_days / 30.4375  # average days per month
    return round(calendar_months * fte_fraction, 2)
