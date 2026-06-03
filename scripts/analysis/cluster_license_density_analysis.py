# K-means clustering of counties by seasonal NDVI; license density applied post-cluster.

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from cluster_spark import build_spark_session, fit_kmeans, prepare_ndvi_wide
from cluster_support import (
    LICENSE_GAP_STD_MULTIPLIER,
    ORDINANCE_OUTPUT_COLS,
    add_license_gap_metrics,
    load_ordinance_lookup,
    output_path_for_k,
    print_k_results,
    print_ordinance_summary,
)
from ndvi_paths import resolve_ndvi_parquet

REPO_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_NDVI_DIR = REPO_ROOT / "data" / "processed" / "sentinel_2"
LICENSE_CSV = REPO_ROOT / "data" / "processed" / "ca_dcc_license" / "county_ndvi_license_features.csv"
ORDINANCE_CSV = REPO_ROOT / "data" / "raw" / "ca_dcc_ordinance" / "ca_dcc_cultivation_ordinance_2022.csv"
OUTPUT_DIR = REPO_ROOT / "data" / "processed" / "sentinel_2"

FEATURE_COLS = ["mean_ndvi_spring", "mean_ndvi_summer", "mean_ndvi_fall"]
DEFAULT_K_VALUES = [2, 3, 4]
SEED = 42


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Cluster counties by seasonal NDVI (PySpark K-means).")
    parser.add_argument("--ndvi-parquet", type=Path, default=resolve_ndvi_parquet(PROCESSED_NDVI_DIR))
    parser.add_argument("--license-csv", type=Path, default=LICENSE_CSV)
    parser.add_argument("--k-values", type=int, nargs="+", default=DEFAULT_K_VALUES)
    parser.add_argument("--required-years", type=int, nargs="+", default=None)
    parser.add_argument("--output-suffix", default="")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    ndvi_parquet = args.ndvi_parquet.resolve()
    license_csv = args.license_csv.resolve()

    if not ndvi_parquet.exists():
        print(f"error: NDVI parquet not found: {ndvi_parquet}", file=sys.stderr)
        return 1
    if not license_csv.exists():
        print(f"error: license CSV not found: {license_csv}", file=sys.stderr)
        return 1

    try:
        import pandas as pd
    except ImportError as exc:
        print(f"error: missing dep ({exc})", file=sys.stderr)
        return 1

    try:
        ordinance_pd = load_ordinance_lookup(ORDINANCE_CSV)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print_ordinance_summary(ordinance_pd)

    licenses_pd = pd.read_csv(license_csv)
    if "county_name" not in licenses_pd.columns:
        print("error: license CSV missing county_name", file=sys.stderr)
        return 1

    try:
        spark = build_spark_session(app_name="cluster_license_density_analysis")
    except (ImportError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    try:
        try:
            df_wide, n_counties = prepare_ndvi_wide(
                spark,
                ndvi_parquet,
                feature_cols=FEATURE_COLS,
                required_years=args.required_years,
            )
        except ValueError:
            return 1

        print(f"Loaded {n_counties} counties from {ndvi_parquet.name}\n")
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        license_cols = [
            "county_name",
            "n_cult_active",
            "n_cult_limited_ops",
            "n_cult_all",
            "n_processor_only",
        ]

        for k in args.k_values:
            if k < 2:
                print(f"skipping k={k} (must be >= 2)", file=sys.stderr)
                continue
            if k > n_counties:
                print(f"skipping k={k} (max {n_counties} counties)", file=sys.stderr)
                continue

            print(f"{'=' * 72}\n=== k = {k} ===\n{'=' * 72}")

            preds_pd, wcss = fit_kmeans(df_wide, k=k, feature_cols=FEATURE_COLS, seed=SEED)
            joined = preds_pd.merge(licenses_pd[license_cols], on="county_name", how="left")
            for col in license_cols[1:]:
                joined[col] = joined[col].fillna(0).astype(int)
            joined = joined.merge(ordinance_pd[ORDINANCE_OUTPUT_COLS], on="county_name", how="left")

            missing_ord = sorted(joined.loc[joined["cultivation_allowed"].isna(), "county_name"])
            if missing_ord:
                print(f"error: missing ordinance rows for: {missing_ord}", file=sys.stderr)
                return 1

            joined["cultivation_allowed"] = joined["cultivation_allowed"].astype(bool)
            joined = add_license_gap_metrics(joined, std_multiplier=LICENSE_GAP_STD_MULTIPLIER)
            joined = joined.sort_values(["cluster", "county_name"]).reset_index(drop=True)

            print_k_results(joined, k, wcss, std_multiplier=LICENSE_GAP_STD_MULTIPLIER)

            out_path = output_path_for_k(OUTPUT_DIR, k, args.output_suffix)
            joined.to_csv(out_path, index=False)
            print(f"\nWrote {out_path}\n")

        return 0
    finally:
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
