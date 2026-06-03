# Repo paths and output naming conventions.

from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]

TIGER_ZIP = REPO_ROOT / "data" / "raw" / "us_federal_census" / "county" / "tl_2024_us_county.zip"
TIGER_SHP = REPO_ROOT / "data" / "raw" / "us_federal_census" / "county" / "tl_2024_us_county.shp"

CLUSTER_CSV_TEMPLATE = (
    REPO_ROOT / "data" / "processed" / "sentinel_2" / "cluster_license_density_k{k}.csv"
)
OUTPUT_DIR = REPO_ROOT / "data" / "processed" / "sentinel_2"

DEFAULT_K_VALUES = [3, 4]
CA_STATEFP = "06"
CA_ALBERS_EPSG = 3310


def cluster_csv_path(k: int, suffix: str = "") -> Path:
    clean_suffix = suffix.strip().strip("_")
    if clean_suffix:
        return OUTPUT_DIR / f"cluster_license_density_k{k}_{clean_suffix}.csv"
    return Path(str(CLUSTER_CSV_TEMPLATE).format(k=k))


def output_png_path(k: int, suffix: str = "") -> Path:
    clean_suffix = f"_{suffix.strip().strip('_')}" if suffix.strip() else ""
    return OUTPUT_DIR / f"cluster_license_choropleth_k{k}{clean_suffix}.png"
