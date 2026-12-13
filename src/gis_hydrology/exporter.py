"""Standardized Site Package exporter (GeoJSON, CSV, Twin-compat Excel, Overlays, Manifest)."""

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import geopandas as gpd
import numpy as np
import pandas as pd
from PIL import Image
from pyproj import CRS
import rasterio
from rasterio import Affine
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from rasterio.warp import calculate_default_transform, transform_bounds

from .config import SiteConfig

logger = logging.getLogger("gis_hydrology")

BUILDING_FLOW_COLORS = [
    ("Lowest", "#267455"),
    ("Lower", "#78a955"),
    ("Moderate", "#dcba53"),
    ("Higher", "#e18049"),
    ("Highest", "#b63e38"),
]
MISSING_FLOW_COLOR = "#778391"

SLOPE_BREAKS = (5.0, 15.0, 30.0, 60.0)
SLOPE_COLORS = ("#d7edf0", "#a8cfdc", "#6ca1bd", "#476e9a", "#382b69")

CATCHMENT_BREAKS = (250.0, 1500.0, 5000.0, 20000.0)
CATCHMENT_COLORS = ("#d9f0ff", "#74c2e1", "#2b8cbe", "#08519c", "#49006a")

CANONICAL_ENTRANCE_COLS = [
    "door_id",
    "building_id",
    "level",
    "level_elev_m",
    "sill_m",
    "threshold_elev_m",
    "ground_elev_m",
    "dtm_ground_elev_m",
    "threshold_dz_m",
    "dz_source",
    "width_b_m",
    "height_m",
    "door_type",
    "door_category",
    "exterior",
    "is_elevated",
    "location_desc",
    "side",
    "x_proj",
    "y_proj",
    "lon",
    "lat",
    "catchment_area_m2",
    "catchment_area_mean_m2",
    "slope_mean",
    "slope_min",
    "data_quality_flag",
]


def _render_classified_overlay(
    raster_path: Path,
    out_png_path: Path,
    breaks: Tuple[float, ...],
    colors_hex: Tuple[str, ...],
    scale_factor: float = 1.0,
    min_visible_value: Optional[float] = None,
    alpha: int = 230,
    max_dim: int = 1200,
    resampling: Resampling = Resampling.average,
) -> Dict[str, Any]:
    out_png_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(raster_path) as src:
        nd = float(src.nodata) if src.nodata is not None else -9999.0
        base_transform, base_w, base_h = calculate_default_transform(
            src.crs, "EPSG:3857", src.width, src.height, *src.bounds
        )
        scale = min(1.0, float(max_dim) / max(base_w, base_h))
        out_w = max(1, round(base_w * scale))
        out_h = max(1, round(base_h * scale))
        out_transform = base_transform * Affine.scale(base_w / float(out_w), base_h / float(out_h))
        shape = (out_h, out_w)
        with WarpedVRT(
            src,
            crs="EPSG:3857",
            transform=out_transform,
            width=out_w,
            height=out_h,
            resampling=resampling,
            nodata=nd,
        ) as vrt:
            arr = vrt.read(1).astype(np.float64)
            bounds = list(transform_bounds(vrt.crs, "EPSG:4326", *vrt.bounds))

    valid = np.isfinite(arr) & ~np.isclose(arr, nd, rtol=0.0, atol=1e-5) & (arr >= 0)
    vals = arr * float(scale_factor)
    if min_visible_value is not None:
        valid &= vals >= float(min_visible_value)

    classes = np.searchsorted(breaks, vals[valid], side="right")
    palette = np.array(
        [[int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16), int(alpha)] for c in colors_hex],
        dtype=np.uint8,
    )
    rgba = np.zeros((*shape, 4), dtype=np.uint8)
    rgba[valid] = palette[classes]
    Image.fromarray(rgba, mode="RGBA").save(out_png_path, format="PNG")
    return {
        "file": str(out_png_path.name),
        "bounds_wgs84": [round(float(v), 7) for v in bounds],
        "size_px": [int(shape[1]), int(shape[0])],
    }


def _export_buildings(buildings_gdf: gpd.GeoDataFrame, site_dir: Path) -> Tuple[Path, Path]:
    bld = buildings_gdf.copy()
    flows = pd.to_numeric(bld["Flow_max"], errors="coerce").to_numpy(dtype=float)
    has_flow = np.isfinite(flows) & (flows > 0)
    percentiles = pd.Series(np.where(has_flow, flows, np.nan)).rank(method="max", pct=True) * 100.0

    log_flow = np.full(len(bld), np.nan)
    log_flow[has_flow] = np.log10(flows[has_flow])
    n_bands = len(BUILDING_FLOW_COLORS)
    breaks = np.linspace(log_flow[has_flow].min(), log_flow[has_flow].max(), n_bands + 1) if has_flow.any() else None
    ranks = np.searchsorted(breaks[1:-1], log_flow, side="right") if breaks is not None else None

    gpkg_df = gpd.GeoDataFrame(
        {
            "name": bld["building_name"].astype(str),
            "name:en": bld["building_name"].astype(str),
            "Flow_max": flows,
        },
        geometry=bld.geometry,
        crs=bld.crs,
    )
    gpkg_path = site_dir / "buildings_stats.gpkg"
    gpkg_df.to_file(gpkg_path, layer="buildings", driver="GPKG", engine="pyogrio")

    # Export WGS84 GeoJSON matching web frontend styling properties
    bld_wgs = bld.to_crs(CRS.from_epsg(4326))
    bands, fills, fill_rgbas, flow_strs, flow_pcts = [], [], [], [], []
    for i in range(len(bld_wgs)):
        if has_flow[i] and ranks is not None:
            band, hex_color = BUILDING_FLOW_COLORS[int(ranks[i])]
            flow_strs.append(f"{flows[i]:,.1f}")
            flow_pcts.append(round(float(percentiles.iloc[i]), 2))
        else:
            band, hex_color = "Unavailable", MISSING_FLOW_COLOR
            flow_strs.append("Unavailable")
            flow_pcts.append(None)
        bands.append(band)
        fills.append(hex_color)
        fill_rgbas.append([int(hex_color[1:3], 16), int(hex_color[3:5], 16), int(hex_color[5:7], 16), 185])

    geo_df = gpd.GeoDataFrame(
        {
            "name": bld_wgs["building_name"].astype(str),
            "flow": flow_strs,
            "flow_max": [float(v) if np.isfinite(v) else None for v in flows],
            "flow_percentile": flow_pcts,
            "band": bands,
            "fill": fills,
            "fill_rgba": fill_rgbas,
        },
        geometry=bld_wgs.geometry,
        crs=CRS.from_epsg(4326),
    )
    geojson_path = site_dir / "buildings.geojson"
    geojson_path.write_text(geo_df.to_json(drop_id=False), encoding="utf-8")
    return gpkg_path, geojson_path


def _export_entrances(entrances_gdf: gpd.GeoDataFrame, site_dir: Path, export_compat_xlsx: bool) -> Dict[str, Path]:
    paths: Dict[str, Path] = {}

    cols_present = [c for c in CANONICAL_ENTRANCE_COLS if c in entrances_gdf.columns]
    extra_cols = [c for c in entrances_gdf.columns if c not in cols_present and c != entrances_gdf.geometry.name]

    csv_df = pd.DataFrame(entrances_gdf[cols_present + extra_cols])
    csv_path = site_dir / "entrances.csv"
    csv_df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    paths["entrances_csv"] = csv_path

    ent_wgs = entrances_gdf.to_crs(CRS.from_epsg(4326))
    geo_df = gpd.GeoDataFrame(ent_wgs[cols_present], geometry=ent_wgs.geometry, crs=CRS.from_epsg(4326))
    geojson_path = site_dir / "entrances.geojson"
    geojson_path.write_text(geo_df.to_json(drop_id=False), encoding="utf-8")
    paths["entrances_geojson"] = geojson_path

    if export_compat_xlsx:
        compat = pd.DataFrame()
        compat["door_id"] = entrances_gdf["door_id"]
        compat["building"] = entrances_gdf["building_id"] if "building_id" in entrances_gdf else ""
        compat["level"] = entrances_gdf["level"] if "level" in entrances_gdf else ""
        compat["level_elev_m"] = entrances_gdf["level_elev_m"] if "level_elev_m" in entrances_gdf else np.nan
        compat["sill_m"] = entrances_gdf["sill_m"] if "sill_m" in entrances_gdf else np.nan
        compat["threshold_elev_m"] = entrances_gdf["threshold_elev_m"] if "threshold_elev_m" in entrances_gdf else np.nan
        if "ground_elev_m" in entrances_gdf:
            compat["ground_elev_m"] = entrances_gdf["ground_elev_m"].where(
                entrances_gdf["ground_elev_m"].notna(), entrances_gdf["dtm_ground_elev_m"]
            )
        else:
            compat["ground_elev_m"] = entrances_gdf["dtm_ground_elev_m"]
        compat["Δz_m"] = entrances_gdf["threshold_dz_m"] if "threshold_dz_m" in entrances_gdf else np.nan
        compat["dz_source"] = entrances_gdf["dz_source"] if "dz_source" in entrances_gdf else "site_package"
        compat["width_m"] = entrances_gdf["width_b_m"] if "width_b_m" in entrances_gdf else np.nan
        compat["height_m"] = entrances_gdf["height_m"] if "height_m" in entrances_gdf else np.nan
        compat["door_type"] = entrances_gdf["door_type"] if "door_type" in entrances_gdf else ""
        compat["exterior"] = "yes"
        compat["x_m"] = entrances_gdf["x_proj"]
        compat["y_m"] = entrances_gdf["y_proj"]
        compat["location_note"] = entrances_gdf["location_desc"] if "location_desc" in entrances_gdf else ""
        compat["A_max_m2"] = entrances_gdf["catchment_area_m2"]
        compat["S_mean"] = entrances_gdf["slope_mean"]
        compat["data_quality_flag"] = entrances_gdf["data_quality_flag"]

        xlsx_path = site_dir / "entrances_twin_compat.xlsx"
        with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
            compat.to_excel(writer, sheet_name="Doors", index=False)
        paths["entrances_twin_compat_xlsx"] = xlsx_path

    return paths


def _run_cross_validation(config: SiteConfig, entrances_gdf: gpd.GeoDataFrame, site_dir: Path) -> Optional[Dict[str, Any]]:
    compare_map = config.entrances.reference_compare_cols
    if not compare_map:
        return None

    metrics: Dict[str, Any] = {}
    for computed_col, ref_col in compare_map.items():
        if computed_col not in entrances_gdf.columns or ref_col not in entrances_gdf.columns:
            continue
        comp = pd.to_numeric(entrances_gdf[computed_col], errors="coerce")
        ref = pd.to_numeric(entrances_gdf[ref_col], errors="coerce")
        valid = comp.notna() & ref.notna() & np.isfinite(comp) & np.isfinite(ref)
        if not valid.any():
            continue
        c_vals = comp[valid].to_numpy(dtype=float)
        r_vals = ref[valid].to_numpy(dtype=float)
        corr = float(np.corrcoef(c_vals, r_vals)[0, 1]) if len(c_vals) > 1 and np.std(c_vals) > 0 and np.std(r_vals) > 0 else None
        mae = float(np.mean(np.abs(c_vals - r_vals)))
        pos = r_vals > 0
        med_rel_pct = float(np.median(np.abs(c_vals[pos] - r_vals[pos]) / r_vals[pos]) * 100.0) if np.any(pos) else None
        metrics[f"{computed_col}_vs_{ref_col}"] = {
            "n": int(len(c_vals)),
            "pearson_r": round(corr, 5) if corr is not None else None,
            "mae": round(mae, 4),
            "median_rel_diff_pct": round(med_rel_pct, 2) if med_rel_pct is not None else None,
            "computed_max": round(float(np.max(c_vals)), 4),
            "reference_max": round(float(np.max(r_vals)), 4),
        }

    if not metrics:
        return None

    top_rows = (
        entrances_gdf.sort_values("catchment_area_m2", ascending=False)
        .head(10)[["door_id", "catchment_area_m2", *[c for c in compare_map.values() if c in entrances_gdf.columns], "slope_mean"]]
        .to_dict(orient="records")
    )
    summary = {"metrics": metrics, "top10_catchment_doors": top_rows}
    val_path = site_dir / "validation_summary.json"
    val_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(f"Cross-validation summary -> {val_path.name}: {metrics}")
    return summary


def export_site_package(
    config: SiteConfig,
    site_dir: Path,
    mode: str,
    target_crs: CRS,
    dtm_path: Path,
    catchment_path: Path,
    slope_decimal_path: Path,
    slope_percent_path: Optional[Path],
    buildings_gdf: gpd.GeoDataFrame,
    entrances_gdf: gpd.GeoDataFrame,
) -> Dict[str, Any]:
    """Export complete Site Package including GeoJSON, CSV, Excel compat, overlays, and manifest.json."""
    b_gpkg, b_geojson = _export_buildings(buildings_gdf, site_dir)
    ent_paths = _export_entrances(entrances_gdf, site_dir, config.export.export_twin_compat_xlsx)

    overlays_meta: Dict[str, Any] = {}
    if config.export.export_overlays:
        ov_dir = site_dir / "overlays"
        overlays_meta["catchment"] = _render_classified_overlay(
            raster_path=catchment_path,
            out_png_path=ov_dir / "catchment_overlay.png",
            breaks=CATCHMENT_BREAKS,
            colors_hex=CATCHMENT_COLORS,
            scale_factor=1.0,
            min_visible_value=50.0,
            alpha=215,
            max_dim=config.export.overlay_max_dim,
            resampling=Resampling.max,
        )
        slope_ov_src = slope_percent_path if (slope_percent_path and slope_percent_path.exists()) else slope_decimal_path
        slope_scale = 1.0 if (slope_percent_path and slope_percent_path.exists()) else 100.0
        overlays_meta["slope"] = _render_classified_overlay(
            raster_path=slope_ov_src,
            out_png_path=ov_dir / "slope_overlay.png",
            breaks=SLOPE_BREAKS,
            colors_hex=SLOPE_COLORS,
            scale_factor=slope_scale,
            min_visible_value=None,
            alpha=200,
            max_dim=config.export.overlay_max_dim,
            resampling=Resampling.average,
        )

    with rasterio.open(catchment_path) as src:
        res_x = abs(float(src.transform.a))
        res_y = abs(float(src.transform.e))

    lons = entrances_gdf["lon"].astype(float)
    lats = entrances_gdf["lat"].astype(float)
    bbox_wgs84 = [
        round(float(lons.min()), 7),
        round(float(lats.min()), 7),
        round(float(lons.max()), 7),
        round(float(lats.max()), 7),
    ]
    center_wgs84 = [
        round(float(lons.median()), 7),
        round(float(lats.median()), 7),
    ]

    def _rel(p: Optional[Path]) -> Optional[str]:
        if p is None:
            return None
        try:
            return p.resolve().relative_to(site_dir.resolve()).as_posix()
        except ValueError:
            return str(p.resolve())

    building_ids: List[str] = []
    if "building_id" in entrances_gdf.columns:
        building_ids = sorted(entrances_gdf["building_id"].dropna().astype(str).unique().tolist())

    epsg_code = target_crs.to_epsg()
    crs_label = f"EPSG:{epsg_code}" if epsg_code else (target_crs.name or target_crs.to_string())

    manifest: Dict[str, Any] = {
        "schema_version": "1.0",
        "site_id": config.site.site_id,
        "site_name": config.site.site_name,
        "description": config.site.description,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "pipeline_mode": mode,
        "projected_crs": crs_label,
        "projected_epsg": epsg_code,
        "dtm_resolution_m": [round(res_x, 4), round(res_y, 4)],
        "center_wgs84": {"lon": center_wgs84[0], "lat": center_wgs84[1]},
        "bbox_wgs84": bbox_wgs84,
        "door_count": int(len(entrances_gdf)),
        "building_count": int(len(buildings_gdf)),
        "entrance_buildings": building_ids,
        "building_name_map": config.buildings.building_name_map,
        "hydrology_params": {
            "min_slope": config.hydrology.min_slope,
            "building_burn_height_m": config.hydrology.building_burn_height_m,
            "breach_method": config.hydrology.breach_method,
            "breach_dist_m": config.hydrology.breach_dist_m,
            "flow_algorithm": config.hydrology.flow_algorithm,
            "entrance_buffer_radius_m": config.hydrology.entrance_buffer_radius_m,
        },
        "files": {
            "entrances_geojson": _rel(ent_paths["entrances_geojson"]),
            "entrances_csv": _rel(ent_paths["entrances_csv"]),
            "entrances_twin_compat_xlsx": _rel(ent_paths.get("entrances_twin_compat_xlsx")),
            "buildings_geojson": _rel(b_geojson),
            "buildings_stats_gpkg": _rel(b_gpkg),
            "dtm_raster": _rel(dtm_path),
            "catchment_raster": _rel(catchment_path),
            "slope_decimal_raster": _rel(slope_decimal_path),
            "slope_percent_raster": _rel(slope_percent_path),
        },
        "overlays": overlays_meta,
    }

    val_summary = _run_cross_validation(config, entrances_gdf, site_dir)
    if val_summary is not None:
        manifest["validation_summary"] = val_summary["metrics"]

    manifest_path = site_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(f"Exported Site Package manifest -> {manifest_path}")
    return manifest
