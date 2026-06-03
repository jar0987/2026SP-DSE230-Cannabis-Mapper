# County NDVI time series faceted by season, highlighting top cannabis counties.

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from ndvi_paths import resolve_ndvi_parquet


REPO_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = REPO_ROOT / "data" / "processed" / "sentinel_2"
LICENSE_DIR = REPO_ROOT / "data" / "processed" / "ca_dcc_license"

DEFAULT_LICENSE_CSV = LICENSE_DIR / "county_ndvi_license_features.csv"
DEFAULT_OUTPUT = PROCESSED_DIR / "ndvi_time_series.png"

SEASON_ORDER = ["spring", "summer", "fall"]
SEASON_COLORS = {"spring": "#2ca02c", "summer": "#d4a373", "fall": "#ff7f0e"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="NDVI time series by county and season.")
    parser.add_argument("--parquet", type=Path, default=None)
    parser.add_argument("--license-csv", type=Path, default=DEFAULT_LICENSE_CSV,
                        help="License features CSV for ranking top counties")
    parser.add_argument("--top-n", type=int, default=5,
                        help="Number of top-license counties to highlight")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--dpi", type=int, default=150)
    return parser.parse_args()


def resolve_parquet(explicit: Path | None) -> Path:
    if explicit is not None:
        if not explicit.exists():
            raise FileNotFoundError(f"Specified parquet not found: {explicit}")
        return explicit
    path = resolve_ndvi_parquet(PROCESSED_DIR)
    if not path.exists():
        raise FileNotFoundError(f"NDVI parquet not found: {path}")
    return path


# Return top-N counties by active cultivation license count.
def get_top_counties(license_csv: Path, top_n: int) -> list[str]:
    if not license_csv.exists():
        return []
    lic = pd.read_csv(license_csv)
    if "n_cult_active" not in lic.columns or "county_name" not in lic.columns:
        return []
    ranked = lic.nlargest(top_n, "n_cult_active")["county_name"].tolist()
    return ranked


def render_time_series(
    df: pd.DataFrame,
    top_counties: list[str],
    output: Path,
    dpi: int,
) -> None:
    counties = sorted(df["county_name"].unique())
    years = sorted(df["year"].unique())

    fig, axes = plt.subplots(
        nrows=1,
        ncols=3,
        figsize=(14, 6),
        sharey=True,
    )

    for idx, season in enumerate(SEASON_ORDER):
        ax = axes[idx]
        season_df = df[df["season"] == season]

        for county in counties:
            county_data = season_df[season_df["county_name"] == county].sort_values("year")
            if county in top_counties:
                continue
            ax.plot(
                county_data["year"],
                county_data["mean_ndvi"],
                color="#cccccc",
                alpha=0.5,
                linewidth=0.8,
                zorder=1,
            )

        for rank, county in enumerate(top_counties):
            county_data = season_df[season_df["county_name"] == county].sort_values("year")
            if county_data.empty:
                continue
            color = plt.cm.tab10(rank)
            ax.plot(
                county_data["year"],
                county_data["mean_ndvi"],
                color=color,
                linewidth=2.0,
                marker="o",
                markersize=4,
                label=county,
                zorder=2,
            )

        ax.set_title(season.capitalize(), fontsize=11)
        ax.set_xlabel("Year", fontsize=9)
        ax.set_xticks(years)
        ax.set_xticklabels([str(y) for y in years], fontsize=8, rotation=45)
        ax.grid(axis="y", alpha=0.3)

        if idx == 0:
            ax.set_ylabel("Mean NDVI", fontsize=9)

    if top_counties:
        axes[-1].legend(
            loc="upper left",
            bbox_to_anchor=(1.02, 1.0),
            fontsize=8,
            title="Top counties",
            title_fontsize=9,
        )

    fig.suptitle(
        f"County NDVI Time Series (2020-2025) - Top {len(top_counties)} License Counties Highlighted",
        fontsize=12,
        y=1.01,
    )
    fig.tight_layout()

    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=dpi, bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    args = parse_args()

    try:
        parquet_path = resolve_parquet(args.parquet)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"reading {parquet_path.name}")
    df = pd.read_parquet(parquet_path, columns=["county_name", "season", "year", "mean_ndvi"])

    # Deduplicate (average if multiple geometry sources)
    df = df.groupby(["county_name", "season", "year"], as_index=False)["mean_ndvi"].mean()

    top_counties = get_top_counties(args.license_csv, args.top_n)
    if top_counties:
        print(f"  highlighting top-{args.top_n}: {', '.join(top_counties)}")
    else:
        print("  no license CSV found; all counties shown equally")

    render_time_series(
        df=df,
        top_counties=top_counties,
        output=args.output,
        dpi=args.dpi,
    )

    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
