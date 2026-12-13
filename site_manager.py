"""Multi-site Site Package loader and local GIS hydrology engine bridge."""

from base64 import b64encode
from dataclasses import dataclass
import importlib.util
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from PIL import Image
import rasterio
from rasterio import Affine
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from rasterio.warp import calculate_default_transform, transform_bounds
import yaml

from flood_data import (
    BUILDINGS,
    BUILDING_FLOW_COLORS,
    CATCHMENT,
    CATCHMENT_FALLBACK_SOURCE,
    DEFAULT_CATCHMENT_M2,
    DOOR_BUILDING_NAMES,
    MASTER,
    PROJECTED_CRS,
    SLOPE,
    WGS84,
    attach_building_flow,
    load_building_layer,
    load_entrances,
    load_slope_overlay,
)

LEGACY_SITE_ID = "__legacy_hkust__"

CATCHMENT_BREAKS = (250.0, 1500.0, 5000.0, 20000.0)
CATCHMENT_COLORS = ("#d9f0ff", "#74c2e1", "#2b8cbe", "#08519c", "#49006a")


@dataclass(frozen=True)
class SiteDescriptor:
    site_id: str
    site_name: str
    kind: str  # "package" or "legacy"
    site_dir: Path
    manifest_path: Optional[Path]
    manifest: Dict[str, Any]


def _repo_dir() -> Path:
    return Path(__file__).resolve().parent


def resolve_engine_root() -> Optional[Path]:
    """Locate the workspace root containing src/gis_hydrology/__init__.py and ensure it is importable."""
    repo = _repo_dir()
    for candidate in (repo, repo.parent):
        if (candidate / "src" / "gis_hydrology" / "__init__.py").is_file():
            cand_str = str(candidate)
            if cand_str not in sys.path:
                sys.path.insert(0, cand_str)
            return candidate
    return None


def default_sites_output_root() -> Path:
    """Return the default Site Package output root directory."""
    engine_root = resolve_engine_root()
    repo = _repo_dir()
    if engine_root is not None and engine_root != repo and (engine_root / "output" / "sites").exists():
        return engine_root / "output" / "sites"
    local_sites = repo / "sites"
    if local_sites.exists():
        return local_sites
    if engine_root is not None:
        return engine_root / "output" / "sites"
    return local_sites


def local_gis_engine_available() -> Tuple[bool, str]:
    """Check whether local GIS hydrology execution is available (disabled in cloud environments)."""
    if (
        os.environ.get("FLOOD_TWIN_CLOUD") == "1"
        or os.environ.get("STREAMLIT_SHARING_MODE")
        or os.environ.get("STREAMLIT_CLOUD")
        or os.environ.get("HOME") == "/home/adminuser"
        or os.environ.get("HOSTNAME") == "streamlit"
        or "/mount/src" in str(Path(__file__).resolve())
    ):
        return False, "cloud"
    if resolve_engine_root() is None:
        return False, "missing_engine"
    if importlib.util.find_spec("whitebox") is None:
        return False, "missing_whitebox"
    return True, "ok"


def _candidate_site_roots() -> List[Path]:
    repo = _repo_dir()
    roots: List[Path] = [repo / "sites"]
    parent_sites = repo.parent / "output" / "sites"
    if parent_sites.exists() and parent_sites.resolve() != (repo / "sites").resolve():
        roots.append(parent_sites)
    return roots


def discover_sites() -> List[SiteDescriptor]:
    """Discover Site Packages from ./sites and ../output/sites plus optional legacy HKUST data."""
    found: Dict[str, SiteDescriptor] = {}
    for root in _candidate_site_roots():
        if not root.is_dir():
            continue
        for child in sorted(root.iterdir(), key=lambda p: p.name.lower()):
            if not child.is_dir():
                continue
            if child.name.startswith("_") or child.name.startswith("."):
                continue
            manifest_path = child / "manifest.json"
            if not manifest_path.is_file():
                continue
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            site_id = str(manifest.get("site_id") or child.name)
            if site_id in found:
                continue
            found[site_id] = SiteDescriptor(
                site_id=site_id,
                site_name=str(manifest.get("site_name") or site_id),
                kind="package",
                site_dir=child,
                manifest_path=manifest_path,
                manifest=manifest,
            )

    packages = list(found.values())
    packages.sort(key=lambda s: (0 if s.site_id == "hkust_ug4_8_9" else 1, s.site_name.lower(), s.site_id.lower()))

    if MASTER.is_file() and CATCHMENT.is_file():
        packages.append(
            SiteDescriptor(
                site_id=LEGACY_SITE_ID,
                site_name="HKUST (Legacy data/)",
                kind="legacy",
                site_dir=MASTER.parent,
                manifest_path=None,
                manifest={
                    "site_id": LEGACY_SITE_ID,
                    "site_name": "HKUST (Legacy data/)",
                    "projected_crs": f"EPSG:{PROJECTED_CRS}",
                    "dtm_resolution_m": [0.5, 0.5],
                    "pipeline_mode": "legacy",
                    "building_name_map": DOOR_BUILDING_NAMES,
                },
            )
        )
    return packages


def site_revision_token(site: SiteDescriptor) -> str:
    """Return a cache-busting revision token reflecting source file modification times."""
    if site.kind == "legacy":
        parts = []
        for p in (MASTER, CATCHMENT, SLOPE, BUILDINGS):
            parts.append(str(p.stat().st_mtime_ns) if p.exists() else "0")
        return "|".join(parts)

    mtimes = []
    if site.manifest_path and site.manifest_path.exists():
        mtimes.append(str(site.manifest_path.stat().st_mtime_ns))
    files = site.manifest.get("files", {})
    for key in ("entrances_csv", "buildings_geojson"):
        rel = files.get(key)
        if rel:
            p = site.site_dir / rel
            mtimes.append(str(p.stat().st_mtime_ns) if p.exists() else "0")
    return "|".join(mtimes)


def _site_file(site: SiteDescriptor, file_key: str, default_rel: str) -> Path:
    rel = site.manifest.get("files", {}).get(file_key) or default_rel
    p = Path(rel)
    return p if p.is_absolute() else (site.site_dir / p)


def load_site_entrances(site: SiteDescriptor) -> pd.DataFrame:
    """Load entrance inventory into the canonical DataFrame schema expected by flood_model & UI."""
    if site.kind == "legacy":
        return load_entrances()

    csv_path = _site_file(site, "entrances_csv", "entrances.csv")
    if not csv_path.is_file():
        raise FileNotFoundError(f"Missing entrances CSV in Site Package: {csv_path}")

    raw = pd.read_csv(csv_path, encoding="utf-8-sig", dtype={"door_id": "string"})
    doors = pd.DataFrame(index=raw.index)

    doors["Entrance_ID"] = raw["door_id"].astype("string").str.strip()
    if doors["Entrance_ID"].isna().any() or doors["Entrance_ID"].eq("").any():
        raise ValueError(f"Site Package {site.site_id} contains empty door_id values.")

    if "building_id" in raw:
        doors["Building"] = raw["building_id"].astype("string").str.strip().fillna("Unspecified")
        doors.loc[doors["Building"].eq(""), "Building"] = "Unspecified"
    else:
        doors["Building"] = "Unspecified"

    if "level" in raw:
        doors["Level"] = raw["level"].astype("string").str.strip().fillna("Unspecified")
        doors.loc[doors["Level"].eq(""), "Level"] = "Unspecified"
    else:
        doors["Level"] = "Unspecified"

    def _num(col_name: str) -> pd.Series:
        if col_name not in raw:
            return pd.Series(np.nan, index=raw.index, dtype=float)
        vals = pd.to_numeric(raw[col_name], errors="coerce").astype(float)
        return vals.where(np.isfinite(vals))

    doors["Door_Width_B"] = _num("width_b_m")
    doors["Door_Height_m"] = _num("height_m")
    doors["Delta_z"] = _num("threshold_dz_m")
    doors["level_elev_m"] = _num("level_elev_m")
    doors["sill_m"] = _num("sill_m")
    doors["threshold_elev_m"] = _num("threshold_elev_m")
    doors["x_m"] = _num("x_proj")
    doors["y_m"] = _num("y_proj")
    doors["lon"] = _num("lon")
    doors["lat"] = _num("lat")

    doors["door_type"] = raw["door_type"].astype("string") if "door_type" in raw else ""
    doors["location_note"] = raw["location_desc"].astype("string") if "location_desc" in raw else ""

    if "is_elevated" in raw:
        doors["is_elevated"] = raw["is_elevated"]
    if "data_quality_flag" in raw:
        doors["data_quality_flag"] = raw["data_quality_flag"].astype("string").fillna("ok")
    else:
        doors["data_quality_flag"] = "ok"

    measured = doors["Delta_z"].notna()
    dz_src = raw["dz_source"].astype("string").str.strip().str.casefold() if "dz_source" in raw else pd.Series("", index=raw.index, dtype="string")
    assumed = dz_src.isin({"assumed", "假设"}).fillna(False)
    doors["Threshold_Status"] = np.select(
        [assumed, measured],
        ["Assumed (member master)", "Field measured"],
        default="Pending measurement",
    )
    doors["Threshold_Source"] = np.select(
        [assumed, measured],
        ["Assumed · not field-checked", "Site Package table"],
        default="Pending measurement",
    )

    area = _num("catchment_area_m2")
    flags = doors["data_quality_flag"].astype("string").fillna("")
    valid_area = area.gt(0) & ~flags.str.contains("fallback_area", na=False)
    radius_m = site.manifest.get("hydrology_params", {}).get("entrance_buffer_radius_m", 2.0)
    sample_label = f"Site Package (r={float(radius_m):g} m)"
    doors["Catchment_Area_A_sampled"] = area
    doors["Catchment_Area_A"] = area.where(valid_area, DEFAULT_CATCHMENT_M2)
    doors["Catchment_Source"] = np.where(valid_area, sample_label, CATCHMENT_FALLBACK_SOURCE)

    slope = _num("slope_mean")
    valid_slope = slope.gt(0) & ~flags.str.contains("fallback_slope", na=False)
    doors["Slope_S_sampled"] = slope.where(valid_slope, np.nan)
    return doors


def load_site_buildings(site: SiteDescriptor) -> Tuple[Dict[str, Any], Optional[np.ndarray]]:
    """Load WGS84 building footprints GeoJSON and log10 Flow_max color breaks."""
    if site.kind == "legacy":
        return load_building_layer()

    geojson_path = _site_file(site, "buildings_geojson", "buildings.geojson")
    if not geojson_path.is_file():
        return {"type": "FeatureCollection", "features": []}, None

    fc = json.loads(geojson_path.read_text(encoding="utf-8"))
    flows = []
    for feat in fc.get("features", []):
        val = (feat.get("properties") or {}).get("flow_max")
        if val is not None:
            try:
                fval = float(val)
                if np.isfinite(fval) and fval > 0:
                    flows.append(fval)
            except (TypeError, ValueError):
                pass

    breaks = None
    if flows:
        log_flows = np.log10(np.array(flows, dtype=float))
        breaks = np.linspace(float(log_flows.min()), float(log_flows.max()), len(BUILDING_FLOW_COLORS) + 1)
    return fc, breaks


def attach_site_building_flow(
    doors: pd.DataFrame,
    footprints: Dict[str, Any],
    site: SiteDescriptor,
) -> pd.DataFrame:
    """Join building Flow_max and percentile onto entrances using manifest building_name_map."""
    if site.kind == "legacy":
        return attach_building_flow(doors, footprints)

    rows = [feat.get("properties", {}) for feat in footprints.get("features", [])]
    if not rows:
        return doors.assign(Building_Flow_max=np.nan, Building_Flow_Percentile=np.nan)

    candidates = (
        pd.DataFrame(rows, columns=["name", "flow_max", "flow_percentile"])
        .dropna(subset=["name"])
        .sort_values("flow_max", ascending=False, na_position="last")
        .drop_duplicates(subset="name", keep="first")
        .set_index("name")
    )
    name_map = site.manifest.get("building_name_map") or {}
    mapped_names = doors["Building"].astype(str).map(lambda b: name_map.get(b, b))
    return doors.assign(
        Building_Flow_max=pd.to_numeric(mapped_names.map(candidates["flow_max"]), errors="coerce").astype(float),
        Building_Flow_Percentile=pd.to_numeric(mapped_names.map(candidates["flow_percentile"]), errors="coerce").astype(float),
    )


def _render_legacy_catchment_overlay(path: Path = CATCHMENT) -> Dict[str, Any]:
    with rasterio.open(path) as src:
        nd = float(src.nodata) if src.nodata is not None else -9999.0
        base_transform, base_w, base_h = calculate_default_transform(
            src.crs, "EPSG:3857", src.width, src.height, *src.bounds
        )
        scale = min(1.0, 900.0 / max(base_w, base_h))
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
            resampling=Resampling.max,
            nodata=nd,
        ) as vrt:
            arr = vrt.read(1).astype(np.float64)
            bounds = list(transform_bounds(vrt.crs, f"EPSG:{WGS84}", *vrt.bounds))

    valid = np.isfinite(arr) & ~np.isclose(arr, nd, rtol=0.0, atol=1e-5) & (arr >= 50.0)
    classes = np.searchsorted(CATCHMENT_BREAKS, arr[valid], side="right")
    palette = np.array(
        [[int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16), 215] for c in CATCHMENT_COLORS],
        dtype=np.uint8,
    )
    rgba = np.zeros((*shape, 4), dtype=np.uint8)
    rgba[valid] = palette[classes]
    buf = BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return {"image": "data:image/png;base64," + b64encode(buf.getvalue()).decode("ascii"), "bounds": bounds}


def load_site_overlay(site: SiteDescriptor, kind: str) -> Optional[Dict[str, Any]]:
    """Load 'catchment' or 'slope' RGBA overlay PNG + WGS84 bounds for map rendering."""
    if site.kind == "legacy":
        if kind == "slope":
            return load_slope_overlay()
        if kind == "catchment":
            return _render_legacy_catchment_overlay()
        return None

    meta = (site.manifest.get("overlays") or {}).get(kind)
    if not meta:
        return None
    rel_file = str(meta.get("file", ""))
    candidates = [site.site_dir / "overlays" / rel_file, site.site_dir / rel_file]
    png_path = next((p for p in candidates if p.is_file()), None)
    if png_path is None:
        return None

    b64 = b64encode(png_path.read_bytes()).decode("ascii")
    return {
        "image": "data:image/png;base64," + b64,
        "bounds": meta["bounds_wgs84"],
    }


def compute_site_focus(
    doors: pd.DataFrame,
    footprints: Dict[str, Any],
    site: SiteDescriptor,
) -> Optional[Tuple[float, float, float, float]]:
    """Compute initial map bounding box (west, south, east, north) for the active site."""
    name_map = site.manifest.get("building_name_map") or (DOOR_BUILDING_NAMES if site.kind == "legacy" else {})
    target_names = set(name_map.values())
    if not target_names and "Building" in doors:
        target_names = set(doors["Building"].dropna().astype(str).unique())

    features = footprints.get("features", [])
    matched = [f for f in features if (f.get("properties") or {}).get("name") in target_names] if target_names else []
    if matched:
        rings = []
        for feat in matched:
            geom = feat.get("geometry") or {}
            gtype = geom.get("type")
            coords = geom.get("coordinates") or []
            if gtype == "Polygon" and coords:
                rings.append(coords[0])
            elif gtype == "MultiPolygon":
                rings.extend(poly[0] for poly in coords if poly)
        if rings:
            lons = [pt[0] for ring in rings for pt in ring]
            lats = [pt[1] for ring in rings for pt in ring]
            if lons and lats:
                return (min(lons), min(lats), max(lons), max(lats))

    mapped = doors.loc[np.isfinite(doors["lon"]) & np.isfinite(doors["lat"])]
    if not mapped.empty:
        lon_min, lon_max = float(mapped["lon"].min()), float(mapped["lon"].max())
        lat_min, lat_max = float(mapped["lat"].min()), float(mapped["lat"].max())
        pad_lon = max(0.0005, 0.25 * (lon_max - lon_min))
        pad_lat = max(0.0005, 0.25 * (lat_max - lat_min))
        return (lon_min - pad_lon, lat_min - pad_lat, lon_max + pad_lon, lat_max + pad_lat)

    bbox = site.manifest.get("bbox_wgs84")
    if bbox and len(bbox) == 4:
        return (float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]))
    return None


def discover_config_files() -> List[Path]:
    """List site YAML/JSON configs available in ../configs and ./configs."""
    engine_root = resolve_engine_root()
    search_dirs: List[Path] = []
    if engine_root is not None:
        search_dirs.append(engine_root / "configs")
    search_dirs.append(_repo_dir() / "configs")

    configs: List[Path] = []
    seen = set()
    for folder in search_dirs:
        if not folder.is_dir():
            continue
        for ext in ("*.yaml", "*.yml", "*.json"):
            for p in sorted(folder.glob(ext)):
                rp = p.resolve()
                if rp not in seen:
                    seen.add(rp)
                    configs.append(rp)
    configs.sort(key=lambda p: (1 if p.name.startswith("template_") else 0, p.name.lower()))
    return configs


class _LogCollector(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.lines: List[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self.format(record))


def _run_pipeline_with_logs(cfg: Any, mode: str) -> Dict[str, Any]:
    from src.gis_hydrology import run_gis_pipeline

    logger = logging.getLogger("gis_hydrology")
    prev_level = logger.level
    handler = _LogCollector()
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s", "%H:%M:%S"))
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    try:
        manifest = run_gis_pipeline(cfg, mode=mode)
    finally:
        logger.removeHandler(handler)
        logger.setLevel(prev_level)
    return {"manifest": manifest, "logs": handler.lines}


def build_site_from_config_file(
    config_path: Path,
    mode: str = "full",
    site_id_override: Optional[str] = None,
    output_root: Optional[Path] = None,
    breach_method: Optional[str] = None,
    burn_height_m: Optional[float] = None,
    buffer_radius_m: Optional[float] = None,
) -> Dict[str, Any]:
    """Run the generic GIS hydrology engine from an existing YAML/JSON site config."""
    ok, reason = local_gis_engine_available()
    if not ok:
        raise RuntimeError(f"Local GIS engine unavailable: {reason}")

    from src.gis_hydrology import load_site_config

    cfg = load_site_config(config_path)
    if site_id_override and site_id_override.strip():
        cfg.site.site_id = site_id_override.strip()
    if output_root is not None:
        cfg.export.output_root = str(output_root)
    if breach_method:
        cfg.hydrology.breach_method = breach_method
    if burn_height_m is not None:
        cfg.hydrology.building_burn_height_m = float(burn_height_m)
    if buffer_radius_m is not None:
        cfg.hydrology.entrance_buffer_radius_m = float(buffer_radius_m)

    return _run_pipeline_with_logs(cfg, mode=mode)


def build_site_from_uploads(
    site_id: str,
    site_name: str,
    description: str,
    dtm_paths: List[Path],
    buildings_path: Path,
    entrances_path: Path,
    output_root: Path,
    *,
    dtm_fallback_crs: Optional[str] = None,
    dtm_target_crs: Optional[str] = None,
    min_valid_elev: Optional[float] = None,
    buildings_layer: Optional[str] = None,
    building_name_fields: Optional[List[str]] = None,
    entrances_layer: Optional[str] = None,
    entrances_source_crs: Optional[str] = None,
    x_col: Optional[str] = None,
    y_col: Optional[str] = None,
    id_col: str = "door_id",
    entrance_column_mapping: Optional[Dict[str, str]] = None,
    entrance_unit_scales: Optional[Dict[str, float]] = None,
    bim_path: Optional[Path] = None,
    bim_sheet_name: Optional[Any] = None,
    bim_header_row: int = 0,
    bim_join_key: Optional[str] = None,
    bim_column_mapping: Optional[Dict[str, str]] = None,
    bim_unit_scales: Optional[Dict[str, float]] = None,
    bim_override_fields: Optional[List[str]] = None,
    min_slope: float = 0.005,
    building_burn_height_m: float = 20.0,
    breach_method: str = "full",
    breach_dist_m: float = 100.0,
    flow_algorithm: str = "fd8",
    entrance_buffer_radius_m: float = 2.0,
) -> Dict[str, Any]:
    """Assemble a SiteConfig YAML from user-supplied files, run full GIS pipeline, and return Site Package."""
    ok, reason = local_gis_engine_available()
    if not ok:
        raise RuntimeError(f"Local GIS engine unavailable: {reason}")

    from src.gis_hydrology import load_site_config

    clean_id = "".join(ch if (ch.isalnum() or ch in ("-", "_")) else "_" for ch in site_id.strip()).strip("_")
    if not clean_id:
        raise ValueError("site_id must contain ASCII letters, digits, '-' or '_'.")

    site_dir = (output_root / clean_id).resolve()
    site_dir.mkdir(parents=True, exist_ok=True)

    raw_cfg: Dict[str, Any] = {
        "base_dir": str(site_dir),
        "site": {
            "site_id": clean_id,
            "site_name": site_name.strip() or clean_id,
            "description": description.strip(),
        },
        "dtm": {
            "paths": [str(Path(p).resolve()) for p in dtm_paths],
            "fallback_crs": dtm_fallback_crs.strip() if dtm_fallback_crs and dtm_fallback_crs.strip() else None,
            "target_crs": dtm_target_crs.strip() if dtm_target_crs and dtm_target_crs.strip() else None,
            "nodata": -9999.0,
            "min_valid_elev": float(min_valid_elev) if min_valid_elev is not None else None,
        },
        "buildings": {
            "path": str(Path(buildings_path).resolve()),
            "layer": buildings_layer.strip() if buildings_layer and buildings_layer.strip() else None,
            "name_fields": building_name_fields or ["name:en", "name", "building_id"],
            "building_name_map": {},
            "clip_to_dtm": True,
            "stat_buffer_m": 2.0,
        },
        "entrances": {
            "path": str(Path(entrances_path).resolve()),
            "layer": entrances_layer.strip() if entrances_layer and entrances_layer.strip() else None,
            "source_crs": entrances_source_crs.strip() if entrances_source_crs and entrances_source_crs.strip() else None,
            "x_col": x_col.strip() if x_col and x_col.strip() else None,
            "y_col": y_col.strip() if y_col and y_col.strip() else None,
            "id_col": id_col.strip() or "door_id",
            "column_mapping": entrance_column_mapping or {},
            "unit_scales": entrance_unit_scales or {},
        },
        "hydrology": {
            "min_slope": float(min_slope),
            "building_burn_height_m": float(building_burn_height_m),
            "breach_method": breach_method,
            "breach_dist_m": float(breach_dist_m),
            "flow_algorithm": flow_algorithm,
            "entrance_buffer_radius_m": float(entrance_buffer_radius_m),
            "fallback_catchment_m2": 200.0,
            "fallback_slope": 0.05,
        },
        "export": {
            "output_root": str(output_root.resolve()),
            "export_overlays": True,
            "overlay_max_dim": 1200,
            "export_twin_compat_xlsx": True,
        },
    }

    if bim_path is not None:
        raw_cfg["bim_table"] = {
            "path": str(Path(bim_path).resolve()),
            "sheet_name": bim_sheet_name,
            "header_row": int(bim_header_row),
            "expand_merged_cells": True,
            "join_key_entrances": "door_id",
            "join_key_bim": "door_id",
            "column_mapping": bim_column_mapping or ({bim_join_key: "door_id"} if bim_join_key else {}),
            "unit_scales": bim_unit_scales or {},
            "override_fields": bim_override_fields or ["threshold_dz_m", "width_b_m", "location_desc"],
        }

    cfg_path = site_dir / "source_config.yaml"
    cfg_path.write_text(yaml.safe_dump(raw_cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    cfg = load_site_config(cfg_path)
    res = _run_pipeline_with_logs(cfg, mode="full")
    res["config_path"] = cfg_path
    return res
