# CDSE Sentinel Hub configuration and NDVI requests.

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from ndvi_build.constants import CDSE_BASE_URL, CDSE_TOKEN_URL
from ndvi_build.models import CountyGeometry, SeasonWindow

if TYPE_CHECKING:
    from sentinelhub import SHConfig


def build_cdse_config(repo_root: Path) -> "SHConfig":
    try:
        from dotenv import load_dotenv
        from sentinelhub import SHConfig
    except ImportError as exc:
        raise RuntimeError(
            "CDSE requests require python-dotenv and sentinelhub. "
            "Install with `pip install -r requirements.txt`."
        ) from exc

    env_path = repo_root / ".env"
    load_dotenv(env_path)

    client_id = os.environ.get("CDSE_CLIENT_ID", "").strip()
    client_secret = os.environ.get("CDSE_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        raise RuntimeError(
            f"Missing CDSE_CLIENT_ID or CDSE_CLIENT_SECRET in {env_path}. "
            "Copy .env.example to .env and fill in CDSE credentials."
        )

    config = SHConfig()
    config.sh_client_id = client_id
    config.sh_client_secret = client_secret
    config.sh_base_url = CDSE_BASE_URL
    config.sh_token_url = CDSE_TOKEN_URL
    return config


def estimate_bbox_dimensions(
    bbox: tuple[float, float, float, float], resolution: int
) -> tuple[int, int]:
    minx, miny, maxx, maxy = bbox
    mid_lat = (miny + maxy) / 2.0
    meters_per_degree_lon = 111_320 * np.cos(np.deg2rad(mid_lat))
    meters_per_degree_lat = 110_574
    width = max(1, int(np.ceil((maxx - minx) * meters_per_degree_lon / resolution)))
    height = max(1, int(np.ceil((maxy - miny) * meters_per_degree_lat / resolution)))
    return width, height


def planned_size(county: CountyGeometry, resolution: int) -> tuple[int, int]:
    return estimate_bbox_dimensions(county.bbox, resolution=resolution)


def request_ndvi(
    config: object,
    county: CountyGeometry,
    window: SeasonWindow,
    resolution: int,
    max_cloud_cover: float,
    max_dimension: int,
) -> tuple[np.ndarray, np.ndarray, tuple[int, int]]:
    raise RuntimeError(
        "Live CDSE API NDVI fetch is not included in this package. "
        "Use the bundled GeoTIFF cache under data/raw/sentinel_2/cdse_ndvi/ "
        "and run build_county_seasonal_ndvi.py without missing cache files."
    )
