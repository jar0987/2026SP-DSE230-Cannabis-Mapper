# Render county prioritization choropleths from K-means cluster results.

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from choropleth.paths import DEFAULT_K_VALUES, OUTPUT_DIR, cluster_csv_path, output_png_path
from choropleth.data_loader import load_ca_counties, load_cluster_csv, merge_counties_with_clusters
from choropleth.cluster_labels import derive_bucket_flags
from choropleth.render import render_choropleth


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render county prioritization choropleths.")
    parser.add_argument(
        "--k-values", type=int, nargs="+", default=DEFAULT_K_VALUES,
        help="K-means k values to render (default: 3 4)",
    )
    parser.add_argument(
        "--output-suffix", type=str, default="",
        help="Suffix for output PNG filenames",
    )
    parser.add_argument(
        "--cluster-csv-suffix", type=str, default="",
        help="Suffix for input cluster CSV filenames",
    )
    parser.add_argument(
        "--exclude-counties", type=str, nargs="*", default=["Riverside"],
        metavar="COUNTY",
        help="Counties to exclude from render (default: Riverside)",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    try:
        counties = load_ca_counties()
    except (ImportError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for k in args.k_values:
        csv_path = cluster_csv_path(k, suffix=args.cluster_csv_suffix)
        try:
            cluster_df = load_cluster_csv(csv_path)
        except FileNotFoundError:
            print(
                f"  run cluster_license_density_analysis.py --k-values {k} first",
                file=sys.stderr,
            )
            return 1

        merged = merge_counties_with_clusters(
            counties=counties,
            cluster_df=cluster_df,
            exclude_counties=args.exclude_counties,
        )
        merged, high_cluster_id, anchor_name = derive_bucket_flags(merged)

        out_path = output_png_path(k, suffix=args.output_suffix)
        print(f"\nRendering k={k}: high-license cluster {high_cluster_id}, top license {anchor_name}")

        render_choropleth(merged, k=k, out_path=out_path)
        print(f"  wrote {out_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
