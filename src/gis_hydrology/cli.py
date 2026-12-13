"""CLI entrypoint for the site-agnostic GIS hydrology preprocessing engine."""

import argparse
import json
import logging
from pathlib import Path

from .config import load_site_config
from .pipeline import run_gis_pipeline


def _configure_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Site-agnostic BIM-GIS hydrology preprocessing pipeline (DTM -> Slope/Burn/FD8 -> Site Package)."
    )
    parser.add_argument(
        "--config",
        required=True,
        help="Path to site configuration file (.yaml / .yml / .json).",
    )
    parser.add_argument(
        "--mode",
        choices=["full", "reuse"],
        default="full",
        help="'full': run end-to-end from raw DTM tiles via WhiteboxTools; 'reuse': reuse precomputed rasters.",
    )
    parser.add_argument(
        "--site-id",
        default=None,
        help="Optional override for site.site_id (useful for test runs).",
    )
    parser.add_argument(
        "--output-root",
        default=None,
        help="Optional override for export.output_root.",
    )
    parser.add_argument(
        "--buffer-radius",
        type=float,
        default=None,
        help="Optional override for hydrology.entrance_buffer_radius_m (meters).",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable debug logging.",
    )
    args = parser.parse_args()

    _configure_logging(verbose=args.verbose)
    cfg = load_site_config(Path(args.config))
    if args.site_id:
        cfg.site.site_id = args.site_id
    if args.output_root:
        cfg.export.output_root = args.output_root
    if args.buffer_radius is not None:
        cfg.hydrology.entrance_buffer_radius_m = float(args.buffer_radius)

    manifest = run_gis_pipeline(cfg, mode=args.mode)
    print("\n=== Site Package Summary ===")
    print(json.dumps(
        {
            "site_id": manifest["site_id"],
            "mode": manifest["pipeline_mode"],
            "projected_crs": manifest["projected_crs"],
            "dtm_resolution_m": manifest["dtm_resolution_m"],
            "door_count": manifest["door_count"],
            "building_count": manifest["building_count"],
            "validation_summary": manifest.get("validation_summary"),
        },
        ensure_ascii=False,
        indent=2,
    ))


if __name__ == "__main__":
    main()
