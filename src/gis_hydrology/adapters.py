"""Generic input adapters for multi-region DTMs, buildings, entrances, and BIM spreadsheets."""

import glob
import math
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

import geopandas as gpd
import numpy as np
import openpyxl
import pandas as pd
from pyproj import CRS
import rasterio
from shapely.geometry import Point
from shapely.validation import make_valid

from .config import BIMTableConfig, BuildingsConfig, DTMConfig, EntrancesConfig, SiteConfig


def normalize_col_name(col: Any) -> str:
    """Normalize multiline spreadsheet headers by keeping the trimmed first line."""
    return str(col).split("\n", 1)[0].strip()


def discover_dtm_files(config: SiteConfig) -> List[Path]:
    """Expand files, directories, and globs from dtm.paths with optional regex filters."""
    dtm_cfg: DTMConfig = config.dtm
    candidates: List[Path] = []
    for entry in dtm_cfg.paths:
        resolved = config.resolve_glob_or_dir(entry)
        p = Path(resolved)
        if p.is_dir():
            candidates.extend(sorted(p.glob("*.tif")) + sorted(p.glob("*.tiff")))
        elif any(ch in resolved for ch in ("*", "?", "[")):
            candidates.extend(Path(m) for m in sorted(glob.glob(resolved)))
        elif p.is_file():
            candidates.append(p)

    include_re = re.compile(dtm_cfg.include_regex) if dtm_cfg.include_regex else None
    exclude_re = re.compile(dtm_cfg.exclude_regex) if dtm_cfg.exclude_regex else None

    seen = set()
    filtered: List[Path] = []
    for path in candidates:
        rp = path.resolve()
        if rp in seen or not rp.is_file():
            continue
        name = rp.name
        if include_re and not include_re.search(name):
            continue
        if exclude_re and exclude_re.search(name):
            continue
        seen.add(rp)
        filtered.append(rp)

    if not filtered:
        raise FileNotFoundError(
            f"No DTM GeoTIFF files found matching paths={dtm_cfg.paths}, "
            f"include_regex={dtm_cfg.include_regex}, exclude_regex={dtm_cfg.exclude_regex}"
        )
    return sorted(filtered, key=lambda item: item.name)


def _auto_utm_crs(lon: float, lat: float) -> CRS:
    zone = int(math.floor((lon + 180.0) / 6.0) % 60) + 1
    epsg = (32600 if lat >= 0 else 32700) + zone
    return CRS.from_epsg(epsg)


def resolve_source_crs(raster_path: Path, fallback_crs: Optional[str]) -> CRS:
    """Return raster CRS or fallback_crs if the raster lacks an embedded CRS."""
    with rasterio.open(raster_path) as src:
        if src.crs is not None:
            return CRS.from_user_input(src.crs)
    if fallback_crs:
        return CRS.from_user_input(fallback_crs)
    raise ValueError(
        f"Raster {raster_path.name} has no embedded CRS and dtm.fallback_crs is not configured."
    )


def resolve_target_crs(sample_raster_path: Path, dtm_cfg: DTMConfig) -> CRS:
    """Resolve a metric projected CRS for hydrology processing."""
    if dtm_cfg.target_crs:
        target = CRS.from_user_input(dtm_cfg.target_crs)
        if target.is_geographic:
            raise ValueError(f"dtm.target_crs must be a projected metric CRS, got geographic CRS: {target}")
        return target

    src_crs = resolve_source_crs(sample_raster_path, dtm_cfg.fallback_crs)
    if not src_crs.is_geographic:
        return src_crs

    with rasterio.open(sample_raster_path) as src:
        b = src.bounds
        center_lon = 0.5 * (b.left + b.right)
        center_lat = 0.5 * (b.bottom + b.top)
    return _auto_utm_crs(center_lon, center_lat)


def read_excel_with_merged_cells(
    path: Path,
    sheet_name: Optional[Any] = None,
    header_row: int = 0,
    expand_merged_cells: bool = True,
) -> pd.DataFrame:
    """Read an Excel worksheet while propagating merged-cell values into every covered cell."""
    wb = openpyxl.load_workbook(path, data_only=True)
    try:
        if sheet_name is None:
            ws = wb[wb.sheetnames[0]]
        elif isinstance(sheet_name, int):
            ws = wb[wb.sheetnames[sheet_name]]
        else:
            ws = wb[sheet_name]

        max_row = ws.max_row
        max_col = ws.max_column
        grid: List[List[Any]] = [
            [ws.cell(row=r, column=c).value for c in range(1, max_col + 1)]
            for r in range(1, max_row + 1)
        ]

        if expand_merged_cells:
            for rng in ws.merged_cells.ranges:
                top_val = grid[rng.min_row - 1][rng.min_col - 1]
                for r in range(rng.min_row - 1, rng.max_row):
                    for c in range(rng.min_col - 1, rng.max_col):
                        if grid[r][c] is None:
                            grid[r][c] = top_val
    finally:
        wb.close()

    if header_row >= len(grid):
        raise ValueError(f"header_row={header_row} exceeds worksheet rows ({len(grid)}) in {path}")

    raw_headers = grid[header_row]
    headers: List[str] = []
    seen: Dict[str, int] = {}
    for idx, h in enumerate(raw_headers):
        name = normalize_col_name(h) if h is not None and str(h).strip() else f"unnamed_{idx}"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 0
        headers.append(name)

    data_rows = grid[header_row + 1 :]
    df = pd.DataFrame(data_rows, columns=headers)
    return df.dropna(how="all").reset_index(drop=True)


def _read_tabular(path: Path, sheet_name=None, header_row: int = 0, expand_merged: bool = True) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix in (".xlsx", ".xlsm", ".xls"):
        df = read_excel_with_merged_cells(
            path,
            sheet_name=sheet_name,
            header_row=header_row,
            expand_merged_cells=expand_merged,
        )
    elif suffix == ".csv":
        df = pd.read_csv(path, header=header_row, encoding="utf-8-sig")
        df.columns = [normalize_col_name(c) for c in df.columns]
    else:
        raise ValueError(f"Unsupported tabular format: {path}")
    return df


def _apply_filter(df: pd.DataFrame, filter_col: Optional[str], filter_values: Optional[List[Any]]) -> pd.DataFrame:
    if not filter_col or not filter_values:
        return df
    col = normalize_col_name(filter_col)
    if col not in df.columns:
        raise KeyError(f"Filter column '{col}' not found in columns: {list(df.columns)}")
    allowed = {str(v).strip().casefold() for v in filter_values}
    mask = df[col].astype(str).str.strip().str.casefold().isin(allowed)
    return df.loc[mask].copy().reset_index(drop=True)


def _apply_mapping_and_scales(
    df: pd.DataFrame,
    column_mapping: Dict[str, str],
    unit_scales: Dict[str, float],
    preserve_unmapped: bool = True,
) -> pd.DataFrame:
    normalized_map = {normalize_col_name(k): v for k, v in column_mapping.items()}
    out = df.copy()
    for src_col, dst_col in normalized_map.items():
        if src_col in out.columns:
            out[dst_col] = out[src_col]
            if not preserve_unmapped and src_col != dst_col:
                out.drop(columns=[src_col], inplace=True)

    for col, scale in unit_scales.items():
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce") * float(scale)
    return out


def load_buildings_gdf(config: SiteConfig, target_crs: CRS) -> gpd.GeoDataFrame:
    """Load building footprint vector polygons, clean geometries, and reproject to target_crs."""
    bld_cfg: BuildingsConfig = config.buildings
    path = config.resolve_path(bld_cfg.path)
    if not path.exists():
        raise FileNotFoundError(f"Buildings vector not found: {path}")

    read_kwargs: Dict[str, Any] = {"engine": "pyogrio"}
    if bld_cfg.layer:
        read_kwargs["layer"] = bld_cfg.layer
    gdf = gpd.read_file(path, **read_kwargs)

    if gdf.crs is None:
        raise ValueError(f"Buildings layer {path} has no CRS defined.")
    if CRS.from_user_input(gdf.crs) != target_crs:
        gdf = gdf.to_crs(target_crs)

    gdf = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty].copy()
    gdf["geometry"] = gdf["geometry"].apply(lambda g: g if g.is_valid else make_valid(g))
    gdf = gdf[gdf.geometry.geom_type.isin(["Polygon", "MultiPolygon"])].copy().reset_index(drop=True)

    names = pd.Series([""] * len(gdf), index=gdf.index, dtype="object")
    for nf in bld_cfg.name_fields:
        if nf in gdf.columns:
            cand = gdf[nf].fillna("").astype(str).str.strip()
            names = names.where(names != "", cand)
    fallback_ids = pd.Series([f"Building_{i + 1}" for i in range(len(gdf))], index=gdf.index)
    gdf["building_name"] = names.where(names != "", fallback_ids)
    return gdf


def load_entrances_gdf(config: SiteConfig, target_crs: CRS) -> gpd.GeoDataFrame:
    """Load entrance points from GeoPackage/GeoJSON/SHP or coordinate CSV and normalize schema."""
    ent_cfg: EntrancesConfig = config.entrances
    path = config.resolve_path(ent_cfg.path)
    if not path.exists():
        raise FileNotFoundError(f"Entrances file not found: {path}")

    suffix = path.suffix.lower()
    if suffix == ".csv":
        df = pd.read_csv(path, encoding="utf-8-sig")
        df.columns = [normalize_col_name(c) for c in df.columns]
        df = _apply_filter(df, ent_cfg.filter_col, ent_cfg.filter_values)
        if not ent_cfg.x_col or not ent_cfg.y_col:
            raise ValueError("entrances.x_col and entrances.y_col are required for CSV entrance inputs.")
        if ent_cfg.x_col not in df.columns or ent_cfg.y_col not in df.columns:
            raise KeyError(f"Coordinate columns ({ent_cfg.x_col}, {ent_cfg.y_col}) missing in {path}")
        xs = pd.to_numeric(df[ent_cfg.x_col], errors="coerce")
        ys = pd.to_numeric(df[ent_cfg.y_col], errors="coerce")
        valid_xy = xs.notna() & ys.notna()
        df = df.loc[valid_xy].copy().reset_index(drop=True)
        geom = [Point(float(x), float(y)) for x, y in zip(xs[valid_xy], ys[valid_xy])]
        src_crs = CRS.from_user_input(ent_cfg.source_crs) if ent_cfg.source_crs else target_crs
        gdf = gpd.GeoDataFrame(df, geometry=geom, crs=src_crs)
    else:
        read_kwargs: Dict[str, Any] = {"engine": "pyogrio"}
        if ent_cfg.layer:
            read_kwargs["layer"] = ent_cfg.layer
        gdf = gpd.read_file(path, **read_kwargs)
        gdf.columns = [normalize_col_name(c) if c != gdf.geometry.name else c for c in gdf.columns]
        gdf = _apply_filter(gdf, ent_cfg.filter_col, ent_cfg.filter_values)
        if gdf.crs is None:
            if not ent_cfg.source_crs:
                raise ValueError(f"Entrances vector {path} lacks CRS and entrances.source_crs is unset.")
            gdf = gdf.set_crs(CRS.from_user_input(ent_cfg.source_crs))
        gdf = gpd.GeoDataFrame(gdf, geometry=gdf.geometry.name, crs=gdf.crs)

    if CRS.from_user_input(gdf.crs) != target_crs:
        gdf = gdf.to_crs(target_crs)

    # Preserve geometry column separately around dataframe mapping
    geom_col = gdf.geometry.name
    mapped_df = _apply_mapping_and_scales(
        pd.DataFrame(gdf.drop(columns=[geom_col])),
        ent_cfg.column_mapping,
        ent_cfg.unit_scales,
        preserve_unmapped=True,
    )
    if "door_id" not in mapped_df.columns:
        id_col = normalize_col_name(ent_cfg.id_col)
        if id_col not in mapped_df.columns:
            raise KeyError(f"Entrance ID column '{id_col}' not found in {path}")
        mapped_df["door_id"] = mapped_df[id_col].astype(str).str.strip()
    else:
        mapped_df["door_id"] = mapped_df["door_id"].astype(str).str.strip()

    out_gdf = gpd.GeoDataFrame(mapped_df, geometry=gdf.geometry.values, crs=target_crs)
    return out_gdf


def merge_bim_attributes(entrances_gdf: gpd.GeoDataFrame, config: SiteConfig) -> gpd.GeoDataFrame:
    """Optionally join and enrich entrance GeoDataFrame with an external BIM schedule."""
    bim_cfg: Optional[BIMTableConfig] = config.bim_table
    if bim_cfg is None:
        return entrances_gdf

    path = config.resolve_path(bim_cfg.path)
    if not path.exists():
        raise FileNotFoundError(f"BIM table not found: {path}")

    bim_df = _read_tabular(
        path,
        sheet_name=bim_cfg.sheet_name,
        header_row=bim_cfg.header_row,
        expand_merged=bim_cfg.expand_merged_cells,
    )
    bim_df = _apply_filter(bim_df, bim_cfg.filter_col, bim_cfg.filter_values)
    bim_df = _apply_mapping_and_scales(
        bim_df,
        bim_cfg.column_mapping,
        bim_cfg.unit_scales,
        preserve_unmapped=True,
    )

    key_ent = bim_cfg.join_key_entrances
    key_bim = bim_cfg.join_key_bim
    if key_ent not in entrances_gdf.columns:
        raise KeyError(f"Join key '{key_ent}' missing in entrances table.")
    if key_bim not in bim_df.columns:
        raise KeyError(f"Join key '{key_bim}' missing in BIM table {path}.")

    bim_df["_join_key"] = bim_df[key_bim].astype(str).str.strip()
    bim_df = bim_df.drop_duplicates(subset=["_join_key"], keep="first")
    bim_lookup = bim_df.set_index("_join_key")

    out = entrances_gdf.copy()
    ent_keys = out[key_ent].astype(str).str.strip()
    override_set = set(bim_cfg.override_fields or [])
    candidate_cols = [c for c in bim_lookup.columns if c not in {key_bim}]

    for col in candidate_cols:
        mapped_vals = ent_keys.map(bim_lookup[col])
        if col not in out.columns:
            out[col] = mapped_vals
        elif col in override_set:
            out[col] = mapped_vals.where(mapped_vals.notna(), out[col])
        else:
            out[col] = out[col].where(out[col].notna(), mapped_vals)

    return out
