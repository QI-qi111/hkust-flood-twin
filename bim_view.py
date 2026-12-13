# bim_view.py — BIM 降级展示:入口属性表 + 局部三维线框(GIS 为主,BIM 作增强)
# 数据: data\walls_{prefix}.csv (x1,y1,x2,y2) 与 data\doors_{prefix}.csv (mark,level,x_m,y_m,...)
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from flood_model import RISK_COLORS
from translations import tr

DATA = Path(__file__).resolve().parent / "data"
LEVELS = {"UG4": "GF", "UG8": "GF", "UG9": "ugf"}
WALL_HEIGHT_M = 3.0
WALL_COLOR = "#9fb0a5"

ATTRIBUTE_COLUMNS = [
    "Entrance_ID", "door_type", "Door_Width_B", "Door_Height_m",
    "level_elev_m", "sill_m", "threshold_elev_m", "Delta_z", "Threshold_Status", "location_note",
]
ATTRIBUTE_LABEL_KEYS = {
    "Entrance_ID": "bim_col_id", "door_type": "bim_col_type", "Door_Width_B": "bim_col_width",
    "Door_Height_m": "bim_col_height", "level_elev_m": "bim_col_level_elev", "sill_m": "bim_col_sill",
    "threshold_elev_m": "bim_col_thr_elev", "Delta_z": "bim_col_dz",
    "Threshold_Status": "detail_thr_status", "location_note": "bim_col_loc",
}


def has_wireframe_data(buildings):
    """Return available (prefix, building_codes) pairs whose wall/door CAD CSVs exist and match."""
    present = set(str(b) for b in buildings)
    available = []
    for prefix, codes in (("ug4", ["UG4"]), ("ug89", ["UG8", "UG9"])):
        if any(c in present for c in codes):
            if (DATA / f"walls_{prefix}.csv").is_file() and (DATA / f"doors_{prefix}.csv").is_file():
                available.append((prefix, codes))
    return available


def _load_plan(prefix):
    walls = pd.read_csv(DATA / f"walls_{prefix}.csv")
    doors = pd.read_csv(DATA / f"doors_{prefix}.csv")
    return walls, doors


def door_local_points(model_doors, prefix, evaluated):
    """Match evaluated exterior doors to local model coordinates by mark + level."""
    points = []
    door_map = evaluated.set_index("Entrance_ID")
    for _, door in model_doors.iterrows():
        mark = int(door["mark"]) if pd.notna(door["mark"]) else None
        level = str(door["level"]).strip().lower()
        if mark is None:
            continue
        for entrance_id, row in door_map.iterrows():
            building = row["Building"]
            suffix = entrance_id.split("-")[-1]
            if str(suffix).isdigit() and int(suffix) == mark and LEVELS.get(building, "").lower() == level:
                risk = row["Risk_Level"]
                points.append({
                    "Entrance_ID": entrance_id,
                    "x": float(door["x_m"]),
                    "y": float(door["y_m"]),
                    "risk": risk if isinstance(risk, str) else "Undetermined",
                    "depth": row.get("Water_Depth_h"),
                })
    return pd.DataFrame(points)


def wireframe_3d(prefix, evaluated, lang="en"):
    """局部三维线框:墙体挤出到 3 m,外部门点按风险着色(模型内坐标)。"""
    walls, doors = _load_plan(prefix)
    points = door_local_points(doors, prefix, evaluated)
    xs, ys, zs = [], [], []
    for _, w in walls.iterrows():
        x1, y1, x2, y2 = float(w["x1"]), float(w["y1"]), float(w["x2"]), float(w["y2"])
        # 底边
        xs += [x1, x2, None]; ys += [y1, y2, None]; zs += [0, 0, None]
        # 顶边
        xs += [x1, x2, None]; ys += [y1, y2, None]; zs += [WALL_HEIGHT_M, WALL_HEIGHT_M, None]
        # 两条竖边
        xs += [x1, x1, None]; ys += [y1, y1, None]; zs += [0, WALL_HEIGHT_M, None]
        xs += [x2, x2, None]; ys += [y2, y2, None]; zs += [0, WALL_HEIGHT_M, None]

    fig = go.Figure()
    fig.add_trace(go.Scatter3d(
        x=xs, y=ys, z=zs, mode="lines", name=tr(lang, "bim_walls"),
        line=dict(color=WALL_COLOR, width=1), hoverinfo="skip",
    ))
    if len(points):
        risk_display = points["risk"].map({
            "Low": tr(lang, "risk_low"), "Medium": tr(lang, "risk_medium"),
            "High": tr(lang, "risk_high"), "Undetermined": tr(lang, "risk_undetermined"),
        })
        colors = points["risk"].map(RISK_COLORS)
        text = [f"{row['Entrance_ID']}<br>{risk_display.iloc[i]}" + (
            f"<br>h={row['depth']:.3f} m" if pd.notna(row["depth"]) else "")
            for i, row in points.iterrows()]
        fig.add_trace(go.Scatter3d(
            x=points["x"], y=points["y"], z=[0] * len(points), mode="markers",
            name=tr(lang, "bim_doors"),
            marker=dict(size=5, color=colors, line=dict(color="white", width=1)),
            text=text, hoverinfo="text",
        ))
    fig.update_layout(
        margin=dict(l=0, r=0, t=10, b=0), height=460,
        paper_bgcolor="white", showlegend=False,
        scene=dict(
            xaxis=dict(visible=False), yaxis=dict(visible=False), zaxis=dict(visible=False),
            aspectmode="data",
            camera=dict(eye=dict(x=1.5, y=1.5, z=1.1)),
        ),
    )
    return fig, len(points)


def bim_attribute_table(evaluated, lang="en", buildings=None):
    """入口属性表(BIM 导出属性),可选按楼栋过滤。"""
    source = evaluated
    if buildings is not None and "Building" in source.columns:
        source = source[source["Building"].isin(buildings)]
    table = source[[column for column in ATTRIBUTE_COLUMNS if column in source.columns]].copy()
    renamed = {}
    for column in table.columns:
        key = ATTRIBUTE_LABEL_KEYS.get(column)
        renamed[column] = tr(lang, key) if key else column
    table = table.rename(columns=renamed)
    return table.reset_index(drop=True)
