"""Read existing campus files and sample rasters at the registered door points."""

from base64 import b64encode
from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from PIL import Image
from pyogrio.raw import read
from pyproj import CRS, Transformer
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds
from shapely import wkb
from shapely.geometry import mapping
from shapely.ops import transform

DATA = Path(__file__).resolve().parent / "data"
MASTER = DATA / "UG_doors_master_filled.xlsx"
GIS = DATA / "DTM_2020_TIFF" / "DTM_2020_TIFF"
CATCHMENT = GIS / "07_Catchment_Area_A_m2.tif"
SLOPE = GIS / "03_Slope_Percent.tif"
BUILDINGS = GIS / "分区统计（水量排名）.gpkg"
PROJECTED_CRS = 2326
WGS84 = 4326
BUILDING_FLOW_COLORS = [
    ("Lowest", "#267455"),
    ("Lower", "#78a955"),
    ("Moderate", "#dcba53"),
    ("Higher", "#e18049"),
    ("Highest", "#b63e38"),
]
DOOR_BUILDING_NAMES = {
    "UG4": "Undergraduate Hall IV",
    "UG8": "Undergraduate Hall VIII",
    "UG9": "Undergraduate Hall IX",
}
SLOPE_BREAKS = (5, 15, 30, 60)
SLOPE_COLORS = ("#d7edf0", "#a8cfdc", "#6ca1bd", "#476e9a", "#382b69")
MISSING_FLOW_COLOR = "#778391"
DEFAULT_CATCHMENT_M2 = 200.0
CATCHMENT_FALLBACK_SOURCE = "200 m² fallback"
AMAX_RADIUS_M = 2.0
CATCHMENT_SAMPLE_SOURCE = "A_max within 2 m"


def _sample_raster_circle(path, doors, radius_m, stat):
    """Aggregate raster cells whose centers lie within radius_m of each door.

    stat is "max" (team's A_max convention) or "mean" (team's S_mean convention).
    Both match the member pinning tool (~2 m circle, about 50 cells on the 0.5 m grid).
    """
    located = doors[["x_m", "y_m"]].dropna()
    result = pd.Series(np.nan, index=doors.index, dtype=float)
    with rasterio.open(path) as raster:
        if raster.crs is None or raster.crs.to_epsg() != PROJECTED_CRS:
            raise ValueError(f"{path.name} must use EPSG:{PROJECTED_CRS}.")
        res = abs(raster.transform.a)
        half = int(np.ceil(radius_m / res)) + 1
        for index, (x, y) in zip(located.index, located.itertuples(index=False, name=None)):
            row, col = raster.index(x, y)
            window = rasterio.windows.Window(col - half, row - half, 2 * half + 1, 2 * half + 1)
            values = raster.read(1, window=window).astype(float)
            if raster.nodata is not None:
                values[values == raster.nodata] = np.nan
            rows, cols = np.mgrid[0:values.shape[0], 0:values.shape[1]]
            xs = (cols - half) * res
            ys = (rows - half) * res
            inside = np.hypot(xs, ys) <= radius_m + 1e-9
            aggregate = np.nanmax if stat == "max" else np.nanmean
            value = aggregate(np.where(inside, values, np.nan))
            result.loc[index] = value if np.isfinite(value) else np.nan
    return result.where(np.isfinite(result))


def load_entrances(master=MASTER, catchment=CATCHMENT, slope=SLOPE):
    with pd.ExcelFile(master, engine="openpyxl") as workbook:
        # The delivered filled workbook uses Sheet1. Accept Doors for future revisions.
        if "Doors" in workbook.sheet_names:
            sheet = "Doors"
        elif len(workbook.sheet_names) == 1:
            sheet = workbook.sheet_names[0]
        else:
            raise ValueError("The master workbook needs a Doors sheet.")
        table = workbook.parse(sheet_name=sheet, dtype={"door_id": "string"})

    table.columns = [str(name).split("\n", 1)[0].strip() for name in table]
    required = {
        "door_id", "building", "level", "exterior", "width_m", "height_m",
        "Δz_m", "threshold_elev_m", "x_m", "y_m",
    }
    missing = required.difference(table.columns)
    if missing:
        raise ValueError(f"Missing entrance columns: {', '.join(sorted(missing))}")

    exterior = table["exterior"].astype("string").str.strip().str.casefold().eq("yes")
    doors = table.loc[exterior.fillna(False)].reset_index(drop=True)
    doors = doors.rename(columns={
        "door_id": "Entrance_ID", "building": "Building", "level": "Level",
        "width_m": "Door_Width_B", "height_m": "Door_Height_m", "Δz_m": "Delta_z",
    })
    ids = doors["Entrance_ID"].str.strip()
    if ids.isna().any() or ids.eq("").any() or ids.duplicated().any():
        raise ValueError("Exterior entrances must have unique and nonempty door IDs.")
    doors["Entrance_ID"] = ids
    doors["Building"] = doors["Building"].astype("string").str.strip().str.upper().fillna("Unspecified")
    doors["Level"] = doors["Level"].astype("string").str.strip().str.upper().fillna("Unspecified")

    for column in ("Door_Width_B", "Door_Height_m", "Delta_z", "threshold_elev_m", "x_m", "y_m"):
        values = pd.to_numeric(doors[column], errors="coerce").astype(float)
        doors[column] = values.where(np.isfinite(values))

    # Δz comes from the team's per-door field table (UG外门门槛高差_逐门表,
    # tape-verified). The 14 elevated-walkway doors use assumed values from the
    # member master, tagged dz_source="assumed".
    measured = doors["Delta_z"].notna()
    assumed = (
        doors["dz_source"].astype("string").str.strip().str.casefold().eq("assumed").fillna(False)
    )
    doors["Threshold_Status"] = np.select(
        [assumed, measured],
        ["Assumed (member master)", "Field measured"],
        default="Pending measurement",
    )
    doors["Threshold_Source"] = np.select(
        [assumed, measured],
        ["Assumed · not field-checked", "Per-door field table"],
        default="Pending measurement",
    )

    area = _sample_raster_circle(catchment, doors, AMAX_RADIUS_M, "max")
    valid_area = area.gt(0)
    doors["Catchment_Area_A_sampled"] = area
    doors["Catchment_Area_A"] = area.where(valid_area, DEFAULT_CATCHMENT_M2)
    doors["Catchment_Source"] = np.where(valid_area, CATCHMENT_SAMPLE_SOURCE, CATCHMENT_FALLBACK_SOURCE)
    # SLOPE is 03_Slope_Percent.tif (percent): S_mean within the same circle, then /100 for the model.
    doors["Slope_S_sampled"] = _sample_raster_circle(slope, doors, AMAX_RADIUS_M, "mean") / 100
    to_wgs84 = Transformer.from_crs(PROJECTED_CRS, WGS84, always_xy=True)
    doors["lon"], doors["lat"] = to_wgs84.transform(doors["x_m"].to_numpy(), doors["y_m"].to_numpy())
    return doors


def load_building_layer(path=BUILDINGS):
    """Convert the existing GeoPackage polygons to GeoJSON for the browser."""
    metadata, ids, geometries, columns = read(
        path, layer="f", columns=["name:en", "name", "Flow_max"], return_fids=True,
    )
    if not metadata["crs"] or CRS.from_user_input(metadata["crs"]).to_epsg() != PROJECTED_CRS:
        raise ValueError(f"The building layer must use EPSG:{PROJECTED_CRS}.")
    attributes = dict(zip(metadata["fields"], columns))
    flows = pd.to_numeric(pd.Series(attributes["Flow_max"]), errors="coerce").to_numpy(dtype=float)
    polygons = [wkb.loads(geometry) if geometry is not None else None for geometry in geometries]
    has_polygon = np.array([polygon is not None and not polygon.is_empty for polygon in polygons], dtype=bool)
    has_flow = has_polygon & np.isfinite(flows) & (flows > 0)
    percentiles = pd.Series(np.where(has_flow, flows, np.nan)).rank(method="max", pct=True) * 100
    log_flow = np.full(len(ids), np.nan)
    log_flow[has_flow] = np.log10(flows[has_flow])
    count = len(BUILDING_FLOW_COLORS)
    breaks = np.linspace(log_flow[has_flow].min(), log_flow[has_flow].max(), count + 1) if has_flow.any() else None
    rank = np.searchsorted(breaks[1:-1], log_flow, side="right") if breaks is not None else None
    to_wgs84 = Transformer.from_crs(PROJECTED_CRS, WGS84, always_xy=True)
    features = []
    for index, (fid, polygon) in enumerate(zip(ids, polygons)):
        if not has_polygon[index]:
            continue
        if has_flow[index]:
            label, color = BUILDING_FLOW_COLORS[rank[index]]
        else:
            label, color = "Unavailable", MISSING_FLOW_COLOR
        name = attributes["name:en"][index] or attributes["name"][index] or f"Building {fid}"
        features.append({
            "type": "Feature",
            "id": str(fid),
            "properties": {
                "name": name,
                "flow": f"{flows[index]:,.1f}" if has_flow[index] else "Unavailable",
                "flow_max": float(flows[index]) if has_flow[index] else None,
                "flow_percentile": float(percentiles.iloc[index]) if has_flow[index] else None,
                "band": label,
                "fill": color,
                "fill_rgba": [int(color[offset:offset + 2], 16) for offset in (1, 3, 5)] + [185],
            },
            "geometry": mapping(transform(to_wgs84.transform, polygon)),
        })
    return {"type": "FeatureCollection", "features": features}, breaks


def attach_building_flow(doors, footprints):
    """Join known hall names from the register to unique named GIS footprints."""
    candidates = pd.DataFrame(
        [feature["properties"] for feature in footprints["features"]],
        columns=["name", "flow_max", "flow_percentile"],
    ).drop_duplicates(subset="name", keep=False).set_index("name")
    hall_names = doors["Building"].map(DOOR_BUILDING_NAMES)
    return doors.assign(
        Building_Flow_max=hall_names.map(candidates["flow_max"]).astype(float),
        Building_Flow_Percentile=hall_names.map(candidates["flow_percentile"]).astype(float),
    )


def load_slope_overlay(path=SLOPE):
    """Build a bounded Web Mercator preview from the percent-slope raster."""
    with rasterio.open(path) as raster:
        if raster.crs is None or raster.crs.to_epsg() != PROJECTED_CRS:
            raise ValueError(f"{path.name} must use EPSG:{PROJECTED_CRS}.")
        with WarpedVRT(raster, crs="EPSG:3857", resampling=Resampling.average) as projected:
            scale = min(1, 900 / max(projected.width, projected.height))
            shape = (max(1, round(projected.height * scale)), max(1, round(projected.width * scale)))
            values = projected.read(1, out_shape=shape, masked=True, resampling=Resampling.average)
            bounds = transform_bounds(projected.crs, f"EPSG:{WGS84}", *projected.bounds)

    valid = ~np.ma.getmaskarray(values) & np.isfinite(values.data) & (values.data >= 0)
    classes = np.searchsorted(SLOPE_BREAKS, values.data[valid], side="right")
    palette = np.array([
        [int(color[offset:offset + 2], 16) for offset in (1, 3, 5)] + [255]
        for color in SLOPE_COLORS
    ], dtype=np.uint8)
    colors = np.zeros((*shape, 4), dtype=np.uint8)
    colors[valid] = palette[classes]
    output = BytesIO()
    Image.fromarray(colors).save(output, format="PNG")
    return {"image": "data:image/png;base64," + b64encode(output.getvalue()).decode("ascii"), "bounds": bounds}
