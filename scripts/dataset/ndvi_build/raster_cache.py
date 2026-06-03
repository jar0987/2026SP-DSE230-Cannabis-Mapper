# GeoTIFF cache read/write and NDVI summaries.

from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_bounds

from ndvi_build.models import CountyGeometry, SeasonWindow


def slug_for_filename(text: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in text)


def ndvi_raster_path(
    raster_dir: Path,
    county: CountyGeometry,
    window: SeasonWindow,
    year: int,
    resolution: int,
) -> Path:
    stem = f"ndvi_{slug_for_filename(county.name)}_{year}_{window.name}"
    return raster_dir / f"{stem}.tif"


def save_ndvi_geotiff(
    path: Path,
    ndvi: np.ndarray,
    valid: np.ndarray,
    bbox: tuple[float, float, float, float],
    size: tuple[int, int],
) -> None:
    minx, miny, maxx, maxy = bbox
    width_px, height_px = size[0], size[1]
    if ndvi.shape != (height_px, width_px) or valid.shape != (height_px, width_px):
        raise ValueError(
            f"Raster shape {ndvi.shape} does not match expected (height, width)=({height_px}, {width_px})."
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    transform = from_bounds(minx, miny, maxx, maxy, width_px, height_px)
    valid_f = valid.astype("float32", copy=False)
    stack = np.stack([ndvi.astype("float32", copy=False), valid_f], axis=0)
    profile: dict = {
        "driver": "GTiff",
        "width": width_px,
        "height": height_px,
        "count": 2,
        "dtype": "float32",
        "transform": transform,
        "compress": "deflate",
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(stack)
        dst.set_band_description(1, "median_ndvi_mosaic")
        dst.set_band_description(2, "valid_mask_0_or_1")


def load_ndvi_geotiff(path: Path) -> tuple[np.ndarray, np.ndarray, tuple[int, int]]:
    with rasterio.open(path) as src:
        if src.count < 2:
            raise ValueError(f"Expected at least 2 bands in {path}, found {src.count}.")
        ndvi = src.read(1).astype("float32", copy=False)
        valid = (src.read(2) > 0.5).astype("uint8", copy=False)
        size = (int(src.width), int(src.height))
    return ndvi, valid, size


def summarize_ndvi(ndvi: np.ndarray, valid: np.ndarray) -> dict[str, float | int | None]:
    values = ndvi[(valid > 0) & np.isfinite(ndvi)]
    if values.size == 0:
        return {
            "mean_ndvi": None,
            "median_ndvi": None,
            "std_ndvi": None,
            "min_ndvi": None,
            "max_ndvi": None,
            "valid_pixel_count": 0,
        }

    return {
        "mean_ndvi": float(np.mean(values)),
        "median_ndvi": float(np.median(values)),
        "std_ndvi": float(np.std(values)),
        "min_ndvi": float(np.min(values)),
        "max_ndvi": float(np.max(values)),
        "valid_pixel_count": int(values.size),
    }
