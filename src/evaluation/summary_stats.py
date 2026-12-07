"""Small-sample summaries used by the reproducible benchmark command."""

from __future__ import annotations

import numpy as np


_T95 = {
    1: 12.706,
    2: 4.303,
    3: 3.182,
    4: 2.776,
    5: 2.571,
    6: 2.447,
    7: 2.365,
    8: 2.306,
    9: 2.262,
    10: 2.228,
    11: 2.201,
    12: 2.179,
    15: 2.131,
    20: 2.086,
    24: 2.064,
    30: 2.042,
    40: 2.021,
    60: 2.000,
    120: 1.980,
}


def t_critical_95(degrees_of_freedom: int) -> float:
    """Two-sided 95% Student-t critical value. Wider tabulated df is used when exact df is missing."""
    if degrees_of_freedom < 1:
        return _T95[1]
    if degrees_of_freedom > 120:
        return 1.960
    eligible = [df for df in _T95 if df <= degrees_of_freedom]
    return _T95[max(eligible)]


def summarize(values, digits: int = 3) -> dict:
    array = np.asarray(list(values), dtype=np.float64)
    count = int(array.size)
    if count == 0:
        raise ValueError("summary requires at least one value")
    mean = float(np.mean(array))
    if count == 1:
        return {
            "n": 1,
            "mean": round(mean, digits),
            "std": 0.0,
            "ci95_low": round(mean, digits),
            "ci95_high": round(mean, digits),
        }
    std = float(np.std(array, ddof=1))
    half_width = t_critical_95(count - 1) * std / np.sqrt(count)
    return {
        "n": count,
        "mean": round(mean, digits),
        "std": round(std, digits),
        "ci95_low": round(mean - half_width, digits),
        "ci95_high": round(mean + half_width, digits),
    }


def wrapped_angle_delta(predicted: np.ndarray, truth: np.ndarray) -> np.ndarray:
    return np.arctan2(np.sin(predicted - truth), np.cos(predicted - truth))
