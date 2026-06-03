# Elbow and t-SNE diagnostics for NDVI-only county clustering (presentation support).

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.manifold import TSNE
from sklearn.preprocessing import StandardScaler


FEATURE_COLUMNS = ["mean_ndvi_spring", "mean_ndvi_summer", "mean_ndvi_fall"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cluster-csv",
        default="data/processed/sentinel_2/cluster_license_density_k3.csv",
        help="Canonical cluster CSV with NDVI features and cluster assignments.",
    )
    parser.add_argument(
        "--output",
        default="data/processed/sentinel_2/cluster_eda_diagnostics.png",
        help="Output PNG path for elbow + t-SNE diagnostics.",
    )
    parser.add_argument("--max-k", type=int, default=8, help="Maximum k value for elbow plot.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility.")
    return parser.parse_args()


def load_features(path: Path) -> tuple[pd.DataFrame, np.ndarray]:
    df = pd.read_csv(path)
    missing = [column for column in FEATURE_COLUMNS if column not in df.columns]
    if missing:
        raise ValueError(f"missing feature columns in {path}: {missing}")
    features = df[FEATURE_COLUMNS].to_numpy(dtype=float)
    scaled = StandardScaler().fit_transform(features)
    return df, scaled


def elbow_scores(features: np.ndarray, max_k: int, seed: int) -> pd.DataFrame:
    max_k = min(max_k, len(features) - 1)
    rows = []
    for k_value in range(1, max_k + 1):
        model = KMeans(n_clusters=k_value, n_init=50, random_state=seed)
        model.fit(features)
        rows.append({"k": k_value, "wcss": float(model.inertia_)})
    scores = pd.DataFrame(rows)
    first = scores.iloc[0]
    last = scores.iloc[-1]
    line = np.array([last["k"] - first["k"], last["wcss"] - first["wcss"]], dtype=float)
    line_norm = np.linalg.norm(line)
    distances = []
    for _, row in scores.iterrows():
        point = np.array([row["k"] - first["k"], row["wcss"] - first["wcss"]], dtype=float)
        if line_norm == 0:
            distances.append(0.0)
        else:
            # 2D cross-product magnitude without np.cross's deprecated 2-vector path.
            distances.append(abs(line[0] * point[1] - line[1] * point[0]) / line_norm)
    scores["elbow_distance"] = distances
    scores["suggested_elbow"] = scores["elbow_distance"].eq(scores["elbow_distance"].max())
    return scores


def tsne_embedding(features: np.ndarray, seed: int) -> np.ndarray:
    perplexity = min(12, max(5, (len(features) - 1) // 3))
    model = TSNE(
        n_components=2,
        perplexity=perplexity,
        init="pca",
        learning_rate="auto",
        random_state=seed,
        max_iter=1000,
    )
    return model.fit_transform(features)


def plot_diagnostics(
    df: pd.DataFrame,
    features: np.ndarray,
    scores: pd.DataFrame,
    output: Path,
    seed: int,
) -> None:
    embedding = tsne_embedding(features, seed=seed)
    df = df.copy()
    df["tsne_x"] = embedding[:, 0]
    df["tsne_y"] = embedding[:, 1]

    high_license_cluster = int(df.groupby("cluster")["n_cult_active"].sum().idxmax())
    suggested_k = int(scores.loc[scores["suggested_elbow"], "k"].iloc[0])

    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5), constrained_layout=True)
    ax_elbow, ax_tsne = axes

    ax_elbow.plot(scores["k"], scores["wcss"], marker="o", color="#2C5F2D", linewidth=2)
    ax_elbow.axvline(3, color="#97BC62", linestyle="--", linewidth=1.5, label="headline k=3")
    ax_elbow.axvline(4, color="#B85042", linestyle=":", linewidth=1.5, label="support k=4")
    ax_elbow.scatter(
        [suggested_k],
        scores.loc[scores["suggested_elbow"], "wcss"],
        s=120,
        color="#1F2A1F",
        zorder=5,
        label=f"knee heuristic: k={suggested_k}",
    )
    ax_elbow.set_title("Elbow check on standardized seasonal NDVI")
    ax_elbow.set_xlabel("KMeans cluster count")
    ax_elbow.set_ylabel("WCSS / inertia")
    ax_elbow.grid(alpha=0.25)
    ax_elbow.legend(frameon=False, fontsize=9)

    colors = {0: "#1f77b4", 1: "#ff7f0e", 2: "#2ca02c", 3: "#d62728", 4: "#9467bd"}
    for cluster_id, members in df.groupby("cluster"):
        label = f"cluster {cluster_id}"
        if int(cluster_id) == high_license_cluster:
            label += " (high-license)"
        ax_tsne.scatter(
            members["tsne_x"],
            members["tsne_y"],
            s=80,
            color=colors.get(int(cluster_id), "#6B7268"),
            edgecolor="white",
            linewidth=0.8,
            label=label,
            alpha=0.9,
        )

    highlight = df[df["county_name"].isin(["El Dorado", "Humboldt", "Trinity", "Mendocino"])]
    for _, row in highlight.iterrows():
        ax_tsne.annotate(
            row["county_name"],
            (row["tsne_x"], row["tsne_y"]),
            xytext=(5, 5),
            textcoords="offset points",
            fontsize=8,
            weight="bold" if row["county_name"] == "El Dorado" else "normal",
        )

    ax_tsne.set_title("t-SNE sanity check: NDVI-only county features")
    ax_tsne.set_xlabel("t-SNE 1")
    ax_tsne.set_ylabel("t-SNE 2")
    ax_tsne.grid(alpha=0.2)
    ax_tsne.legend(frameon=False, fontsize=8, loc="best")

    fig.suptitle(
        "Pre-clustering diagnostics: KMeans uses only spring/summer/fall NDVI",
        fontsize=14,
        fontweight="bold",
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=200)
    plt.close(fig)


def main() -> int:
    args = parse_args()
    cluster_csv = Path(args.cluster_csv)
    output = Path(args.output)
    df, features = load_features(cluster_csv)
    scores = elbow_scores(features, max_k=args.max_k, seed=args.seed)
    plot_diagnostics(df, features, scores, output, seed=args.seed)

    scores_path = output.with_suffix(".csv")
    scores.to_csv(scores_path, index=False)
    suggested_k = int(scores.loc[scores["suggested_elbow"], "k"].iloc[0])
    print(f"wrote {output}")
    print(f"wrote {scores_path}")
    print(f"elbow heuristic suggests k={suggested_k}; report uses k=3 headline + k=4 support")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
