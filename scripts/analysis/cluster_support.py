# Ordinance lookup, NDVI completeness checks, and license-gap metrics.

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Iterable, Mapping

import pandas as pd

REQUIRED_SEASONS = ("spring", "summer", "fall")
LICENSE_GAP_STD_MULTIPLIER = 1.0

ORDINANCE_REQUIRED_COLS = [
    "county_name",
    "Cultivation",
    "Are all CCA activities prohibited?",
    "CCA Prohibited by County",
    "Updated",
]
ORDINANCE_OUTPUT_COLS = [
    "county_name",
    "cultivation_allowed",
    "Cultivation",
    "Are all CCA activities prohibited?",
    "CCA Prohibited by County",
    "Updated",
    "source_url",
    "last_verified",
    "source_basis",
]


def output_path_for_k(output_dir: Path, k: int, output_suffix: str) -> Path:
    suffix = output_suffix.strip().strip("_")
    if suffix:
        return output_dir / f"cluster_license_density_k{k}_{suffix}.csv"
    return output_dir / f"cluster_license_density_k{k}.csv"


def is_non_null_number(value: object) -> bool:
    if value is None:
        return False
    if isinstance(value, float) and math.isnan(value):
        return False
    return True


def find_incomplete_county_years(
    rows: Iterable[Mapping[str, object]],
    *,
    required_seasons: Iterable[str] = REQUIRED_SEASONS,
    required_years: Iterable[int] | None = None,
) -> list[dict[str, object]]:
    required_season_set = set(required_seasons)
    grouped: dict[tuple[str, int], dict[str, bool]] = {}
    counties: set[str] = set()
    years: set[int] = set()

    for row in rows:
        county = str(row["county_name"])
        year = int(row["year"])
        season = str(row["season"])
        counties.add(county)
        years.add(year)
        grouped.setdefault((county, year), {})[season] = is_non_null_number(row.get("mean_ndvi"))

    expected_years = set(int(year) for year in required_years) if required_years else years
    issues: list[dict[str, object]] = []
    for county in sorted(counties):
        for year in sorted(expected_years):
            season_status = grouped.get((county, year), {})
            missing = sorted(
                season for season in required_season_set if not season_status.get(season, False)
            )
            extra = sorted(set(season_status) - required_season_set)
            if missing or extra:
                issues.append(
                    {
                        "county_name": county,
                        "year": year,
                        "missing_or_null_seasons": missing,
                        "extra_seasons": extra,
                    }
                )
    return issues


def load_ordinance_lookup(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"ordinance CSV not found: {path}")

    ordinance_pd = pd.read_csv(path)
    missing_cols = [col for col in ORDINANCE_REQUIRED_COLS if col not in ordinance_pd.columns]
    if missing_cols:
        raise ValueError(f"ordinance CSV missing column(s): {missing_cols}")

    ordinance_pd["county_name"] = ordinance_pd["county_name"].astype(str).str.strip()
    duplicate_counties = ordinance_pd[
        ordinance_pd["county_name"].duplicated(keep=False)
    ]["county_name"].tolist()
    if duplicate_counties:
        raise ValueError(
            f"ordinance CSV has duplicate county row(s): {sorted(set(duplicate_counties))}"
        )

    derived_allowed = ordinance_pd["Cultivation"].astype(str).str.strip() != "Prohibited"
    if "cultivation_allowed" in ordinance_pd.columns:
        provided_allowed = ordinance_pd["cultivation_allowed"].map(
            lambda v: str(v).strip().lower() == "true"
        )
        mismatched = ordinance_pd.loc[
            provided_allowed != derived_allowed,
            ["county_name", "cultivation_allowed", "Cultivation"],
        ]
        if not mismatched.empty:
            raise ValueError(
                "ordinance cultivation_allowed conflicts with DCC Cultivation field:\n"
                + mismatched.to_string(index=False)
            )
    ordinance_pd["cultivation_allowed"] = derived_allowed

    for optional_col in ["source_url", "last_verified", "source_basis"]:
        if optional_col not in ordinance_pd.columns:
            ordinance_pd[optional_col] = ""

    return ordinance_pd[ORDINANCE_OUTPUT_COLS].copy()


def print_ordinance_summary(ordinance_pd: pd.DataFrame) -> None:
    prohibited_count = int((~ordinance_pd["cultivation_allowed"]).sum())
    allowed_count = int(ordinance_pd["cultivation_allowed"].sum())
    print(
        f"Ordinance lookup: {allowed_count:,} of {len(ordinance_pd):,} CA counties "
        f"allow cultivation ({prohibited_count:,} prohibited)."
    )


def add_license_gap_metrics(df: pd.DataFrame, *, std_multiplier: float) -> pd.DataFrame:
    df = df.copy()
    df["license_peer_mean"] = float("nan")
    df["license_peer_std"] = float("nan")
    df["license_gap_threshold"] = float("nan")
    df["license_gap_z"] = float("nan")
    df["is_low_license_gap"] = False

    if df.empty or "cluster" not in df.columns:
        return df

    for _cluster_id, members in df.dropna(subset=["cluster"]).groupby("cluster"):
        allowed = members[members["cultivation_allowed"].astype(bool)]
        if allowed.empty:
            continue

        peer_mean = float(allowed["n_cult_active"].mean())
        peer_std = float(allowed["n_cult_active"].std(ddof=0))
        threshold = peer_mean - (std_multiplier * peer_std)
        member_idx = members.index

        df.loc[member_idx, "license_peer_mean"] = peer_mean
        df.loc[member_idx, "license_peer_std"] = peer_std
        df.loc[member_idx, "license_gap_threshold"] = threshold
        df.loc[member_idx, "is_low_license_gap"] = df.loc[member_idx, "n_cult_active"] < threshold

        if peer_std > 0:
            df.loc[member_idx, "license_gap_z"] = (
                df.loc[member_idx, "n_cult_active"] - peer_mean
            ) / peer_std
        else:
            df.loc[member_idx, "license_gap_z"] = 0.0

    return df


def print_k_results(
    joined: pd.DataFrame,
    k: int,
    wcss: float,
    *,
    std_multiplier: float,
) -> None:
    print(f"WCSS (training cost): {wcss:.4f}\n")

    for cluster_id in sorted(joined["cluster"].unique()):
        members = joined[joined["cluster"] == cluster_id]
        member_labels = [
            f"{row['county_name']}{'' if row['cultivation_allowed'] else '*'}"
            for _, row in members.iterrows()
        ]
        county_list = ", ".join(member_labels)
        total_active = int(members["n_cult_active"].sum())
        mean_active = float(members["n_cult_active"].mean())
        total_all = int(members["n_cult_all"].sum())
        mean_summer = float(members["mean_ndvi_summer"].mean())
        n_allowed = int(members["cultivation_allowed"].sum())
        print(
            f"Cluster {cluster_id}  ({len(members)} counties; "
            f"{n_allowed} allow cultivation, {len(members) - n_allowed} prohibit) "
            f"mean_summer_ndvi={mean_summer:.3f} total_active={total_active:,} "
            f"mean_active={mean_active:,.0f} total_all={total_all:,}"
        )
        print(f"  members (* = cultivation prohibited): {county_list}")

    cluster_totals = joined.groupby("cluster")["n_cult_active"].sum().sort_values(ascending=False)
    high_cluster = int(cluster_totals.index[0])
    high_members = joined[joined["cluster"] == high_cluster].sort_values(
        "n_cult_active", ascending=False
    )
    anchor_row = high_members.iloc[0]
    threshold_values = high_members["license_gap_threshold"].dropna()
    threshold = float(threshold_values.iloc[0]) if not threshold_values.empty else float("nan")
    peer_mean_values = high_members["license_peer_mean"].dropna()
    peer_std_values = high_members["license_peer_std"].dropna()
    peer_mean = float(peer_mean_values.iloc[0]) if not peer_mean_values.empty else float("nan")
    peer_std = float(peer_std_values.iloc[0]) if not peer_std_values.empty else float("nan")

    sub_threshold = high_members.iloc[1:][high_members.iloc[1:]["is_low_license_gap"]].sort_values(
        "n_cult_active"
    )
    bucket_a = sub_threshold[sub_threshold["cultivation_allowed"]]
    bucket_b = sub_threshold[~sub_threshold["cultivation_allowed"]]

    print(
        f"\nHigh-license cluster: {high_cluster} "
        f"(total active = {int(cluster_totals.iloc[0]):,})"
    )
    print(
        f"  top license county: {anchor_row['county_name']} "
        f"({int(anchor_row['n_cult_active']):,} active, "
        f"{'allowed' if bool(anchor_row['cultivation_allowed']) else 'prohibited'})"
    )
    print(
        f"  candidate threshold: active < {threshold:.1f} "
        f"(legal-peer mean {peer_mean:.1f} - {std_multiplier:.0f} SD {peer_std:.1f})"
    )

    if bucket_a.empty:
        print("  bucket A (allowed; review candidates): (none)")
    else:
        print("  bucket A (allowed; review candidates):")
        for _, row in bucket_a.iterrows():
            print(
                f"    {row['county_name']}: {int(row['n_cult_active'])} active, "
                f"summer_ndvi={row['mean_ndvi_summer']:.3f}"
            )

    if bucket_b.empty:
        print("  bucket B (ordinance-limited): (none)")
    else:
        print("  bucket B (ordinance-limited):")
        for _, row in bucket_b.iterrows():
            print(
                f"    {row['county_name']}: {int(row['n_cult_active'])} active, "
                f"summer_ndvi={row['mean_ndvi_summer']:.3f}"
            )


def report_completeness_error(issues: list[dict[str, object]]) -> None:
    print("error: incomplete seasonal NDVI coverage", file=sys.stderr)
    for issue in issues[:20]:
        print(f"  {issue}", file=sys.stderr)
    if len(issues) > 20:
        print(f"  ... {len(issues) - 20} more", file=sys.stderr)
