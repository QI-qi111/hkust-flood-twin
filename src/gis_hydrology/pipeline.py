"""Core site-agnostic GIS hydrology processing steps (pure Python + WhiteboxTools)."""

from contextlib import ExitStack
import logging
import math
import os
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Tuple

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import CRS, Transformer
import rasterio
from rasterio.features import rasterize
from rasterio.merge import merge as rasterio_merge
from rasterio.vrt import WarpedVRT
from rasterio.warp import Resampling
from rasterstats import zonal_stats
from shapely.geometry import box

from .adapters import (
    discover_dtm_files,
    load_buildings_gdf,
    load_entrances_gdf,
    merge_bim_attributes,
    resolve_source_crs,
    resolve_target_crs,
)
from .config import HydrologyConfig, SiteConfig

logger = logging.getLogger("gis_hydrology")


def _ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def _sanitize_array(arr: np.ndarray, src_nodata: Optional[float], dst_nodata: float, min_valid_elev: Optional[float] = None) -> np.ndarray:
    out = arr.astype(np.float32, copy=True)
    bad = ~np.isfinite(out) | (np.abs(out) > 1e20)
    if src_nodata is not None and np.isfinite(src_nodata):
        bad |= np.isclose(out, float(src_nodata), rtol=0.0, atol=1e-5)
    if min_valid_elev is not None:
        bad |= out < float(min_valid_elev)
    out[bad] = np.float32(dst_nodata)
    return out


def merge_and_standardize_dtm(
    dtm_files: List[Path],
    out_path: Path,
    target_crs: CRS,
    fallback_crs: Optional[str],
    nodata: float = -9999.0,
    min_valid_elev: Optional[float] = None,
) -> Path:
    """Merge multi-tile DTMs into a single Float32 projected GeoTIFF with standardized NoData."""
    t0 = time.perf_counter()
    _ensure_dir(out_path.parent)

    with ExitStack() as stack:
        sources = []
        raw_nodatas = []
        for path in dtm_files:
            src = stack.enter_context(rasterio.open(path))
            raw_nodatas.append(src.nodata)
            src_crs = CRS.from_user_input(src.crs) if src.crs is not None else resolve_source_crs(path, fallback_crs)
            if src_crs != target_crs or src.crs is None:
                vrt = stack.enter_context(
                    WarpedVRT(
                        src,
                        src_crs=src_crs,
                        crs=target_crs,
                        resampling=Resampling.bilinear,
                    )
                )
                sources.append(vrt)
            else:
                sources.append(src)

        merged, out_transform = rasterio_merge(sources)

    band = merged[0]
    src_nd = next((nd for nd in raw_nodatas if nd is not None and np.isfinite(nd)), None)
    clean = _sanitize_array(band, src_nd, nodata, min_valid_elev=min_valid_elev)

    profile = {
        "driver": "GTiff",
        "height": clean.shape[0],
        "width": clean.shape[1],
        "count": 1,
        "dtype": "float32",
        "crs": target_crs,
        "transform": out_transform,
        "nodata": float(nodata),
        "compress": "lzw",
        "tiled": True,
        "BIGTIFF": "IF_SAFER",
    }
    with rasterio.open(out_path, "w", **profile) as dst:
        dst.write(clean, 1)

    valid_pct = 100.0 * float(np.sum(clean != np.float32(nodata))) / float(clean.size)
    logger.info(
        f"[Step 1/6] Merged {len(dtm_files)} DTM tile(s) -> {out_path.name} "
        f"({clean.shape[1]}x{clean.shape[0]}, CRS={target_crs.to_string()}, valid={valid_pct:.1f}%, {time.perf_counter()-t0:.2f}s)"
    )
    return out_path


def compute_bare_earth_slope(
    dtm_path: Path,
    out_slope_decimal_path: Path,
    out_slope_percent_path: Path,
    min_slope: float = 0.005,
) -> Tuple[Path, Path]:
    """Compute Horn 3x3 bare-earth slope BEFORE building burn-in, with min_slope floor on decimal slope."""
    t0 = time.perf_counter()
    _ensure_dir(out_slope_decimal_path.parent)
    _ensure_dir(out_slope_percent_path.parent)

    with rasterio.open(dtm_path) as src:
        z = src.read(1).astype(np.float64)
        nodata = float(src.nodata) if src.nodata is not None else -9999.0
        profile = src.profile.copy()
        res_x = abs(float(src.transform.a))
        res_y = abs(float(src.transform.e))

    valid = np.isfinite(z) & ~np.isclose(z, nodata, rtol=0.0, atol=1e-5) & (np.abs(z) < 1e20)
    z_pad = np.pad(z, 1, mode="edge")
    v_pad = np.pad(valid, 1, mode="constant", constant_values=False)

    # 3x3 neighborhood slices
    nw, n, ne = z_pad[:-2, :-2], z_pad[:-2, 1:-1], z_pad[:-2, 2:]
    w, c, e = z_pad[1:-1, :-2], z_pad[1:-1, 1:-1], z_pad[1:-1, 2:]
    sw, s, se = z_pad[2:, :-2], z_pad[2:, 1:-1], z_pad[2:, 2:]

    vnw, vn, vne = v_pad[:-2, :-2], v_pad[:-2, 1:-1], v_pad[:-2, 2:]
    vw, vc, ve = v_pad[1:-1, :-2], v_pad[1:-1, 1:-1], v_pad[1:-1, 2:]
    vsw, vs, vse = v_pad[2:, :-2], v_pad[2:, 1:-1], v_pad[2:, 2:]

    all_3x3 = vc & vnw & vn & vne & vw & ve & vsw & vs & vse

    dz_dx = np.zeros_like(c, dtype=np.float64)
    dz_dy = np.zeros_like(c, dtype=np.float64)

    dz_dx[all_3x3] = ((ne + 2.0 * e + se) - (nw + 2.0 * w + sw))[all_3x3] / (8.0 * res_x)
    dz_dy[all_3x3] = ((sw + 2.0 * s + se) - (nw + 2.0 * n + ne))[all_3x3] / (8.0 * res_y)

    # Edge-safe fallback where center is valid but a 3x3 neighbor is nodata
    edge_valid = vc & ~all_3x3
    if np.any(edge_valid):
        both_x = edge_valid & vw & ve
        right_x = edge_valid & ~vw & ve
        left_x = edge_valid & vw & ~ve
        dz_dx[both_x] = (e[both_x] - w[both_x]) / (2.0 * res_x)
        dz_dx[right_x] = (e[right_x] - c[right_x]) / res_x
        dz_dx[left_x] = (c[left_x] - w[left_x]) / res_x

        both_y = edge_valid & vn & vs
        down_y = edge_valid & ~vn & vs
        up_y = edge_valid & vn & ~vs
        dz_dy[both_y] = (s[both_y] - n[both_y]) / (2.0 * res_y)
        dz_dy[down_y] = (s[down_y] - c[down_y]) / res_y
        dz_dy[up_y] = (c[up_y] - n[up_y]) / res_y

    slope_tan = np.hypot(dz_dx, dz_dy)
    slope_dec = np.full(z.shape, np.float32(nodata), dtype=np.float32)
    slope_pct = np.full(z.shape, np.float32(nodata), dtype=np.float32)

    slope_dec[valid] = np.maximum(slope_tan[valid], float(min_slope)).astype(np.float32)
    slope_pct[valid] = (slope_tan[valid] * 100.0).astype(np.float32)

    profile.pop("blockxsize", None)
    profile.pop("blockysize", None)
    profile.update(dtype="float32", nodata=float(nodata), compress="lzw", tiled=True, blockxsize=256, blockysize=256)
    with rasterio.open(out_slope_decimal_path, "w", **profile) as dst:
        dst.write(slope_dec, 1)
    with rasterio.open(out_slope_percent_path, "w", **profile) as dst:
        dst.write(slope_pct, 1)

    logger.info(
        f"[Step 2/6] Bare-earth slope -> {out_slope_decimal_path.name} (floor>={min_slope}) & "
        f"{out_slope_percent_path.name} ({time.perf_counter()-t0:.2f}s)"
    )
    return out_slope_decimal_path, out_slope_percent_path


def burn_buildings_into_dtm(
    dtm_path: Path,
    buildings_gdf: gpd.GeoDataFrame,
    out_burned_path: Path,
    burn_height_m: float = 20.0,
) -> Path:
    """Elevate valid DTM pixels inside building footprints by burn_height_m to model impermeable walls."""
    t0 = time.perf_counter()
    _ensure_dir(out_burned_path.parent)

    with rasterio.open(dtm_path) as src:
        dtm = src.read(1).astype(np.float32)
        nodata = float(src.nodata) if src.nodata is not None else -9999.0
        profile = src.profile.copy()
        transform = src.transform
        shape = (src.height, src.width)
        crs = src.crs

    bld = buildings_gdf
    if bld.crs != crs:
        bld = bld.to_crs(crs)

    shapes = [(geom, 1) for geom in bld.geometry if geom is not None and not geom.is_empty]
    mask = rasterize(
        shapes=shapes,
        out_shape=shape,
        transform=transform,
        fill=0,
        dtype=np.uint8,
        all_touched=False,
    )
    valid = np.isfinite(dtm) & ~np.isclose(dtm, nodata, rtol=0.0, atol=1e-5)
    burn_pixels = (mask == 1) & valid
    burned = dtm.copy()
    burned[burn_pixels] += np.float32(burn_height_m)

    profile.pop("blockxsize", None)
    profile.pop("blockysize", None)
    profile.update(dtype="float32", nodata=float(nodata), compress="lzw", tiled=True, blockxsize=256, blockysize=256)
    with rasterio.open(out_burned_path, "w", **profile) as dst:
        dst.write(burned, 1)

    logger.info(
        f"[Step 3/6] Burned {len(shapes)} building polygons (+{burn_height_m}m, {int(np.sum(burn_pixels))} cells) "
        f"-> {out_burned_path.name} ({time.perf_counter()-t0:.2f}s)"
    )
    return out_burned_path


def _repair_geotiff_metadata(target_path: Path, ref_dtm_path: Path, nodata: float = -9999.0) -> None:
    """Re-apply CRS, transform, and standardized nodata in case WhiteboxTools stripped GeoTIFF tags."""
    with rasterio.open(ref_dtm_path) as ref:
        ref_crs = ref.crs
        ref_transform = ref.transform
        ref_dtm = ref.read(1)
        ref_nd = float(ref.nodata) if ref.nodata is not None else nodata
        ref_valid = np.isfinite(ref_dtm) & ~np.isclose(ref_dtm, ref_nd, rtol=0.0, atol=1e-5)

    with rasterio.open(target_path) as src:
        arr = src.read(1)
        src_nd = src.nodata

    clean = _sanitize_array(arr, src_nd, nodata)
    clean[~ref_valid] = np.float32(nodata)

    profile = {
        "driver": "GTiff",
        "height": clean.shape[0],
        "width": clean.shape[1],
        "count": 1,
        "dtype": "float32",
        "crs": ref_crs,
        "transform": ref_transform,
        "nodata": float(nodata),
        "compress": "lzw",
        "tiled": True,
        "blockxsize": 256,
        "blockysize": 256,
        "BIGTIFF": "IF_SAFER",
    }
    tmp_path = target_path.with_suffix(".tmp.tif")
    if tmp_path.exists():
        tmp_path.unlink()
    with rasterio.open(tmp_path, "w", **profile) as dst:
        dst.write(clean, 1)
    os.replace(tmp_path, target_path)


def run_hydrology_flow_accumulation(
    burned_dtm_path: Path,
    out_breached_path: Path,
    out_flow_cells_path: Path,
    hydro_cfg: HydrologyConfig,
) -> Path:
    """Run WhiteboxTools depression breaching and FD8/D8 flow accumulation with CRS repair."""
    import whitebox

    t0 = time.perf_counter()
    _ensure_dir(out_breached_path.parent)
    _ensure_dir(out_flow_cells_path.parent)

    with rasterio.open(burned_dtm_path) as src:
        res_x = abs(float(src.transform.a))
        res_y = abs(float(src.transform.e))
        nodata = float(src.nodata) if src.nodata is not None else -9999.0

    mean_res = 0.5 * (res_x + res_y)
    breach_dist_cells = max(1, int(round(hydro_cfg.breach_dist_m / mean_res)))

    wbt = whitebox.WhiteboxTools()
    wbt.set_verbose_mode(False)

    abs_burned = os.path.abspath(str(burned_dtm_path))
    abs_breached = os.path.abspath(str(out_breached_path))
    abs_flow = os.path.abspath(str(out_flow_cells_path))

    if hydro_cfg.breach_method == "full":
        ok_breach = wbt.breach_depressions(
            dem=abs_burned,
            output=abs_breached,
            fill_pits=True,
        )
        breach_desc = "breach_depressions(fill_pits=True)"
    else:
        ok_breach = wbt.breach_depressions_least_cost(
            dem=abs_burned,
            output=abs_breached,
            dist=breach_dist_cells,
            fill=True,
        )
        breach_desc = f"breach_least_cost(dist={breach_dist_cells} cells={hydro_cfg.breach_dist_m}m)"
    if ok_breach is False or not out_breached_path.exists():
        raise RuntimeError(f"WhiteboxTools {breach_desc} failed for {abs_burned}")
    _repair_geotiff_metadata(out_breached_path, burned_dtm_path, nodata=nodata)

    if hydro_cfg.flow_algorithm == "d8":
        ok_flow = wbt.d8_flow_accumulation(
            i=abs_breached,
            output=abs_flow,
            out_type="cells",
        )
    else:
        ok_flow = wbt.fd8_flow_accumulation(
            dem=abs_breached,
            output=abs_flow,
            out_type="cells",
        )
    if ok_flow is False or not out_flow_cells_path.exists():
        raise RuntimeError(f"WhiteboxTools {hydro_cfg.flow_algorithm}_flow_accumulation failed for {abs_breached}")
    _repair_geotiff_metadata(out_flow_cells_path, burned_dtm_path, nodata=nodata)

    logger.info(
        f"[Step 4/6] WhiteboxTools {breach_desc} + "
        f"{hydro_cfg.flow_algorithm.upper()} flow accumulation -> {out_flow_cells_path.name} ({time.perf_counter()-t0:.2f}s)"
    )
    return out_flow_cells_path


def compute_catchment_area(
    flow_cells_path: Path,
    ref_dtm_path: Path,
    out_catchment_path: Path,
) -> Path:
    """Convert flow accumulation cell counts to physical catchment area (m^2) using actual pixel area."""
    t0 = time.perf_counter()
    _ensure_dir(out_catchment_path.parent)

    with rasterio.open(ref_dtm_path) as ref:
        ref_dtm = ref.read(1)
        ref_nd = float(ref.nodata) if ref.nodata is not None else -9999.0
        ref_valid = np.isfinite(ref_dtm) & ~np.isclose(ref_dtm, ref_nd, rtol=0.0, atol=1e-5)

    with rasterio.open(flow_cells_path) as src:
        cells = src.read(1).astype(np.float64)
        nodata = float(src.nodata) if src.nodata is not None else -9999.0
        profile = src.profile.copy()
        cell_area_m2 = abs(float(src.transform.a) * float(src.transform.e))

    valid = ref_valid & np.isfinite(cells) & ~np.isclose(cells, nodata, rtol=0.0, atol=1e-5)
    area = np.full(cells.shape, np.float32(nodata), dtype=np.float32)
    area[valid] = (np.abs(cells[valid]) * cell_area_m2).astype(np.float32)

    profile.pop("blockxsize", None)
    profile.pop("blockysize", None)
    profile.update(dtype="float32", nodata=float(nodata), compress="lzw", tiled=True, blockxsize=256, blockysize=256, BIGTIFF="IF_SAFER")
    with rasterio.open(out_catchment_path, "w", **profile) as dst:
        dst.write(area, 1)

    max_area = float(np.max(area[valid])) if np.any(valid) else 0.0
    logger.info(
        f"[Step 5/6] Catchment area (cell_area={cell_area_m2:.4f} m^2, max={max_area:,.1f} m^2) "
        f"-> {out_catchment_path.name} ({time.perf_counter()-t0:.2f}s)"
    )
    return out_catchment_path


def compute_building_flow_stats(
    buildings_gdf: gpd.GeoDataFrame,
    catchment_path: Path,
    clip_to_dtm: bool = True,
    stat_buffer_m: float = 2.0,
) -> gpd.GeoDataFrame:
    """Compute per-building Flow_max within buffered footprints for dashboard coloring."""
    with rasterio.open(catchment_path) as src:
        raster_crs = src.crs
        bounds = src.bounds
        nodata = float(src.nodata) if src.nodata is not None else -9999.0

    bld = buildings_gdf.copy()
    if bld.crs != raster_crs:
        bld = bld.to_crs(raster_crs)

    if clip_to_dtm:
        dtm_box = box(bounds.left, bounds.bottom, bounds.right, bounds.top)
        bld = bld[bld.geometry.intersects(dtm_box)].copy().reset_index(drop=True)

    if len(bld) == 0:
        bld["Flow_max"] = np.nan
        return bld

    buffered_geoms = bld.geometry.buffer(stat_buffer_m)
    stats = zonal_stats(
        buffered_geoms,
        str(catchment_path),
        stats=["max"],
        nodata=nodata,
        all_touched=False,
    )
    bld["Flow_max"] = [
        float(item["max"]) if item and item.get("max") is not None and np.isfinite(item["max"]) else np.nan
        for item in stats
    ]
    return bld


def extract_entrance_hydro_features(
    entrances_gdf: gpd.GeoDataFrame,
    catchment_path: Path,
    slope_decimal_path: Path,
    dtm_path: Path,
    hydro_cfg: HydrologyConfig,
    min_slope_floor: float = 0.005,
) -> gpd.GeoDataFrame:
    """Extract buffer hydrological metrics around each entrance point and add dual coordinates."""
    t0 = time.perf_counter()
    out = entrances_gdf.copy().reset_index(drop=True)

    with rasterio.open(catchment_path) as src:
        target_crs = CRS.from_user_input(src.crs)
        catch_nd = float(src.nodata) if src.nodata is not None else -9999.0
        catch_bounds = src.bounds
    with rasterio.open(slope_decimal_path) as src:
        slope_nd = float(src.nodata) if src.nodata is not None else -9999.0
    with rasterio.open(dtm_path) as src:
        dtm_nd = float(src.nodata) if src.nodata is not None else -9999.0

    if CRS.from_user_input(out.crs) != target_crs:
        out = out.to_crs(target_crs)

    radius = float(hydro_cfg.entrance_buffer_radius_m)
    buffers = out.geometry.buffer(radius)
    elev_buffers = out.geometry.buffer(min(1.0, radius))

    area_stats = zonal_stats(buffers, str(catchment_path), stats=["max", "mean"], nodata=catch_nd, all_touched=False)
    slope_stats = zonal_stats(buffers, str(slope_decimal_path), stats=["mean", "min"], nodata=slope_nd, all_touched=False)
    elev_stats = zonal_stats(elev_buffers, str(dtm_path), stats=["mean"], nodata=dtm_nd, all_touched=False)

    dtm_box = box(catch_bounds.left, catch_bounds.bottom, catch_bounds.right, catch_bounds.top)

    a_max_list, a_mean_list, s_mean_list, s_min_list, elev_list, flags = [], [], [], [], [], []
    fallback_area_count = 0
    fallback_slope_count = 0
    oob_count = 0

    for idx, geom in enumerate(out.geometry):
        a_rec = area_stats[idx] or {}
        s_rec = slope_stats[idx] or {}
        e_rec = elev_stats[idx] or {}

        a_max = a_rec.get("max")
        a_mean = a_rec.get("mean")
        s_mean = s_rec.get("mean")
        s_min = s_rec.get("min")
        g_elev = e_rec.get("mean")

        row_flags: List[str] = []
        if geom is None or geom.is_empty or not dtm_box.contains(geom):
            row_flags.append("out_of_bounds")
            oob_count += 1

        if a_max is None or not np.isfinite(a_max):
            a_max = float(hydro_cfg.fallback_catchment_m2)
            a_mean = float(hydro_cfg.fallback_catchment_m2)
            row_flags.append("fallback_area")
            fallback_area_count += 1
        elif a_mean is None or not np.isfinite(a_mean):
            a_mean = float(a_max)

        if s_mean is None or not np.isfinite(s_mean) or float(s_mean) <= 0:
            s_mean = float(hydro_cfg.fallback_slope)
            s_min = float(hydro_cfg.fallback_slope)
            row_flags.append("fallback_slope")
            fallback_slope_count += 1
        else:
            s_mean = max(float(s_mean), float(min_slope_floor))
            s_min = max(float(s_min), float(min_slope_floor)) if (s_min is not None and np.isfinite(s_min)) else s_mean

        a_max_list.append(round(float(a_max), 2))
        a_mean_list.append(round(float(a_mean), 2))
        s_mean_list.append(round(float(s_mean), 5))
        s_min_list.append(round(float(s_min), 5))
        elev_list.append(round(float(g_elev), 2) if g_elev is not None and np.isfinite(g_elev) else np.nan)
        flags.append("|".join(row_flags) if row_flags else "ok")

    out["catchment_area_m2"] = a_max_list
    out["catchment_area_mean_m2"] = a_mean_list
    out["slope_mean"] = s_mean_list
    out["slope_min"] = s_min_list
    out["dtm_ground_elev_m"] = elev_list
    out["data_quality_flag"] = flags

    xs = out.geometry.x.to_numpy(dtype=float)
    ys = out.geometry.y.to_numpy(dtype=float)
    transformer = Transformer.from_crs(target_crs, CRS.from_epsg(4326), always_xy=True)
    lons, lats = transformer.transform(xs, ys)

    out["x_proj"] = np.round(xs, 3)
    out["y_proj"] = np.round(ys, 3)
    out["lon"] = np.round(lons, 7)
    out["lat"] = np.round(lats, 7)

    if fallback_area_count or fallback_slope_count or oob_count:
        logger.warning(
            f"[Step 6/6] Entrance extraction alerts: out_of_bounds={oob_count}, "
            f"fallback_area={fallback_area_count}, fallback_slope={fallback_slope_count}"
        )
    logger.info(
        f"[Step 6/6] Extracted buffer stats (r={radius}m) for {len(out)} entrances ({time.perf_counter()-t0:.2f}s)"
    )
    return out


def _ensure_slope_decimal_from_reuse(
    slope_decimal_raw: Optional[Path],
    slope_percent_raw: Optional[Path],
    fallback_out_path: Path,
    min_slope: float,
) -> Tuple[Path, Optional[Path]]:
    """Use existing decimal slope raster, or convert percent slope raster /100 with min_slope floor."""
    if slope_decimal_raw is not None and slope_decimal_raw.exists():
        return slope_decimal_raw, slope_percent_raw if (slope_percent_raw and slope_percent_raw.exists()) else None
    if slope_percent_raw is None or not slope_percent_raw.exists():
        raise FileNotFoundError("reuse mode requires either reuse_rasters.slope_decimal or reuse_rasters.slope_percent.")

    _ensure_dir(fallback_out_path.parent)
    with rasterio.open(slope_percent_raw) as src:
        pct = src.read(1).astype(np.float32)
        nd = float(src.nodata) if src.nodata is not None else -9999.0
        profile = src.profile.copy()

    valid = np.isfinite(pct) & ~np.isclose(pct, nd, rtol=0.0, atol=1e-5) & (np.abs(pct) < 1e20)
    dec = np.full(pct.shape, np.float32(nd), dtype=np.float32)
    dec[valid] = np.maximum(pct[valid] / 100.0, float(min_slope)).astype(np.float32)
    profile.pop("blockxsize", None)
    profile.pop("blockysize", None)
    profile.update(dtype="float32", nodata=float(nd), compress="lzw", tiled=True, blockxsize=256, blockysize=256)
    with rasterio.open(fallback_out_path, "w", **profile) as dst:
        dst.write(dec, 1)
    return fallback_out_path, slope_percent_raw


def run_gis_pipeline(config: SiteConfig, mode: str = "full") -> Dict[str, Any]:
    """Execute the complete site-agnostic GIS hydrology preprocessing workflow and export a Site Package."""
    from .exporter import export_site_package

    t_start = time.perf_counter()
    mode_norm = mode.lower().strip()
    if mode_norm not in ("full", "reuse"):
        raise ValueError(f"Invalid mode '{mode}'. Expected 'full' or 'reuse'.")

    site_dir = _ensure_dir(config.resolve_path(config.export.output_root) / config.site.site_id)
    raster_dir = _ensure_dir(site_dir / "rasters")

    logger.info(f"=== GIS Hydrology Pipeline | site={config.site.site_id} | mode={mode_norm} ===")

    if mode_norm == "full":
        dtm_files = discover_dtm_files(config)
        target_crs = resolve_target_crs(dtm_files[0], config.dtm)
        logger.info(f"Discovered {len(dtm_files)} DTM tile(s); target metric CRS = {target_crs.to_string()}")

        dtm_path = merge_and_standardize_dtm(
            dtm_files=dtm_files,
            out_path=raster_dir / "01_DTM_Merged.tif",
            target_crs=target_crs,
            fallback_crs=config.dtm.fallback_crs,
            nodata=config.dtm.nodata,
            min_valid_elev=config.dtm.min_valid_elev,
        )
        slope_dec_path, slope_pct_path = compute_bare_earth_slope(
            dtm_path=dtm_path,
            out_slope_decimal_path=raster_dir / "04_Slope_S.tif",
            out_slope_percent_path=raster_dir / "03_Slope_Percent.tif",
            min_slope=config.hydrology.min_slope,
        )
        buildings_gdf = load_buildings_gdf(config, target_crs)
        burned_path = burn_buildings_into_dtm(
            dtm_path=dtm_path,
            buildings_gdf=buildings_gdf,
            out_burned_path=raster_dir / "05_DTM_Building_Burned.tif",
            burn_height_m=config.hydrology.building_burn_height_m,
        )
        flow_cells_path = run_hydrology_flow_accumulation(
            burned_dtm_path=burned_path,
            out_breached_path=raster_dir / "05b_DTM_Breached.tif",
            out_flow_cells_path=raster_dir / "06_Flow_Accum_Cells.tif",
            hydro_cfg=config.hydrology,
        )
        catchment_path = compute_catchment_area(
            flow_cells_path=flow_cells_path,
            ref_dtm_path=dtm_path,
            out_catchment_path=raster_dir / "07_Catchment_Area_A_m2.tif",
        )
    else:
        if config.reuse_rasters is None or not config.reuse_rasters.catchment_area:
            raise ValueError("mode='reuse' requires reuse_rasters.catchment_area in config.")
        catchment_path = config.resolve_path(config.reuse_rasters.catchment_area)
        if not catchment_path.exists():
            raise FileNotFoundError(f"Reuse catchment raster not found: {catchment_path}")

        target_crs = resolve_target_crs(catchment_path, config.dtm)
        dtm_path = (
            config.resolve_path(config.reuse_rasters.dtm_merged)
            if config.reuse_rasters.dtm_merged
            else catchment_path
        )
        slope_dec_raw = (
            config.resolve_path(config.reuse_rasters.slope_decimal)
            if config.reuse_rasters.slope_decimal
            else None
        )
        slope_pct_raw = (
            config.resolve_path(config.reuse_rasters.slope_percent)
            if config.reuse_rasters.slope_percent
            else None
        )
        slope_dec_path, slope_pct_path = _ensure_slope_decimal_from_reuse(
            slope_dec_raw,
            slope_pct_raw,
            raster_dir / "04_Slope_S_derived.tif",
            config.hydrology.min_slope,
        )
        buildings_gdf = load_buildings_gdf(config, target_crs)

    buildings_with_flow = compute_building_flow_stats(
        buildings_gdf=buildings_gdf,
        catchment_path=catchment_path,
        clip_to_dtm=config.buildings.clip_to_dtm,
        stat_buffer_m=config.buildings.stat_buffer_m,
    )

    entrances_gdf = load_entrances_gdf(config, target_crs)
    entrances_gdf = merge_bim_attributes(entrances_gdf, config)
    entrances_coupled = extract_entrance_hydro_features(
        entrances_gdf=entrances_gdf,
        catchment_path=catchment_path,
        slope_decimal_path=slope_dec_path,
        dtm_path=dtm_path,
        hydro_cfg=config.hydrology,
        min_slope_floor=config.hydrology.min_slope,
    )

    manifest = export_site_package(
        config=config,
        site_dir=site_dir,
        mode=mode_norm,
        target_crs=target_crs,
        dtm_path=dtm_path,
        catchment_path=catchment_path,
        slope_decimal_path=slope_dec_path,
        slope_percent_path=slope_pct_path,
        buildings_gdf=buildings_with_flow,
        entrances_gdf=entrances_coupled,
    )

    elapsed = time.perf_counter() - t_start
    logger.info(f"=== Pipeline complete in {elapsed:.2f}s -> {site_dir} ===")
    return manifest
