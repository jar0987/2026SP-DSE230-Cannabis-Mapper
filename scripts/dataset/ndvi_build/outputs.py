# CSV/parquet output helpers for county-season NDVI rows.

from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable, Iterable

import pandas as pd

from ndvi_build.cdse_client import planned_size, request_ndvi
from ndvi_build.models import CountyGeometry, SeasonWindow
from ndvi_build.raster_cache import (
    load_ndvi_geotiff,
    ndvi_raster_path,
    save_ndvi_geotiff,
    summarize_ndvi,
)


def output_paths(output_dir: Path, output_name: str) -> tuple[Path, Path]:
    return output_dir / f"{output_name}.csv", output_dir / f"{output_name}.parquet"


def row_key(row: dict) -> tuple[str, str, int, int, str]:
    return (
        str(row["county_name"]),
        str(row["season"]),
        int(row["year"]),
        int(row["resolution_m"]),
        str(row["geometry_source"]),
    )


def planned_rows(
    counties: list[CountyGeometry],
    years: list[int],
    seasons: list[str],
    resolution: int,
    limit: int | None,
) -> list[tuple[CountyGeometry, SeasonWindow, int]]:
    from ndvi_build.geometry import season_windows

    rows: list[tuple[CountyGeometry, SeasonWindow, int]] = []
    for year in years:
        windows = season_windows(year, seasons)
        for county in counties:
            for window in windows:
                rows.append((county, window, year))
    if limit is not None:
        return rows[:limit]
    return rows


def load_existing_rows(csv_path: Path) -> list[dict]:
    if not csv_path.exists():
        return []
    return pd.read_csv(csv_path).to_dict("records")


def write_rows(
    rows: list[dict],
    csv_path: Path,
    parquet_path: Path,
    *,
    attempt_parquet: bool,
) -> bool:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(rows).sort_values(["county_name", "season", "year"])
    frame.to_csv(csv_path, index=False)

    if not attempt_parquet:
        return False

    parquet_frame = frame.copy()
    if "county_fips" in parquet_frame.columns:
        parquet_frame["county_fips"] = parquet_frame["county_fips"].astype("string")

    try:
        parquet_frame.to_parquet(parquet_path, index=False)
        return True
    except (ImportError, OSError, ValueError, RuntimeError) as exc:
        print(f"warning: parquet write failed ({exc}); CSV written.", file=sys.stderr)
        return False


def output_rows(
    cdse_config_builder: Callable[[], object] | None,
    plan: list[tuple[CountyGeometry, SeasonWindow, int]],
    *,
    output_dir: Path,
    output_name: str,
    resolution: int,
    max_cloud_cover: float,
    max_dimension: int,
    raster_dir: Path | None,
    tabular_only: bool,
    force: bool,
    attempt_parquet: bool,
) -> tuple[Path, Path, bool]:
    csv_path, parquet_path = output_paths(output_dir, output_name)
    rows = load_existing_rows(csv_path)
    existing = {row_key(row) for row in rows}
    wrote_any = False
    cdse_config: object | None = None

    for county, window, year in plan:
        candidate = {
            "county_name": county.name,
            "season": window.name,
            "year": year,
            "resolution_m": resolution,
            "geometry_source": county.geometry_source,
        }
        if row_key(candidate) in existing and not force:
            print(f"skip existing: {county.name} {window.name} {year}")
            continue

        use_raster_cache = raster_dir is not None and not tabular_only
        cache_path: Path | None = None
        if use_raster_cache:
            cache_path = ndvi_raster_path(
                raster_dir=raster_dir,
                county=county,
                window=window,
                year=year,
                resolution=resolution,
            )

        load_from_disk = (
            use_raster_cache
            and cache_path is not None
            and cache_path.is_file()
            and not force
        )
        if load_from_disk:
            print(f"cache: {cache_path}")
            ndvi, valid, size = load_ndvi_geotiff(cache_path)
        else:
            print(f"cdse: {county.name} {window.name} {year}")
            if cdse_config is None:
                if cdse_config_builder is None:
                    raise RuntimeError(
                        "CDSE credentials are required to rebuild missing NDVI rows, "
                        "but no CDSE config builder was provided. "
                        "Ensure the expected NDVI CSV/parquet exists, or set "
                        "CDSE_CLIENT_ID / CDSE_CLIENT_SECRET in a repo-root .env."
                    )
                cdse_config = cdse_config_builder()
            ndvi, valid, size = request_ndvi(
                config=cdse_config,
                county=county,
                window=window,
                resolution=resolution,
                max_cloud_cover=max_cloud_cover,
                max_dimension=max_dimension,
            )
            if use_raster_cache and cache_path is not None:
                save_ndvi_geotiff(
                    path=cache_path,
                    ndvi=ndvi,
                    valid=valid,
                    bbox=county.bbox,
                    size=size,
                )

        row = {
            "county_fips": county.county_fips,
            "county_name": county.name,
            "season": window.name,
            "year": year,
            "start_date": window.start_date,
            "end_date": window.end_date,
            "geometry_source": county.geometry_source,
            "resolution_m": resolution,
            "request_width_px": size[0],
            "request_height_px": size[1],
            "cloud_mask_method": "per-pixel median NDVI from cached GeoTIFF",
            "source": "Sentinel-2 L2A via CDSE Sentinel Hub Process API",
            **summarize_ndvi(ndvi, valid),
        }

        rows = [existing_row for existing_row in rows if row_key(existing_row) != row_key(row)]
        rows.append(row)
        existing.add(row_key(row))
        write_rows(rows, csv_path, parquet_path, attempt_parquet=attempt_parquet)
        wrote_any = True

    return csv_path, parquet_path, wrote_any


def print_plan(
    plan: list[tuple[CountyGeometry, SeasonWindow, int]],
    resolution: int,
    raster_dir: Path | None,
    tabular_only: bool,
) -> None:
    for county, window, year in plan:
        size = planned_size(county, resolution)
        line = f"plan: {county.name} {window.name} {year} size={size}"
        if raster_dir is not None and not tabular_only:
            cache_path = ndvi_raster_path(
                raster_dir=raster_dir,
                county=county,
                window=window,
                year=year,
                resolution=resolution,
            )
            state = "cached" if cache_path.is_file() else "fetch"
            line += f" raster={state}"
        print(line)
