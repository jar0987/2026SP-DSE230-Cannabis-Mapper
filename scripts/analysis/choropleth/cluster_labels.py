# Cluster phenology descriptors and bucket/anchor classification.

from __future__ import annotations

import pandas as pd


# Short phenology descriptor from mean NDVI profile.
def describe_cluster(members_df: pd.DataFrame) -> str:
    if members_df is None or len(members_df) == 0:
        return "empty"
    avg_spring = float(members_df["mean_ndvi_spring"].mean())
    avg_summer = float(members_df["mean_ndvi_summer"].mean())
    avg_fall = float(members_df["mean_ndvi_fall"].mean())
    summer_to_fall = avg_fall - avg_summer
    spring_to_summer = avg_summer - avg_spring

    if avg_summer < 0.25:
        return "desert / low NDVI"
    if avg_summer >= 0.50 and abs(summer_to_fall) < 0.04:
        return "forest-like / stable"
    if summer_to_fall < -0.04 and avg_summer >= 0.45:
        return "mid-NDVI / summer dry-down"
    if summer_to_fall < -0.04:
        return "summer dry-down"
    if spring_to_summer > 0.02 and summer_to_fall >= 0:
        return "snowmelt-shifted / late peak"
    return "mid-NDVI / mixed"


def describe_ndvi_period(gdf: pd.DataFrame) -> str:
    years: set[int] = set()
    if "years_used" in gdf.columns:
        for raw_value in gdf["years_used"].dropna().astype(str):
            for part in raw_value.replace(";", ",").split(","):
                part = part.strip()
                if part.isdigit():
                    years.add(int(part))

    if not years:
        return "multi-year seasonal NDVI"
    ordered = sorted(years)
    if len(ordered) == 1:
        return f"{ordered[0]} seasonal NDVI"
    return f"{ordered[0]}-{ordered[-1]} multi-year seasonal NDVI"


# Add anchor/bucket flags for the high-license cluster.
def derive_bucket_flags(df: pd.DataFrame) -> tuple[pd.DataFrame, int | None, str | None]:
    df = df.copy()
    df["is_anchor"] = False
    df["is_bucket_a"] = False
    df["is_bucket_b"] = False
    df["is_high_cluster"] = False

    counties_in_pool = df.dropna(subset=["cluster"])
    if counties_in_pool.empty:
        return df, None, None

    cluster_totals = counties_in_pool.groupby("cluster")["n_cult_active"].sum()
    high_cluster_id = int(cluster_totals.idxmax())
    df.loc[df["cluster"] == high_cluster_id, "is_high_cluster"] = True

    high_members = counties_in_pool[
        counties_in_pool["cluster"] == high_cluster_id
    ].sort_values("n_cult_active", ascending=False)
    if high_members.empty:
        return df, high_cluster_id, None

    anchor_name = str(high_members.iloc[0]["county_name"])
    anchor_active = float(high_members.iloc[0]["n_cult_active"])
    df.loc[df["county_name"] == anchor_name, "is_anchor"] = True

    if len(high_members) == 1:
        return df, high_cluster_id, anchor_name

    other_members = high_members.iloc[1:]
    if "is_low_license_gap" in other_members.columns:
        low_license_mask = other_members["is_low_license_gap"].map(
            lambda value: bool(value) if pd.notna(value) else False
        )
    else:
        allowed = high_members[high_members["cultivation_allowed"].astype(bool)]
        if allowed.empty:
            low_license_mask = pd.Series(False, index=other_members.index)
        else:
            peer_mean = float(allowed["n_cult_active"].mean())
            peer_std = float(allowed["n_cult_active"].std(ddof=0))
            threshold = peer_mean - peer_std
            low_license_mask = other_members["n_cult_active"] < threshold

    sub_threshold = other_members[low_license_mask]
    bucket_a_names = sub_threshold[sub_threshold["cultivation_allowed"].astype(bool)][
        "county_name"
    ].tolist()
    bucket_b_names = sub_threshold[~sub_threshold["cultivation_allowed"].astype(bool)][
        "county_name"
    ].tolist()
    df.loc[df["county_name"].isin(bucket_a_names), "is_bucket_a"] = True
    df.loc[df["county_name"].isin(bucket_b_names), "is_bucket_b"] = True

    return df, high_cluster_id, anchor_name


# Map each cluster ID to its phenology descriptor.
def build_cluster_descriptors(gdf: pd.DataFrame) -> dict[int, str]:
    counties_in_pool = gdf.dropna(subset=["cluster"])
    descriptors: dict[int, str] = {}
    for cluster_id_val in sorted(counties_in_pool["cluster"].unique()):
        members = counties_in_pool[counties_in_pool["cluster"] == cluster_id_val]
        descriptors[int(cluster_id_val)] = describe_cluster(members)
    return descriptors
