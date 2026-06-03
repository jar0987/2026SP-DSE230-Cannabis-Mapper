# Copernicus CDSE Sentinel-2 Setup

Sentinel-2 L2A imagery comes from the [Copernicus Data Space Ecosystem (CDSE)](https://dataspace.copernicus.eu/). The submission package uses a prepared GeoTIFF cache under `data/raw/sentinel_2/cdse_ndvi/`. Live CDSE API fetch is not included in this package — skip this doc and run `bash scripts/run_all.sh` (or `--only-analysis` after parquet exists).

---

## When you need CDSE

| Path | CDSE required? |
|------|----------------|
| Submission ZIP with cached TIFs | No |
| Full pipeline (`bash scripts/run_all.sh`) | No (reads cached GeoTIFFs) |

---

## Setup

1. Create a free account: https://dataspace.copernicus.eu/
2. Create OAuth client credentials in the CDSE Sentinel Hub dashboard.
3. Copy `.env.example` to `.env` at the repo root:

```bash
CDSE_CLIENT_ID=your_client_id
CDSE_CLIENT_SECRET=your_client_secret
```

Do not commit `.env`.

---

## Pipeline usage

NDVI feature build:

```text
scripts/dataset/build_county_seasonal_ndvi.py
```

Defaults (counties, seasons, years) live in `config/pipeline_defaults.json`.

```bash
# Full pipeline (setup + NDVI + analysis)
bash scripts/run_all.sh

# NDVI build only (venv active)
python scripts/dataset/build_county_seasonal_ndvi.py --config config/pipeline_defaults.json

# Dry-run plan (no API calls)
python scripts/dataset/build_county_seasonal_ndvi.py --config config/pipeline_defaults.json --dry-run
```

Outputs:

```text
data/processed/sentinel_2/county_seasonal_ndvi.parquet
data/processed/sentinel_2/county_seasonal_ndvi.csv
```

Optional GeoTIFF cache: `data/raw/sentinel_2/cdse_ndvi/` (see `--raster-dir` in the script help).

---

## Authentication troubleshooting

If the NDVI build fails on auth:

- `.env` exists in the repo root.
- `CDSE_CLIENT_ID` and `CDSE_CLIENT_SECRET` are set and valid in the dashboard.
- Internet access is available.

Quick check:

```bash
python -c "from dotenv import load_dotenv; load_dotenv(); import os; print(os.getenv('CDSE_CLIENT_ID', 'MISSING'))"
```

Should print a client id, not `MISSING`.

---

## Endpoints (CDSE, not commercial Sentinel Hub)

The code sets these explicitly so `sentinelhub-py` does not use the default commercial URL:

| Setting | URL |
|---------|-----|
| API base | `https://sh.dataspace.copernicus.eu` |
| Token | `https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token` |

Further reading: [Sentinel Hub Python CDSE examples](https://sentinelhub-py.readthedocs.io/en/stable/cdse.html)
