"""Entrance-scale runoff, drainage, and Manning screening."""

from dataclasses import dataclass
from typing import Optional

import numpy as np


RAINFALL = {
    "A": ("Red rain threshold", 50, 1),
    "B": ("Black rain threshold", 70, 1),
    "C": ("Stress test", 150, 1),
    "D": ("50-year rural drain reference", 134, None),
}
RUNOFF_COEFFICIENTS = [round(value / 100, 2) for value in range(80, 96)] + [1.0]
OPEN_RATIOS = [1.0, 0.75, 0.50, 0.25, 0.0]
ROUGHNESS = {
    "Paved walkway": 0.013,
    "Concrete drain": 0.015,
    "Rough natural path": 0.030,
}
RISK_COLORS = {"Low": "#3d8b73", "Medium": "#d59638", "High": "#c54d43", "Undetermined": "#778391"}
MODEL_VERSION = "Screening 1.1"
REFERENCE_RAIN_MM_H = 50
REFERENCE_RUNOFF_C = 0.90
DEFAULT_WIDTH_M = 0.90
DEFAULT_SLOPE = 0.05
FLOW_CONVERSION = 3_600_000


@dataclass(frozen=True)
class Scenario:
    rainfall_code: str
    open_ratio: float
    barrier_m: float
    runoff_c: float
    manning_n: float
    rainfall_mm_h: Optional[float] = None


def effective_runoff(entrance_ids, uniform_c, subareas=None):
    """Use the scenario-wide C unless an entrance has supplied subarea inputs.

    Optional subareas have Entrance_ID, Area_m2 and Runoff_C columns.
    """
    if subareas is None:
        return np.full(len(entrance_ids), uniform_c)
    inputs = subareas[["Entrance_ID", "Area_m2", "Runoff_C"]].copy()
    areas = inputs["Area_m2"]
    coefficients = inputs["Runoff_C"]
    if not (np.isfinite(areas) & (areas > 0) & coefficients.between(0, 1)).all():
        raise ValueError("Runoff subareas need positive areas and coefficients between 0 and 1.")
    totals = inputs.assign(weighted_area=areas * coefficients).groupby("Entrance_ID")[["Area_m2", "weighted_area"]].sum()
    weighted_c = totals["weighted_area"] / totals["Area_m2"]
    return entrance_ids.map(weighted_c).fillna(uniform_c).to_numpy(dtype=float)


def drainage_capacity(doors):
    # Screening assumption: a clean inlet drains precisely the runoff from its
    # own catchment at 50 mm/h and C_eff 0.90. Field-rated capacities can replace
    # this estimate per entrance via the optional Qd_cap_field_m3_s column.
    estimate = REFERENCE_RUNOFF_C * REFERENCE_RAIN_MM_H * doors["Catchment_Area_A"] / FLOW_CONVERSION
    if "Qd_cap_field_m3_s" not in doors:
        return estimate
    field = doors["Qd_cap_field_m3_s"]
    return field.where(np.isfinite(field) & (field >= 0), estimate)


def manning_depth(flow, width, slope, n):
    """Approximate steady, uniform flow in a rectangular approach section."""
    # One-dimensional screening assumption: use the door width for the section.
    # Rearrange Q = sqrt(S)/n * (w*h) * (w*h/(w+2*h))**(2/3)
    # so that h on the right appears only in the wetted perimeter.
    coefficient = flow * n / (width * np.sqrt(slope))
    depth = np.full_like(coefficient, 0.01, dtype=float)
    for _ in range(5):
        depth = (coefficient * (1 + 2 * depth / width) ** (2 / 3)) ** (3 / 5)
    return np.where(depth < 0.001, 0.0, depth)


def calculate(doors, scenario, subareas=None):
    result = doors.copy()
    result["Rainfall_Scenario"] = scenario.rainfall_code
    if scenario.rainfall_code == "Manual":
        rain, duration = scenario.rainfall_mm_h, None
        if rain is None or not np.isfinite(rain) or rain < 0:
            raise ValueError("Manual rainfall must be a finite, nonnegative intensity in mm/h.")
    else:
        _, rain, duration = RAINFALL[scenario.rainfall_code]
    result["Rainfall_i"] = rain
    result["Rainfall_Duration_h"] = duration
    result["Inlet_Open_Ratio"] = scenario.open_ratio
    result["Runoff_C"] = effective_runoff(result["Entrance_ID"], scenario.runoff_c, subareas)
    result["Manning_n"] = scenario.manning_n
    result["Barrier_Height_m"] = scenario.barrier_m
    result["Model_Version"] = MODEL_VERSION

    width = result["Door_Width_B"]
    width_valid = np.isfinite(width) & (width > 0)
    result["Flow_Width_m"] = width.where(width_valid, DEFAULT_WIDTH_M)
    result["Width_Source"] = np.where(width_valid, "Door width", "0.90 m fallback")
    slope = result["Slope_S_sampled"]
    # A positive slope above 1 m/m is beyond this entrance screening range.
    slope_valid = np.isfinite(slope) & (slope > 0) & (slope <= 1)
    result["Slope_S"] = slope.where(slope_valid, DEFAULT_SLOPE)
    result["Slope_Source"] = np.where(slope_valid, "S_mean within 2 m", "0.05 m/m fallback")

    result["Qp_m3_s"] = result["Runoff_C"] * rain * result["Catchment_Area_A"] / FLOW_CONVERSION
    result["Qd_cap_m3_s"] = drainage_capacity(result)
    result["Qd_eff_m3_s"] = scenario.open_ratio * result["Qd_cap_m3_s"]
    result["Qnet_m3_s"] = (result["Qp_m3_s"] - result["Qd_eff_m3_s"]).clip(lower=0)
    result["Water_Depth_h"] = manning_depth(
        result["Qnet_m3_s"].to_numpy(), result["Flow_Width_m"].to_numpy(),
        result["Slope_S"].to_numpy(), scenario.manning_n,
    )
    result["Protection_Height_Hs"] = result["Delta_z"] + scenario.barrier_m
    depth = result["Water_Depth_h"]
    protection = result["Protection_Height_Hs"]
    result["Freeboard"] = protection - depth
    result["Exceedance_m"] = (-result["Freeboard"]).clip(lower=0)
    result["Risk_Level"] = np.select(
        [depth.isna() | protection.isna(), depth >= protection,
         (depth < 0.80 * protection) & (result["Freeboard"] >= 0.10)],
        ["Undetermined", "High", "Low"],
        default="Medium",
    )
    result["Drainage_Status"] = (
        "Normal" if scenario.open_ratio >= 0.75 else
        "Maintenance" if scenario.open_ratio >= 0.40 else "Blocked"
    )
    return result
