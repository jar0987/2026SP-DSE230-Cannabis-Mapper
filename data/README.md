# Data Directory

| Subfolder | Purpose |
|-----------|---------|
| `raw/` | Source inputs (DCC license CSV, TIGER shapefiles, CDSE NDVI GeoTIFFs) |
| `processed/` | Pipeline outputs (parquet, cluster CSVs, visualizations) |
| `interim/` | Intermediate checkpoints (safe to delete and rebuild) |

The submission ZIP includes prepared files under `data/raw/`. See [how_to_load_raw_data.md](../docs/how_to_load_raw_data.md).
