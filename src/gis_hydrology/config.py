"""Configuration schema and YAML/JSON loader for site-agnostic GIS hydrology."""

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import yaml


@dataclass
class SiteMeta:
    site_id: str
    site_name: str
    description: str = ""


@dataclass
class DTMConfig:
    paths: List[str]
    include_regex: Optional[str] = None
    exclude_regex: Optional[str] = None
    fallback_crs: Optional[str] = None
    target_crs: Optional[str] = None
    nodata: float = -9999.0
    min_valid_elev: Optional[float] = None


@dataclass
class BuildingsConfig:
    path: str
    layer: Optional[str] = None
    name_fields: List[str] = field(default_factory=lambda: ["name:en", "name"])
    building_name_map: Dict[str, str] = field(default_factory=dict)
    clip_to_dtm: bool = True
    stat_buffer_m: float = 2.0


@dataclass
class EntrancesConfig:
    path: str
    layer: Optional[str] = None
    source_crs: Optional[str] = None
    x_col: Optional[str] = None
    y_col: Optional[str] = None
    id_col: str = "door_id"
    column_mapping: Dict[str, str] = field(default_factory=dict)
    unit_scales: Dict[str, float] = field(default_factory=dict)
    filter_col: Optional[str] = None
    filter_values: Optional[List[Any]] = None
    reference_compare_cols: Dict[str, str] = field(default_factory=dict)


@dataclass
class BIMTableConfig:
    path: str
    sheet_name: Optional[Union[str, int]] = None
    header_row: int = 0
    expand_merged_cells: bool = True
    join_key_entrances: str = "door_id"
    join_key_bim: str = "door_id"
    filter_col: Optional[str] = None
    filter_values: Optional[List[Any]] = None
    column_mapping: Dict[str, str] = field(default_factory=dict)
    unit_scales: Dict[str, float] = field(default_factory=dict)
    override_fields: List[str] = field(default_factory=list)


@dataclass
class HydrologyConfig:
    min_slope: float = 0.005
    building_burn_height_m: float = 20.0
    breach_method: str = "full"
    breach_dist_m: float = 100.0
    flow_algorithm: str = "fd8"
    entrance_buffer_radius_m: float = 2.0
    fallback_catchment_m2: float = 200.0
    fallback_slope: float = 0.05


@dataclass
class ReuseRastersConfig:
    dtm_merged: Optional[str] = None
    slope_decimal: Optional[str] = None
    slope_percent: Optional[str] = None
    catchment_area: Optional[str] = None


@dataclass
class ExportConfig:
    output_root: str = "output/sites"
    export_overlays: bool = True
    overlay_max_dim: int = 1200
    export_twin_compat_xlsx: bool = True


@dataclass
class SiteConfig:
    site: SiteMeta
    dtm: DTMConfig
    buildings: BuildingsConfig
    entrances: EntrancesConfig
    bim_table: Optional[BIMTableConfig] = None
    hydrology: HydrologyConfig = field(default_factory=HydrologyConfig)
    reuse_rasters: Optional[ReuseRastersConfig] = None
    export: ExportConfig = field(default_factory=ExportConfig)
    base_dir: Path = field(default_factory=Path.cwd)
    config_path: Optional[Path] = None

    def resolve_path(self, raw_path: str) -> Path:
        """Resolve a possibly-relative path (including glob patterns) against base_dir."""
        p = Path(raw_path)
        if p.is_absolute():
            return p
        return (self.base_dir / p).resolve()

    def resolve_glob_or_dir(self, raw_path: str) -> str:
        """Resolve a directory, file, or glob pattern string against base_dir."""
        p = Path(raw_path)
        if p.is_absolute():
            return str(p)
        return str((self.base_dir / raw_path))


def _dict_to_dataclass(cls, data: Optional[Dict[str, Any]], required_keys: Optional[List[str]] = None):
    if data is None:
        return None
    if required_keys:
        missing = [k for k in required_keys if k not in data or data[k] is None]
        if missing:
            raise ValueError(f"Missing required keys for {cls.__name__}: {', '.join(missing)}")
    valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
    filtered = {k: v for k, v in data.items() if k in valid_fields}
    return cls(**filtered)


def load_site_config(path: Union[str, Path]) -> SiteConfig:
    """Load and validate a site configuration YAML or JSON file."""
    cfg_path = Path(path).resolve()
    if not cfg_path.exists():
        raise FileNotFoundError(f"Site config not found: {cfg_path}")

    text = cfg_path.read_text(encoding="utf-8")
    if cfg_path.suffix.lower() == ".json":
        raw = json.loads(text)
    else:
        raw = yaml.safe_load(text)

    if not isinstance(raw, dict):
        raise ValueError(f"Config must be a mapping object: {cfg_path}")

    raw_base = raw.get("base_dir")
    if raw_base:
        base_dir = Path(raw_base)
        if not base_dir.is_absolute():
            base_dir = (cfg_path.parent / base_dir).resolve()
    elif cfg_path.parent.name.lower() == "configs":
        base_dir = cfg_path.parent.parent.resolve()
    else:
        base_dir = cfg_path.parent.resolve()

    site = _dict_to_dataclass(SiteMeta, raw.get("site"), ["site_id", "site_name"])
    dtm_raw = dict(raw.get("dtm") or {})
    if isinstance(dtm_raw.get("paths"), str):
        dtm_raw["paths"] = [dtm_raw["paths"]]
    dtm = _dict_to_dataclass(DTMConfig, dtm_raw, ["paths"])
    buildings = _dict_to_dataclass(BuildingsConfig, raw.get("buildings"), ["path"])
    entrances = _dict_to_dataclass(EntrancesConfig, raw.get("entrances"), ["path"])
    bim_table = _dict_to_dataclass(BIMTableConfig, raw.get("bim_table"), ["path"]) if raw.get("bim_table") else None
    hydrology = _dict_to_dataclass(HydrologyConfig, raw.get("hydrology") or {})
    reuse_rasters = _dict_to_dataclass(ReuseRastersConfig, raw.get("reuse_rasters")) if raw.get("reuse_rasters") else None
    export = _dict_to_dataclass(ExportConfig, raw.get("export") or {})

    if hydrology.flow_algorithm.lower() not in ("fd8", "d8"):
        raise ValueError(f"Unsupported hydrology.flow_algorithm: {hydrology.flow_algorithm}. Expected 'fd8' or 'd8'.")
    hydrology.flow_algorithm = hydrology.flow_algorithm.lower()

    if hydrology.breach_method.lower() not in ("full", "least_cost"):
        raise ValueError(f"Unsupported hydrology.breach_method: {hydrology.breach_method}. Expected 'full' or 'least_cost'.")
    hydrology.breach_method = hydrology.breach_method.lower()

    return SiteConfig(
        site=site,
        dtm=dtm,
        buildings=buildings,
        entrances=entrances,
        bim_table=bim_table,
        hydrology=hydrology,
        reuse_rasters=reuse_rasters,
        export=export,
        base_dir=base_dir,
        config_path=cfg_path,
    )
