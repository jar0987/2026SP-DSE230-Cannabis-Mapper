# Resolve NDVI parquet path.

from __future__ import annotations

from pathlib import Path


def resolve_ndvi_parquet(processed_dir: Path) -> Path:
    return processed_dir / "county_seasonal_ndvi.parquet"
