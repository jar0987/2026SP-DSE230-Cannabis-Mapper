# How to Load Raw Data

The **recommended path** is the combined course submission ZIP (repo + data in one archive). Advanced paths rebuild raw data from public sources.

---

## Option 1: Combined submission ZIP (recommended)

1. Extract `DSE230_Cannabis_Mapper_Submission_YYYYMMDD.zip` (or similarly named) to a folder.
2. Confirm `data/raw/sentinel_2/cdse_ndvi/` exists (810 GeoTIFFs for 45 counties, 2020-2025).
3. Run:

```bash
bash scripts/setup_local_env.sh
bash scripts/run_all.sh
```

Re-run analysis only after `data/processed/sentinel_2/county_seasonal_ndvi.parquet` exists:

```bash
bash scripts/run_all.sh --only-analysis
```

---

## Option 2: Data-only ZIP

Partial bundle: extract NDVI cache to `data/raw/sentinel_2/cdse_ndvi/` and add DCC license, ordinance, and TIGER county files under `data/raw/` before running the pipeline.

```text
data/raw/sentinel_2/cdse_ndvi/*.tif
```

---

## Option 3: Download from source (advanced)

Rebuild all raw inputs from APIs and manual exports. Requires CDSE credentials and significant setup time.

1. Export DCC license CSV from [DCC Unified License Search](https://search.cannabis.ca.gov/)
   and place at `data/raw/ca_dcc_license/ca_dcc_uls_export_20260510.csv`.
2. Set up Copernicus CDSE API credentials (see [cdse_sentinel2_setup.md](./cdse_sentinel2_setup.md)).
3. Run:

```bash
bash scripts/run_all.sh
```

**Next:** [software_requirements.md](./software_requirements.md)
