# Build county-season Sentinel-2 NDVI aggregates via CDSE (GeoTIFF cache + parquet).

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ndvi_build.cdse_client import build_cdse_config
from ndvi_build.constants import DEFAULT_SEASONS
from ndvi_build.geometry import load_county_geometries
from ndvi_build.outputs import output_rows, planned_rows, print_plan


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def parquet_engine_available() -> bool:
    try:
        import pyarrow  # noqa: F401
    except ImportError:
        return False
    return True


def load_pipeline_config(config_path: Path) -> dict:
    with config_path.open(encoding="utf-8") as handle:
        return json.load(handle)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build county-season Sentinel-2 NDVI aggregates.")
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="JSON defaults (counties, seasons, years, paths). See config/pipeline_defaults.json.",
    )
    parser.add_argument("--year", type=int, nargs="+", default=None)
    parser.add_argument("--seasons", nargs="+", default=None, choices=list(DEFAULT_SEASONS))
    parser.add_argument("--counties", nargs="+", default=None)
    parser.add_argument(
        "--geometry-source",
        choices=["tiger-bbox", "tiger"],
        default=None,
    )
    parser.add_argument(
        "--county-zip",
        type=Path,
        default=None,
    )
    parser.add_argument("--resolution", type=int, default=None)
    parser.add_argument("--max-cloud-cover", type=float, default=60.0)
    parser.add_argument("--max-dimension", type=int, default=2500)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--output-name", default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--raster-dir", type=Path, default=None)
    parser.add_argument("--tabular-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    root = repo_root()
    cfg: dict = {}
    if args.config is not None:
        cfg = load_pipeline_config(args.config if args.config.is_absolute() else root / args.config)

    if args.counties is None:
        args.counties = cfg.get("counties")
    if not args.counties:
        raise ValueError("counties required: pass --counties or --config with a counties list")
    if args.seasons is None:
        args.seasons = cfg.get("seasons", ["summer"])
    if args.year is None:
        args.year = cfg.get("years", [2024])
    if args.geometry_source is None:
        args.geometry_source = cfg.get("geometry_source", "tiger-bbox")
    if args.resolution is None:
        args.resolution = cfg.get("resolution_m", 1000)
    if args.output_dir is None:
        out = cfg.get("output_dir", "data/processed/sentinel_2")
        args.output_dir = Path(out) if Path(out).is_absolute() else root / out
    if args.output_name is None:
        args.output_name = cfg.get("output_name", "county_seasonal_ndvi")
    if args.raster_dir is None and cfg.get("raster_dir"):
        raster = cfg["raster_dir"]
        args.raster_dir = Path(raster) if Path(raster).is_absolute() else root / raster
    if args.county_zip is None:
        args.county_zip = root / "data/raw/us_federal_census/county/tl_2024_us_county.zip"

    if args.tabular_only and args.raster_dir is not None:
        print("warning: --tabular-only ignores --raster-dir.", file=sys.stderr)
    return args


def main() -> int:
    args = parse_args()
    root = repo_root()

    counties = load_county_geometries(
        county_names=args.counties,
        geometry_source=args.geometry_source,
        county_zip=args.county_zip,
    )
    plan = planned_rows(
        counties=counties,
        years=args.year,
        seasons=args.seasons,
        resolution=args.resolution,
        limit=args.limit,
    )
    print_plan(
        plan=plan,
        resolution=args.resolution,
        raster_dir=args.raster_dir,
        tabular_only=args.tabular_only,
    )

    if args.dry_run:
        return 0

    attempt_parquet = parquet_engine_available()
    if not attempt_parquet:
        print("warning: pyarrow missing; CSV only.", file=sys.stderr)

    cdse_config_builder = lambda: build_cdse_config(root)
    csv_path, parquet_path, wrote_any = output_rows(
        cdse_config_builder=cdse_config_builder,
        plan=plan,
        output_dir=args.output_dir,
        output_name=args.output_name,
        resolution=args.resolution,
        max_cloud_cover=args.max_cloud_cover,
        max_dimension=args.max_dimension,
        raster_dir=args.raster_dir,
        tabular_only=args.tabular_only,
        force=args.force,
        attempt_parquet=attempt_parquet,
    )

    print(f"wrote {csv_path}")
    if attempt_parquet and wrote_any and parquet_path.is_file():
        print(f"wrote {parquet_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
