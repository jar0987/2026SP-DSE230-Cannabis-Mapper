# Lollipop ranking panel for the high-license cluster.

from __future__ import annotations

import numpy as np
import matplotlib.pyplot as plt
import pandas as pd


TAG_STYLE: dict[str, tuple[str, str, int, str, float]] = {
    "top_license":    ("*", "#1f1f1f", 220, "#888888", 1.0),
    "candidate":      ("D", "#2ca02c", 160, "#2ca02c", 1.0),
    "counterfactual": ("X", "#d62728", 110, "#e6a3a3", 0.55),
    "member":         ("o", "#9e9e9e",  80, "#bdbdbd", 0.85),
}

CHIP_FOR_TAG: dict[str, str] = {
    "top_license":    "[\u2605 top licenses    ]",
    "candidate":      "[\u25C6 candidate       ]",
    "counterfactual": "[\u2715 ord.-limited    ]",
    "member":         "[  member          ]",
}


# Threshold for green-zone shading; matches legal-peer rule in cluster_support.
def _resolve_candidate_threshold(high_df: pd.DataFrame) -> tuple[float, str]:
    if "license_gap_threshold" in high_df.columns:
        threshold_values = high_df["license_gap_threshold"].dropna()
        if not threshold_values.empty:
            threshold_count = float(threshold_values.iloc[0])
            peer_mean_values = (
                high_df["license_peer_mean"].dropna()
                if "license_peer_mean" in high_df.columns
                else pd.Series(dtype=float)
            )
            peer_std_values = (
                high_df["license_peer_std"].dropna()
                if "license_peer_std" in high_df.columns
                else pd.Series(dtype=float)
            )
            peer_mean = float(peer_mean_values.iloc[0]) if not peer_mean_values.empty else float("nan")
            peer_std = float(peer_std_values.iloc[0]) if not peer_std_values.empty else float("nan")
            if peer_mean == peer_mean and peer_std == peer_std:
                caption = (
                    f"Green zone = below legal-peer threshold "
                    f"(allowed-peer mean {peer_mean:.0f} minus 1 SD ~ {threshold_count:.0f} active licenses) "
                    f"-> review candidate."
                )
            else:
                caption = (
                    f"Green zone = below legal-peer threshold (~ {threshold_count:.0f} active licenses) "
                    f"-> review candidate."
                )
            return max(threshold_count, 0.0), caption

    allowed = high_df[high_df["cultivation_allowed"].astype(bool)]
    if allowed.empty:
        raise ValueError("high-license cluster has no cultivation-allowed counties for threshold")
    peer_mean = float(allowed["n_cult_active"].mean())
    peer_std = float(allowed["n_cult_active"].std(ddof=0))
    threshold_count = max(peer_mean - peer_std, 0.0)
    caption = (
        f"Green zone = below legal-peer threshold "
        f"(allowed-peer mean {peer_mean:.0f} minus 1 SD ~ {threshold_count:.0f} active licenses) "
        f"-> review candidate."
    )
    return threshold_count, caption


# Assign role tags and sort by role then license count.
def _assign_tags(
    high_df: pd.DataFrame,
    bucket_a_names: list[str],
    bucket_b_names: list[str],
) -> pd.DataFrame:
    high_df = high_df.copy()
    sorted_by_active = high_df.sort_values("n_cult_active", ascending=False)
    top_license_counties = set(sorted_by_active.iloc[:2]["county_name"].tolist())
    candidates = set(bucket_a_names)
    counterfactuals = set(bucket_b_names)

    def _tag(name: str) -> str:
        if name in candidates:
            return "candidate"
        if name in counterfactuals:
            return "counterfactual"
        if name in top_license_counties:
            return "top_license"
        return "member"

    high_df["_row_tag"] = high_df["county_name"].apply(_tag)
    tag_rank = {"top_license": 0, "candidate": 1, "counterfactual": 2, "member": 3}
    high_df["_tag_rank"] = high_df["_row_tag"].map(tag_rank)
    return high_df.sort_values(["_tag_rank", "n_cult_active"], ascending=[True, False])


# Overlay monospace cluster membership table on the map axis.
def render_cluster_table(
    ax_main: plt.Axes,
    high_sorted: pd.DataFrame,
) -> None:
    table_lines = ["Forest-phenology cluster:", ""]
    for _, row in high_sorted.iterrows():
        cname = str(row["county_name"])
        cactive = int(row["n_cult_active"] or 0)
        chip = CHIP_FOR_TAG[row["_row_tag"]]
        table_lines.append(f"{chip}  {cname:<12}  {cactive:>3} active")

    ax_main.text(
        0.98, 0.98, "\n".join(table_lines),
        transform=ax_main.transAxes, ha="right", va="top",
        fontsize=9, family="monospace",
        bbox=dict(boxstyle="round,pad=0.5", facecolor="white", edgecolor="#666", alpha=0.95),
        zorder=10,
    )


# Render lollipop ranking panel for the high-license cluster.
def render_rank_panel(
    ax: plt.Axes,
    high_df: pd.DataFrame,
    bucket_a_names: list[str],
    bucket_b_names: list[str],
    k: int,
    ndvi_period_label: str,
    pool_size: int,
    high_cluster_id: int | None,
    cluster_descriptors: dict[int, str],
) -> None:
    high_sorted = _assign_tags(high_df, bucket_a_names, bucket_b_names)

    # Reverse for bottom-up display (biggest at top visually)
    rank_df = high_sorted.sort_values("n_cult_active", ascending=False).reset_index(drop=True)
    rank_df = rank_df.iloc[::-1].reset_index(drop=True)

    counts = rank_df["n_cult_active"].fillna(0).astype(int).to_numpy()
    log_counts = np.log1p(counts)
    y_positions = np.arange(len(rank_df))

    threshold_count, threshold_caption = _resolve_candidate_threshold(high_df)
    threshold_log = float(np.log1p(threshold_count))

    # Threshold zone shading
    max_count = int(counts.max()) if len(counts) else 0
    right_xlim = max(
        log_counts.max() * 1.30 if len(log_counts) else 1.0,
        np.log1p(max(max_count, 1)) * 1.30,
    )
    ax.axvspan(-0.05, threshold_log, facecolor="#e6f4ea", edgecolor="none", alpha=0.55, zorder=1)
    ax.axvline(threshold_log, color="#2ca02c", linestyle="--", linewidth=1.5, alpha=0.85, zorder=2)
    ax.text(
        threshold_log, -0.45,
        f"  Legal-peer threshold ~ {threshold_count:.0f} active",
        color="#2ca02c", fontsize=8, fontweight="bold",
        ha="left", va="bottom", zorder=4,
    )

    # Lollipop stems and markers
    for y, val, count, tag in zip(y_positions, log_counts, counts, rank_df["_row_tag"]):
        marker, color, msize, stem, alpha = TAG_STYLE[tag]
        ax.plot([0, val], [y, y], color=stem, linewidth=1.4, alpha=alpha, zorder=2)
        ax.scatter(val, y, marker=marker, c=[color], s=msize, alpha=alpha,
                   edgecolor="white", linewidths=1.2, zorder=3)

        label = f"  {count} active"
        if tag == "candidate":
            ax.annotate(
                label + "   <- priority county (cultivation allowed)",
                (val, y), ha="left", va="center",
                fontsize=10, fontweight="bold", color="#2ca02c",
            )
        else:
            ax.annotate(label, (val, y), ha="left", va="center", fontsize=9,
                        alpha=alpha if tag != "top_license" else 1.0)

    # Axis formatting
    ax.set_yticks(y_positions)
    ax.set_yticklabels(rank_df["county_name"].tolist(), fontsize=9)
    raw_tick_candidates = [0, 1, 10, 100, 1000, 10000]
    raw_ticks = [v for v in raw_tick_candidates if v <= max(max_count * 3, 1)]
    ax.set_xticks([float(np.log1p(v)) for v in raw_ticks])
    ax.set_xticklabels([str(v) for v in raw_ticks], fontsize=8)
    ax.set_xlabel("Active cultivation licenses (log scale)", fontsize=9)
    ax.set_xlim(left=-0.05, right=right_xlim)
    ax.set_ylim(-0.6, len(rank_df) - 0.4)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", linestyle=":", color="#cccccc", alpha=0.6, zorder=0)

    # Panel title
    high_descriptor = cluster_descriptors.get(high_cluster_id, "") if high_cluster_id is not None else ""
    if high_descriptor:
        cluster_phrase = f"{high_descriptor[0].upper() + high_descriptor[1:]} cluster (high-license)"
    elif high_cluster_id is not None:
        cluster_phrase = f"Cluster {high_cluster_id} (high-license)"
    else:
        cluster_phrase = "high-license cluster"

    candidate_clause = (
        f"{bucket_a_names[0]} is the candidate" if bucket_a_names
        else "no candidate at this k"
    )

    ax.text(
        0.0, 1.10, f"Ranking - {cluster_phrase}\n{candidate_clause}",
        transform=ax.transAxes, ha="left", va="bottom",
        fontsize=11, fontweight="bold",
    )
    ax.text(
        0.0, 1.005,
        f"{pool_size} NorCal + Central CA counties | {ndvi_period_label} | K={k}.\n"
        f"{threshold_caption}",
        transform=ax.transAxes, ha="left", va="bottom",
        fontsize=8.5, color="#444",
    )
