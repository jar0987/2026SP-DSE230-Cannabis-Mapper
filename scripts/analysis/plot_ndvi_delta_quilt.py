# Plot seasonal NDVI values and year-over-year deltas by county.

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import TwoSlopeNorm

from ndvi_paths import resolve_ndvi_parquet


REPO_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = REPO_ROOT / "data" / "processed" / "sentinel_2"
DEFAULT_OUTPUT = PROCESSED_DIR / "ndvi_delta_quilt.png"

SEASON_ORDER = ["spring", "summer", "fall"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="NDVI delta quilt visualization.")
    parser.add_argument("--parquet", type=Path, default=None,
                        help="NDVI parquet path (auto-detects if omitted)")
    parser.add_argument("--year-a", type=int, default=2020, help="Baseline year (earlier)")
    parser.add_argument("--year-b", type=int, default=2025, help="Comparison year (later; latest in pipeline_defaults.json)")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--sort-by", choices=["name", "summer_ndvi", "delta"], default="summer_ndvi",
                        help="Row sort order for counties")
    parser.add_argument("--dpi", type=int, default=175)
    return parser.parse_args()


# Pivot one year into county x season matrix, averaging duplicates.
def load_pivot(df: pd.DataFrame, year: int) -> pd.DataFrame:
    subset = df.loc[df["year"] == year, ["county_name", "season", "mean_ndvi"]].copy()

    if subset.empty:
        raise ValueError(f"No NDVI rows found for year {year}")

    duplicate_count = int(subset.duplicated(["county_name", "season"]).sum())
    if duplicate_count:
        print(
            f"  note: {duplicate_count} duplicate county/season rows for {year}; "
            "averaging before pivot"
        )

    pivoted = subset.pivot_table(
        index="county_name",
        columns="season",
        values="mean_ndvi",
        aggfunc="mean",
    )
    return pivoted.reindex(columns=SEASON_ORDER)


def sort_counties(
    abs_pivot: pd.DataFrame,
    delta_pivot: pd.DataFrame,
    sort_by: str,
) -> list[str]:
    if sort_by == "name":
        return sorted(abs_pivot.index.tolist())
    if sort_by == "summer_ndvi":
        return abs_pivot.sort_values("summer", ascending=False).index.tolist()
    if sort_by == "delta":
        return delta_pivot.mean(axis=1).sort_values(ascending=False).index.tolist()
    return abs_pivot.index.tolist()


def _style_heatmap_axis(ax: plt.Axes, n_rows: int, n_cols: int) -> None:
    ax.set_xticks(np.arange(n_cols) - 0.5, minor=True)
    ax.set_yticks(np.arange(n_rows) - 0.5, minor=True)
    ax.grid(which="minor", color="white", linewidth=0.6)
    ax.tick_params(which="minor", bottom=False, left=False)


def render_quilt(
    abs_pivot: pd.DataFrame,
    delta_pivot: pd.DataFrame,
    year_a: int,
    year_b: int,
    county_order: list[str],
    output: Path,
    dpi: int,
) -> None:
    abs_arr = abs_pivot.loc[county_order].values
    delta_arr = delta_pivot.loc[county_order].values
    n_rows = len(county_order)
    n_cols = len(SEASON_ORDER)

    fig_h = max(7.0, n_rows * 0.24)
    fig, (ax_abs, ax_delta) = plt.subplots(
        ncols=2,
        figsize=(11.0, fig_h),
        sharey=True,
        gridspec_kw={"wspace": 0.14, "width_ratios": [1.0, 1.05]},
    )

    abs_vmax = max(0.65, float(np.nanpercentile(abs_arr, 98)))
    im_abs = ax_abs.imshow(
        abs_arr,
        aspect="auto",
        cmap="YlGn",
        vmin=0.0,
        vmax=abs_vmax,
        interpolation="nearest",
    )
    ax_abs.set_title(f"NDVI {year_b} (absolute)", fontsize=10, pad=6)
    ax_abs.set_xticks(range(n_cols))
    ax_abs.set_xticklabels([s.capitalize() for s in SEASON_ORDER], fontsize=9)
    ax_abs.set_yticks(range(n_rows))
    ax_abs.set_yticklabels(county_order, fontsize=6.5)
    _style_heatmap_axis(ax_abs, n_rows=n_rows, n_cols=n_cols)

    max_abs_delta = max(0.08, float(np.nanpercentile(np.abs(delta_arr), 95)))
    norm = TwoSlopeNorm(vmin=-max_abs_delta, vcenter=0.0, vmax=max_abs_delta)

    im_delta = ax_delta.imshow(
        delta_arr,
        aspect="auto",
        cmap="RdBu_r",
        norm=norm,
        interpolation="nearest",
    )
    ax_delta.set_title(f"Change ({year_b} - {year_a})", fontsize=10, pad=6)
    ax_delta.set_xticks(range(n_cols))
    ax_delta.set_xticklabels([s.capitalize() for s in SEASON_ORDER], fontsize=9)
    _style_heatmap_axis(ax_delta, n_rows=n_rows, n_cols=n_cols)

    cbar_abs = fig.colorbar(im_abs, ax=ax_abs, fraction=0.046, pad=0.02)
    cbar_abs.set_label("NDVI", fontsize=8)
    cbar_abs.ax.tick_params(labelsize=7)

    cbar_delta = fig.colorbar(im_delta, ax=ax_delta, fraction=0.046, pad=0.02)
    cbar_delta.set_label("\u0394NDVI", fontsize=8)
    cbar_delta.ax.tick_params(labelsize=7)

    fig.suptitle(
        f"County seasonal NDVI ({year_a} vs {year_b}, n={n_rows})",
        fontsize=12,
        y=0.995,
    )
    fig.subplots_adjust(top=0.93, bottom=0.04, left=0.18, right=0.96)

    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=dpi, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main() -> int:
    args = parse_args()

    if args.parquet is not None:
        parquet_path = args.parquet.resolve()
        if not parquet_path.exists():
            print(f"error: parquet not found: {parquet_path}", file=sys.stderr)
            return 1
    else:
        parquet_path = resolve_ndvi_parquet(PROCESSED_DIR)
        if not parquet_path.is_file():
            print(f"error: NDVI parquet not found under {PROCESSED_DIR}", file=sys.stderr)
            return 1

    print(f"reading {parquet_path.name}")
    df = pd.read_parquet(parquet_path, columns=["county_name", "season", "year", "mean_ndvi"])

    available_years = sorted(int(y) for y in df["year"].unique())
    if args.year_a not in available_years:
        print(f"error: year-a {args.year_a} not available ({available_years})", file=sys.stderr)
        return 1
    if args.year_b not in available_years:
        print(f"error: year-b {args.year_b} not available ({available_years})", file=sys.stderr)
        return 1

    pivot_a = load_pivot(df, args.year_a)
    pivot_b = load_pivot(df, args.year_b)

    common_counties = sorted(set(pivot_a.index) & set(pivot_b.index))
    pivot_a = pivot_a.loc[common_counties]
    pivot_b = pivot_b.loc[common_counties]
    delta = pivot_b - pivot_a

    county_order = sort_counties(
        abs_pivot=pivot_b,
        delta_pivot=delta,
        sort_by=args.sort_by,
    )

    render_quilt(
        abs_pivot=pivot_b,
        delta_pivot=delta,
        year_a=args.year_a,
        year_b=args.year_b,
        county_order=county_order,
        output=args.output,
        dpi=args.dpi,
    )

    print(f"wrote {args.output}")
    print(f"  counties: {len(county_order)}, seasons: {len(SEASON_ORDER)}")
    print(f"  delta range: [{float(delta.min().min()):.3f}, {float(delta.max().max()):.3f}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
