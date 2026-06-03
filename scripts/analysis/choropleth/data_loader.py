# Load TIGER counties and cluster CSVs.

from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd

from .paths import TIGER_ZIP, TIGER_SHP, CA_STATEFP, CA_ALBERS_EPSG


# Return TIGER source path (zip preferred, .shp fallback).
def resolve_tiger_source() -> str:
    if TIGER_ZIP.exists():
        return f"zip://{TIGER_ZIP.as_posix()}"
    if TIGER_SHP.exists():
        return str(TIGER_SHP)
    raise FileNotFoundError(
        f"TIGER county source not found at {TIGER_ZIP} or {TIGER_SHP}. "
        "Ensure tl_2024_us_county.zip exists at data/raw/us_federal_census/county/ (included in the submission ZIP)."
    )


# Load and project California counties from TIGER shapefile.
def load_ca_counties() -> gpd.GeoDataFrame:
    tiger_uri = resolve_tiger_source()
    print(f"Loading TIGER counties from {tiger_uri}")
    counties = gpd.read_file(tiger_uri)
    counties = counties[counties["STATEFP"] == CA_STATEFP].copy()
    counties = counties.to_crs(epsg=CA_ALBERS_EPSG)
    counties = counties.rename(columns={"NAME": "county_name"})
    print(f"  {len(counties)} CA counties projected to EPSG:{CA_ALBERS_EPSG}")
    return counties


# Load cluster assignment CSV.
def load_cluster_csv(csv_path: Path) -> pd.DataFrame:
    if not csv_path.exists():
        print(f"error: cluster CSV not found at {csv_path}", file=sys.stderr)
        raise FileNotFoundError(str(csv_path))
    return pd.read_csv(csv_path)


# Merge county geometries with cluster data, optionally excluding counties from render.
def merge_counties_with_clusters(
    counties: gpd.GeoDataFrame,
    cluster_df: pd.DataFrame,
    exclude_counties: list[str] | None = None,
) -> gpd.GeoDataFrame:
    if exclude_counties:
        before = len(cluster_df)
        mask = cluster_df["county_name"].isin(exclude_counties)
        dropped = sorted(cluster_df.loc[mask, "county_name"].tolist())
        cluster_df = cluster_df[~mask].copy()
        if dropped:
            print(
                f"  render exclusion: dropped {len(dropped)} ({', '.join(dropped)}) "
                f"- pool: {len(cluster_df)} (was {before})"
            )

    return counties.merge(cluster_df, on="county_name", how="left")
