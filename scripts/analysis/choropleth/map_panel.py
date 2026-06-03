# California map panel with cluster fills and targeting markers.

from __future__ import annotations

import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from .styles import (
    cluster_color,
    OUT_OF_POOL_COLOR,
    OUT_OF_POOL_EDGE,
    POOL_EDGE,
    HIGH_CLUSTER_EDGE,
)


# Paint counties onto an Axes with cluster colors and markers.
def render_map_panel(ax: plt.Axes, gdf, k: int, color_map: dict | None = None) -> None:
    in_pool = gdf["cluster"].notna()
    out_pool = ~in_pool

    gdf[out_pool].plot(ax=ax, color=OUT_OF_POOL_COLOR, edgecolor=OUT_OF_POOL_EDGE, linewidth=0.4)

    if in_pool.any():
        gdf_in = gdf[in_pool].copy()
        gdf_in["_color"] = gdf_in["cluster"].apply(
            lambda cid: cluster_color(cid, color_map=color_map)
        )
        gdf_in.plot(ax=ax, color=gdf_in["_color"].tolist(), edgecolor=POOL_EDGE, linewidth=0.6)

    high = gdf[gdf["is_high_cluster"]]
    if not high.empty:
        high.boundary.plot(ax=ax, edgecolor=HIGH_CLUSTER_EDGE, linewidth=1.8)

    _draw_markers(ax, gdf[in_pool])
    ax.set_aspect("equal")
    ax.set_axis_off()


# Draw star/diamond/X markers for top-license counties, candidates, and ordinance-limited.
def _draw_markers(ax: plt.Axes, pool_gdf) -> None:
    for _, row in pool_gdf.iterrows():
        rp = row.geometry.representative_point()
        x, y = rp.x, rp.y

        if row["is_anchor"]:
            ax.plot(x, y, marker="*", markersize=20, color="#000",
                    markeredgecolor="white", markeredgewidth=1.5, zorder=6)
        elif row["is_bucket_a"]:
            ax.plot(x, y, marker="D", markersize=11, markerfacecolor="white",
                    markeredgecolor="#000", markeredgewidth=2.0, zorder=6)
        elif row["is_bucket_b"]:
            ax.plot(x, y, marker="X", markersize=13, color="#000",
                    markeredgecolor="white", markeredgewidth=1.5, zorder=6)


# Build map legend with cluster colors and marker explanations.
def build_legend(
    ax: plt.Axes,
    n_clusters: int,
    cluster_descriptors: dict[int, str],
    high_cluster_id: int | None,
    k: int,
    bucket_a_count: int,
    color_map: dict | None = None,
) -> None:
    descriptor_counts: dict[str, int] = {}
    for d in cluster_descriptors.values():
        descriptor_counts[d] = descriptor_counts.get(d, 0) + 1

    cmap_handles = []
    for i in range(n_clusters):
        descriptor = cluster_descriptors.get(i, "")
        tag = "  (high-license)" if high_cluster_id is not None and i == high_cluster_id else ""
        if descriptor:
            label_core = descriptor[0].upper() + descriptor[1:]
            label = f"{label_core} (id {i}){tag}" if descriptor_counts.get(descriptor, 0) > 1 else f"{label_core}{tag}"
        else:
            label = f"Cluster {i}{tag}"
        cmap_handles.append(
            mpatches.Patch(
                facecolor=cluster_color(i, descriptor=descriptor, color_map=color_map),
                edgecolor=POOL_EDGE,
                label=label,
            )
        )

    if bucket_a_count >= 1:
        bucket_a_label = "Cultivation allowed candidate"
        bucket_a_face, bucket_a_edge = "white", "#000"
    else:
        bucket_a_label = f"No candidate at k={k}"
        bucket_a_face, bucket_a_edge = "#f0f0f0", "#888"

    marker_handles = [
        Line2D([0], [0], marker="*", color="w", markerfacecolor="#000",
               markersize=15, markeredgecolor="white", markeredgewidth=1.5,
               label="Highest active licenses", linestyle=""),
        Line2D([0], [0], marker="D", color="w", markerfacecolor=bucket_a_face,
               markeredgecolor=bucket_a_edge, markeredgewidth=2.0, markersize=10,
               label=bucket_a_label, linestyle=""),
        Line2D([0], [0], marker="X", color="w", markerfacecolor="#000",
               markeredgecolor="white", markeredgewidth=1.5, markersize=12,
               label="Ordinance-limited comparison", linestyle=""),
        mpatches.Patch(facecolor=OUT_OF_POOL_COLOR, edgecolor=OUT_OF_POOL_EDGE, label="Not in analysis pool"),
        Line2D([0], [0], color=HIGH_CLUSTER_EDGE, linewidth=1.8, label="High-license cluster border"),
    ]

    ax.legend(
        handles=cmap_handles + marker_handles,
        loc="lower left",
        fontsize=8.5,
        frameon=True,
        framealpha=0.95,
    )
