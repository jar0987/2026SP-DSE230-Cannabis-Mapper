# Pre-clustering EDA panels: license skew, summer NDVI spread, ordinance split.

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FEATURES = (
    REPO_ROOT / "data" / "processed" / "ca_dcc_license" / "county_ndvi_license_features.csv"
)
DEFAULT_ORDINANCE = (
    REPO_ROOT / "data" / "raw" / "ca_dcc_ordinance" / "ca_dcc_cultivation_ordinance_2022.csv"
)
DEFAULT_OUTPUT = REPO_ROOT / "data" / "processed" / "sentinel_2" / "precluster_eda_panels.png"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Pre-clustering EDA figure for report outputs.")
    parser.add_argument("--features-csv", type=Path, default=DEFAULT_FEATURES)
    parser.add_argument("--ordinance-csv", type=Path, default=DEFAULT_ORDINANCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--dpi", type=int, default=175)
    return parser.parse_args()


def load_ordinance_allowed(ordinance_csv: Path, counties: list[str]) -> pd.Series:
    ordinance = pd.read_csv(ordinance_csv)
    if "county_name" not in ordinance.columns:
        raise ValueError(f"ordinance CSV missing county_name: {ordinance_csv}")
    if "cultivation_allowed" not in ordinance.columns:
        ordinance["cultivation_allowed"] = (
            ordinance["Cultivation"].astype(str).str.strip() != "Prohibited"
        )
    subset = ordinance[ordinance["county_name"].isin(counties)][
        ["county_name", "cultivation_allowed"]
    ].drop_duplicates("county_name")
    return subset.set_index("county_name")["cultivation_allowed"].astype(bool)


def render_panels(df: pd.DataFrame, output: Path, dpi: int) -> None:
    active = df["n_cult_active"].astype(int)
    summer = df["summer_ndvi"].astype(float)
    allowed = df["cultivation_allowed"].astype(bool)

    fig, axes = plt.subplots(1, 3, figsize=(12.5, 4.2), constrained_layout=True)

    ax0 = axes[0]
    bp = ax0.boxplot(
        active,
        vert=True,
        widths=0.45,
        patch_artist=True,
        showfliers=True,
        medianprops={"color": "#1f1f1f", "linewidth": 1.5},
    )
    bp["boxes"][0].set_facecolor("#C8E6C9")
    bp["boxes"][0].set_edgecolor("#2E7D32")
    ax0.set_yscale("symlog", linthresh=5)
    ax0.set_title("Active licenses (45 counties)")
    ax0.set_ylabel("Count (symlog)")
    ax0.set_xticks([1])
    ax0.set_xticklabels(["pool"])
    ax0.grid(axis="y", alpha=0.25)
    median_val = float(active.median())
    ax0.text(
        0.98,
        0.95,
        f"median={median_val:.0f}\nmax={int(active.max())}",
        transform=ax0.transAxes,
        ha="right",
        va="top",
        fontsize=8,
    )

    ax1 = axes[1]
    top = df.nlargest(10, "n_cult_active").sort_values("n_cult_active")
    colors = ["#2E7D32" if name == "El Dorado" else "#558B2F" for name in top["county_name"]]
    ax1.barh(top["county_name"], top["n_cult_active"], color=colors, edgecolor="white")
    ax1.set_title("Top 10 license counties")
    ax1.set_xlabel("Active cultivation licenses")
    ax1.invert_yaxis()
    ax1.grid(axis="x", alpha=0.25)

    ax2 = axes[2]
    allowed_n = int(allowed.sum())
    prohibited_n = int((~allowed).sum())
    ax2.bar(
        ["Allowed", "Prohibited"],
        [allowed_n, prohibited_n],
        color=["#4CAF50", "#9E9E9E"],
        edgecolor="white",
    )
    ax2.set_title("Ordinance overlay (45-pool)")
    ax2.set_ylabel("Counties")
    for idx, count in enumerate([allowed_n, prohibited_n]):
        ax2.text(idx, count + 0.3, str(count), ha="center", fontsize=10)
    ax2.set_ylim(0, max(allowed_n, prohibited_n) + 4)

    fig.suptitle(
        "Pre-clustering EDA: skewed licenses, complete NDVI, policy split",
        fontsize=12,
        fontweight="bold",
    )

    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=dpi, facecolor="white")
    plt.close(fig)


def render_scatter(df: pd.DataFrame, output: Path, dpi: int) -> None:
    scatter_path = output.with_name("precluster_eda_license_vs_ndvi.png")
    fig, ax = plt.subplots(figsize=(7, 5))
    allowed = df["cultivation_allowed"].astype(bool)
    ax.scatter(
        df.loc[allowed, "summer_ndvi"],
        df.loc[allowed, "n_cult_active"],
        s=55,
        alpha=0.85,
        c="#2E7D32",
        label="cultivation allowed",
        edgecolors="white",
        linewidths=0.5,
    )
    ax.scatter(
        df.loc[~allowed, "summer_ndvi"],
        df.loc[~allowed, "n_cult_active"],
        s=45,
        alpha=0.6,
        c="#9E9E9E",
        label="prohibited",
        edgecolors="white",
        linewidths=0.5,
    )
    highlight = df[df["county_name"].isin(["El Dorado", "Humboldt", "Trinity", "Mendocino"])]
    for _, row in highlight.iterrows():
        ax.annotate(
            row["county_name"],
            (row["summer_ndvi"], row["n_cult_active"]),
            xytext=(4, 4),
            textcoords="offset points",
            fontsize=8,
            fontweight="bold" if row["county_name"] == "El Dorado" else "normal",
        )
    ax.set_yscale("symlog", linthresh=3)
    ax.set_xlabel("Mean summer NDVI (2020-2025 average)")
    ax.set_ylabel("Active licenses (symlog)")
    ax.set_title("Licenses vs greenness before clustering")
    ax.legend(frameon=False, fontsize=9)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(scatter_path, dpi=dpi, facecolor="white")
    plt.close(fig)
    print(f"wrote {scatter_path}")


def main() -> int:
    args = parse_args()
    if not args.features_csv.is_file():
        print(f"error: features CSV not found: {args.features_csv}", file=sys.stderr)
        return 1
    if not args.ordinance_csv.is_file():
        print(f"error: ordinance CSV not found: {args.ordinance_csv}", file=sys.stderr)
        return 1

    df = pd.read_csv(args.features_csv)
    allowed = load_ordinance_allowed(args.ordinance_csv, df["county_name"].tolist())
    df = df.copy()
    df["cultivation_allowed"] = df["county_name"].map(allowed)
    if df["cultivation_allowed"].isna().any():
        missing = df.loc[df["cultivation_allowed"].isna(), "county_name"].tolist()
        print(f"error: ordinance missing counties: {missing}", file=sys.stderr)
        return 1

    render_panels(df=df, output=args.output, dpi=args.dpi)
    render_scatter(df=df, output=args.output, dpi=args.dpi)
    print(f"wrote {args.output}")
    print(
        f"  counties={len(df)}, zero_license={(df.n_cult_active == 0).sum()}, "
        f"allowed={int(df.cultivation_allowed.sum())}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
