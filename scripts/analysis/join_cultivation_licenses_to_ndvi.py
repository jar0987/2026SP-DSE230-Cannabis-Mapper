# Join DCC cultivation license counts to county seasonal NDVI features.

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ndvi_paths import resolve_ndvi_parquet


REPO_ROOT = Path(__file__).resolve().parents[2]
ULS_CSV = REPO_ROOT / "data" / "raw" / "ca_dcc_license" / "ca_dcc_uls_export_20260510.csv"
PROCESSED_NDVI_DIR = REPO_ROOT / "data" / "processed" / "sentinel_2"
OUTPUT_DIR = REPO_ROOT / "data" / "processed" / "ca_dcc_license"
CANONICAL_OUTPUT_BASENAME = "county_ndvi_license_features"
OUTPUT_PNG_NAME = "cultivation_vs_summer_ndvi.png"

REQUIRED_SEASONS = ("spring", "summer", "fall")
SEASON_TO_NDVI_COL = {
    "spring": "spring_ndvi",
    "summer": "summer_ndvi",
    "fall": "fall_ndvi",
}
GEOMETRY_SOURCE_RANK = {
    "tiger_2024_county_bbox": 0,
    "tiger_2024_county_polygon": 1,
    "built_in_bbox": 2,
}


# One row per (county, season, year, resolution); prefer TIGER bbox geometry.
def dedup_ndvi_rows(ndvi: "pd.DataFrame") -> "pd.DataFrame":
    import pandas as pd

    frame = ndvi.copy()
    frame["_geom_rank"] = frame["geometry_source"].map(GEOMETRY_SOURCE_RANK).fillna(99)
    frame = frame.sort_values("_geom_rank")
    dedup_keys = ["county_name", "season"]
    if "year" in frame.columns:
        dedup_keys.append("year")
    if "resolution_m" in frame.columns:
        dedup_keys.append("resolution_m")
    return frame.drop_duplicates(subset=dedup_keys, keep="first").drop(columns=["_geom_rank"])


# Pivot long county-season NDVI to wide spring/summer/fall columns.
def pivot_ndvi_to_wide(ndvi: "pd.DataFrame") -> "pd.DataFrame":
    import pandas as pd

    deduped = dedup_ndvi_rows(ndvi)
    present_seasons = set(deduped["season"].dropna().astype(str).unique())
    missing_seasons = [s for s in REQUIRED_SEASONS if s not in present_seasons]
    if missing_seasons:
        counties = sorted(deduped["county_name"].dropna().astype(str).unique())
        raise ValueError(
            f"NDVI parquet missing season(s): {missing_seasons}. "
            f"Found: {sorted(present_seasons)}. Counties: {len(counties)}. "
            "Re-run build_county_seasonal_ndvi.py with config/pipeline_defaults.json."
        )

    wide = deduped.pivot_table(
        index="county_name",
        columns="season",
        values="mean_ndvi",
        aggfunc="first",
    ).reset_index()
    wide.columns.name = None
    for season, col_name in SEASON_TO_NDVI_COL.items():
        if season in wide.columns:
            wide = wide.rename(columns={season: col_name})
        else:
            wide[col_name] = float("nan")
    return wide


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Join statewide cultivation license counts onto the NDVI parquet, "
            "producing the per-county feature table the K-means clustering reads."
        )
    )
    parser.add_argument(
        "--ndvi-parquet",
        type=Path,
        default=resolve_ndvi_parquet(PROCESSED_NDVI_DIR),
        help="County-season NDVI parquet (default: canonical processed file).",
    )
    parser.add_argument(
        "--output-suffix",
        default="",
        help="Suffix for output CSV/PNG filenames (sensitivity runs).",
    )
    return parser.parse_args()


# Return (features_csv, diagnostic_png) for the requested suffix.
def output_paths_for_suffix(suffix: str) -> tuple[Path, Path]:
    cleaned = suffix.strip().strip("_")
    if cleaned:
        csv = OUTPUT_DIR / f"{CANONICAL_OUTPUT_BASENAME}_{cleaned}.csv"
        png = OUTPUT_DIR / f"cultivation_vs_summer_ndvi_{cleaned}.png"
    else:
        csv = OUTPUT_DIR / f"{CANONICAL_OUTPUT_BASENAME}.csv"
        png = OUTPUT_DIR / OUTPUT_PNG_NAME
    return csv, png


def main() -> int:
    args = parse_args()
    ndvi_parquet = args.ndvi_parquet.resolve()
    output_csv, output_png = output_paths_for_suffix(args.output_suffix)

    if not ULS_CSV.exists():
        print(f"error: ULS CSV not found at {ULS_CSV}", file=sys.stderr)
        return 1
    if not ndvi_parquet.exists():
        print(f"error: NDVI parquet not found at {ndvi_parquet}", file=sys.stderr)
        print(
            "  run scripts/dataset/build_county_seasonal_ndvi.py first",
            file=sys.stderr,
        )
        return 1

    try:
        import pandas as pd
        import matplotlib.pyplot as plt
    except ImportError as exc:
        print(f"error: missing dep ({exc})", file=sys.stderr)
        print("  pip install -r requirements.txt", file=sys.stderr)
        return 1

    # Load ULS and filter to cultivation licenses
    uls = pd.read_csv(
        ULS_CSV,
        dtype={"premiseZipCode": str, "parcelNumber": str},
        low_memory=False,
    )
    print(f"Loaded {len(uls):,} ULS rows from {ULS_CSV.name}")

    license_type = uls["licenseType"].fillna("")
    is_cultivation = license_type.str.contains("Cultivation", regex=False)

    cult = uls.loc[is_cultivation].copy()
    # DCC writes "Cultivation -  Processor" (double space); match on "Processor" substring.
    cult["is_processor"] = (
        cult["licenseType"].fillna("").str.contains("Processor", regex=False)
    )
    status = cult["licenseStatus"].fillna("")
    cult["is_active"] = status == "Active"
    cult["is_limited_ops"] = status.str.contains("Limited", case=False, regex=False)

    print(f"  cultivation rows total:           {len(cult):,}")
    print(f"  Cultivation - Processor subset:   {int(cult['is_processor'].sum()):,}")
    print(f"  Cultivation - non-Processor:      {int((~cult['is_processor']).sum()):,}")

    print("\nlicenseStatus breakdown (cultivation rows, top 10):")
    for status_val, n in cult["licenseStatus"].fillna("(null)").value_counts().head(10).items():
        print(f"  {status_val!r:<32} {n:>7,}")

    print("\nlicenseType breakdown (cultivation rows, top 10):")
    for type_val, n in cult["licenseType"].fillna("(null)").value_counts().head(10).items():
        print(f"  {type_val!r:<48} {n:>7,}")

    # Aggregate per county (statewide; left-join limits to NDVI counties)
    headline = ~cult["is_processor"]
    grouped = (
        cult.assign(
            _n_active=(headline & cult["is_active"]).astype(int),
            _n_limited=(headline & cult["is_limited_ops"]).astype(int),
            _n_all=headline.astype(int),
            _n_processor=cult["is_processor"].astype(int),
        )
        .groupby("premiseCounty", as_index=False)
        .agg(
            n_cult_active=("_n_active", "sum"),
            n_cult_limited_ops=("_n_limited", "sum"),
            n_cult_all=("_n_all", "sum"),
            n_processor_only=("_n_processor", "sum"),
        )
        .rename(columns={"premiseCounty": "county_name"})
    )

    # Load NDVI and pivot to wide
    ndvi = pd.read_parquet(ndvi_parquet)
    try:
        ndvi_wide = pivot_ndvi_to_wide(ndvi)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    # Join and zero-fill
    joined = ndvi_wide.merge(grouped, on="county_name", how="left")
    count_cols = ["n_cult_active", "n_cult_limited_ops", "n_cult_all", "n_processor_only"]
    for col in count_cols:
        joined[col] = joined[col].fillna(0).astype(int)
    ndvi_cols = [SEASON_TO_NDVI_COL[s] for s in REQUIRED_SEASONS]
    cols = ["county_name", *ndvi_cols, *count_cols]
    joined = joined[cols].sort_values("county_name").reset_index(drop=True)

    print("\nJoined feature table:")
    print(joined.to_string(index=False))

    # Write outputs
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    joined.to_csv(output_csv, index=False)
    print(f"\nWrote {output_csv}")

    n_counties = len(joined)
    fig, ax = plt.subplots(figsize=(8, 5.5))
    for _, row in joined.iterrows():
        x = float(row["summer_ndvi"])
        y = max(int(row["n_cult_active"]), 1)  # avoid log(0); 0-count counties land at y=1
        ax.scatter(x, y, s=120, zorder=3)
        ax.annotate(
            f"{row['county_name']} (n={int(row['n_cult_active'])})",
            (x, y),
            xytext=(8, 5),
            textcoords="offset points",
            fontsize=9,
        )
    ax.set_yscale("log")
    ax.set_xlabel("Mean summer NDVI (2024)")
    ax.set_ylabel("Active cultivation licenses (log scale)")
    ax.set_title(f"Cultivation density vs. summer NDVI ({n_counties} counties)")
    ax.grid(True, which="both", alpha=0.3)
    ax.set_xlim(0.0, 0.8)
    fig.tight_layout()
    fig.savefig(output_png, dpi=150)
    plt.close(fig)
    print(f"Wrote {output_png}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
