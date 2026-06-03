# Compose map + rank panels into the final choropleth figure.

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from .cluster_labels import describe_ndvi_period, build_cluster_descriptors
from .map_panel import render_map_panel, build_legend
from .rank_panel import render_rank_panel, render_cluster_table, _assign_tags
from .styles import build_cluster_color_map


# Render full choropleth figure and save to disk.
def render_choropleth(
    gdf: pd.DataFrame,
    k: int,
    out_path: Path,
) -> None:
    n_clusters = int(gdf["cluster"].dropna().astype(int).max()) + 1 if gdf["cluster"].notna().any() else 0
    ndvi_period_label = describe_ndvi_period(gdf)

    high = gdf[gdf["is_high_cluster"] & gdf["cluster"].notna()].copy()
    high_cluster_id = int(high["cluster"].iloc[0]) if not high.empty else None
    high_member_names = (
        high.sort_values("n_cult_active", ascending=False)["county_name"].tolist()
        if not high.empty else []
    )

    bucket_a_names = gdf.loc[gdf["is_bucket_a"], "county_name"].tolist()
    bucket_b_names = gdf.loc[gdf["is_bucket_b"], "county_name"].tolist()

    cluster_descriptors = build_cluster_descriptors(gdf)
    color_map = build_cluster_color_map(cluster_descriptors, high_cluster_id)

    # Build decision panel subtitle
    decision_panel, view_tag = _build_decision_text(
        bucket_a_names, high_member_names, high_cluster_id, k
    )

    fig = plt.figure(figsize=(14, 9))
    ax_main = fig.add_axes((0.02, 0.05, 0.62, 0.9))
    ax_rank = fig.add_axes((0.66, 0.10, 0.30, 0.78))

    render_map_panel(ax_main, gdf, k=k, color_map=color_map)

    # Map title
    subtitle_lines = [
        f"County Prioritization View | k = {k}"
        + (f" | {view_tag}" if view_tag else ""),
        f"K-means on {ndvi_period_label} + DCC ordinance overlay",
    ]
    if high_cluster_id is not None:
        subtitle_lines.append(
            f"High-license cluster {high_cluster_id} (forest-like NDVI); "
            f"Review candidates = below legal-peer threshold among cultivation-allowed peers"
        )
    ax_main.set_title("\n".join(subtitle_lines), fontsize=13, fontweight="bold", loc="left")

    # Decision panel footer
    if decision_panel:
        fig.text(
            0.5, 0.01, decision_panel,
            transform=fig.transFigure, fontsize=10, ha="center", va="bottom", wrap=True,
            bbox=dict(boxstyle="round,pad=0.6", facecolor="#fffff0", edgecolor="#666", alpha=0.95),
            zorder=10,
        )

    # Rank panel and cluster table
    if not high.empty:
        high_sorted = _assign_tags(high, bucket_a_names, bucket_b_names)
        render_cluster_table(ax_main, high_sorted)

        pool_size = int(gdf["cluster"].notna().sum())
        render_rank_panel(
            ax=ax_rank,
            high_df=high,
            bucket_a_names=bucket_a_names,
            bucket_b_names=bucket_b_names,
            k=k,
            ndvi_period_label=ndvi_period_label,
            pool_size=pool_size,
            high_cluster_id=high_cluster_id,
            cluster_descriptors=cluster_descriptors,
        )

    if n_clusters > 0:
        build_legend(
            ax_main,
            n_clusters=n_clusters,
            cluster_descriptors=cluster_descriptors,
            high_cluster_id=high_cluster_id,
            k=k,
            bucket_a_count=len(bucket_a_names),
            color_map=color_map,
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=160, bbox_inches="tight")
    plt.close(fig)


# Generate decision panel text and view tag.
def _build_decision_text(
    bucket_a_names: list[str],
    high_member_names: list[str],
    high_cluster_id: int | None,
    k: int,
) -> tuple[str, str]:
    if bucket_a_names:
        bucket_a_name = bucket_a_names[0]
        peer_preview = ", ".join(high_member_names[:4]) if high_member_names else "high-license peers"
        decision_panel = (
            f"Priority county: {bucket_a_name} - same forest-phenology cluster as "
            f"{peer_preview}, cultivation allowed. "
            "Plausible future-search priority for pixel-level follow-up."
        )
        view_tag = "Primary candidate view"
    elif high_cluster_id is not None:
        decision_panel = (
            f"No candidate at k={k}; selection is cluster-sensitive - see k=3"
        )
        view_tag = "Sensitivity view"
    else:
        decision_panel = ""
        view_tag = ""
    return decision_panel, view_tag
