# Color palettes, marker styles, and label conventions.

from __future__ import annotations


DESCRIPTOR_TO_COLOR: dict[str, str] = {
    "forest-like / stable":         "#2ca02c",
    "desert / low NDVI":            "#ff7f0e",
    "mid-NDVI / mixed":             "#1f77b4",
    "mid-NDVI / summer dry-down":   "#8c564b",
    "summer dry-down":              "#d4a373",
    "snowmelt-shifted / late peak": "#9467bd",
    "empty":                        "#e8e8e8",
}

TAB10_HEX: list[str] = [
    "#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd",
    "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22", "#17becf",
]

OUT_OF_POOL_COLOR = "#e8e8e8"
OUT_OF_POOL_EDGE = "#bdbdbd"
POOL_EDGE = "#444"
HIGH_CLUSTER_EDGE = "#111"


# Resolve color: color_map -> descriptor -> tab10 fallback.
def cluster_color(cluster_id: int | None, descriptor: str | None = None, color_map: dict | None = None) -> str:
    if color_map is not None and cluster_id is not None:
        key = int(cluster_id) if cluster_id is not None else cluster_id
        if key in color_map:
            return color_map[key]

    if descriptor and descriptor in DESCRIPTOR_TO_COLOR:
        return DESCRIPTOR_TO_COLOR[descriptor]

    if cluster_id is None:
        return OUT_OF_POOL_COLOR
    idx = int(cluster_id) % 10
    return TAB10_HEX[idx]


# Build {cluster_id: hex_color} with high-license cluster priority.
def build_cluster_color_map(cluster_descriptors: dict[int, str], high_cluster_id: int | None = None) -> dict[int, str]:
    color_map: dict[int, str] = {}
    used: set[str] = set()

    if high_cluster_id is not None and high_cluster_id in cluster_descriptors:
        target = DESCRIPTOR_TO_COLOR.get(cluster_descriptors[high_cluster_id])
        if target:
            color_map[high_cluster_id] = target
            used.add(target)

    for cid, descriptor in sorted(cluster_descriptors.items()):
        if cid in color_map:
            continue
        target = DESCRIPTOR_TO_COLOR.get(descriptor)
        if target and target not in used:
            color_map[cid] = target
            used.add(target)

    for cid in sorted(cluster_descriptors.keys()):
        if cid in color_map:
            continue
        for offset in range(10):
            candidate = TAB10_HEX[(int(cid) + offset) % 10]
            if candidate not in used:
                color_map[cid] = candidate
                used.add(candidate)
                break
        else:
            color_map[cid] = "#888888"

    return color_map
