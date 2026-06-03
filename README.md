# Cannabis Mapper (DSE 230)

County-level California cannabis cultivation **prioritization** using seasonal Sentinel-2 NDVI, DCC cultivation licenses, county ordinance status, and TIGER county boundaries (45-county pool, 2020-2025).

**Docs:** [how_to_load_raw_data.md](./docs/how_to_load_raw_data.md) · [software_requirements.md](./docs/software_requirements.md) · [pipeline_overview.md](./docs/pipeline_overview.md)

---

## Authors / Contributors

- Kiah Wenger
- Jake Ramirez

---

## Quick start (submission package)

You should receive **one ZIP** that contains this repo and the prepared raw data together (for example `DSE230_Cannabis_Mapper_Submission_YYYYMMDD.zip`).

1. Extract the ZIP to a folder and open a terminal there (Git Bash on Windows).
2. Confirm `data/raw/sentinel_2/cdse_ndvi/` exists (NDVI GeoTIFF cache is already inside the package).
3. Run:

```bash
bash scripts/setup_local_env.sh
bash scripts/run_all.sh
```

For a faster re-run after the first successful build (parquet already exists):

```bash
bash scripts/run_all.sh --only-analysis
```

Outputs go to `data/processed/`. **Java 17+** is required for PySpark K-means. See [software_requirements.md](./docs/software_requirements.md).

---

## What this project does

- **Goal:** rank counties for future human or pixel-level follow-up (not illegal-grow detection).
- **Data:** DCC licenses, county ordinances, TIGER counties, Sentinel-2 NDVI (45 counties, 2020-2025).
- **Method:** PySpark MLlib K-means on seasonal NDVI; license and ordinance rules applied after clustering.

---

## Pipeline

| Phase | Step                                                              |
| ----- | ----------------------------------------------------------------- |
| 1     | `scripts/setup_local_env.sh`                                      |
| 2     | Raw data already in `data/raw/` (included in submission ZIP)      |
| 3     | `build_county_seasonal_ndvi.py` (`config/pipeline_defaults.json`) |
| 4     | Join -> EDA -> cluster -> choropleth -> supplemental plots        |

CDSE credentials are only needed to rebuild missing NDVI rasters from the API. See [cdse_sentinel2_setup.md](./docs/cdse_sentinel2_setup.md).
