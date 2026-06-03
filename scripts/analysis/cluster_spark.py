# PySpark NDVI feature prep and K-means for county clustering.

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Iterable

from cluster_support import REQUIRED_SEASONS, find_incomplete_county_years, report_completeness_error


def _normalize_local_path(path: str) -> Path:
    cleaned = path.replace("\\", "/").strip().strip('"')
    if len(cleaned) >= 2 and cleaned[1] == ":":
        drive = cleaned[0].lower()
        cleaned = f"/{drive}{cleaned[2:]}"
    return Path(cleaned)


def _ensure_java_env() -> None:
    if shutil.which("java"):
        return

    java_home = os.environ.get("JAVA_HOME", "").strip()
    if java_home:
        jdk_root = _normalize_local_path(java_home)
        for java_name in ("java.exe", "java"):
            java_bin = jdk_root / "bin" / java_name
            if java_bin.is_file():
                os.environ["JAVA_HOME"] = str(jdk_root)
                os.environ["PATH"] = str(jdk_root / "bin") + os.pathsep + os.environ.get("PATH", "")
                if shutil.which("java"):
                    return

    search_roots: list[Path] = []
    local_app = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app:
        search_roots.append(_normalize_local_path(local_app) / "Programs" / "Eclipse Adoptium")
    home = os.environ.get("USERPROFILE", os.environ.get("HOME", "")).strip()
    if home:
        search_roots.append(_normalize_local_path(home) / "AppData" / "Local" / "Programs" / "Eclipse Adoptium")
    search_roots.append(Path("/c/Program Files/Eclipse Adoptium"))

    for root in search_roots:
        if not root.is_dir():
            continue
        for jdk_dir in sorted(root.glob("jdk-17*"), reverse=True):
            for java_name in ("java.exe", "java"):
                java_exe = jdk_dir / "bin" / java_name
                if java_exe.is_file():
                    os.environ["JAVA_HOME"] = str(jdk_dir)
                    os.environ["PATH"] = str(jdk_dir / "bin") + os.pathsep + os.environ.get("PATH", "")
                    return


def build_spark_session(*, app_name: str):
    from pyspark.sql import SparkSession
    from pyspark.errors import PySparkRuntimeError

    _ensure_java_env()
    if shutil.which("java") is None:
        raise RuntimeError(
            "Java 17+ is required for PySpark clustering but was not found.\n"
            "\n"
            "Fix (Windows): install Temurin 17, then set JAVA_HOME to your real JDK folder.\n"
            "\n"
            "Git Bash:\n"
            '  export JAVA_HOME="$(ls -d "$HOME/AppData/Local/Programs/Eclipse Adoptium"/jdk-17* | head -1)"\n'
            '  export PATH="$JAVA_HOME/bin:$PATH"\n'
            "\n"
            "Then confirm:\n"
            "  java -version\n"
        )

    spark = (
        SparkSession.builder.appName(app_name)
        .master("local[*]")
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.ui.showConsoleProgress", "false")
    )
    try:
        spark = spark.getOrCreate()
    except PySparkRuntimeError as exc:
        raise RuntimeError(
            "PySpark failed to start the Java gateway. This usually means Java is missing or misconfigured.\n"
            "\n"
            "Fix: install Java 17+ and ensure `java -version` works in this shell.\n"
            "If installed but not found, set JAVA_HOME and PATH as described in docs/software_requirements.md.\n"
        ) from exc

    spark.sparkContext.setLogLevel("WARN")
    return spark


def prepare_ndvi_wide(
    spark,
    ndvi_parquet: Path,
    *,
    feature_cols: list[str],
    required_years: list[int] | None,
):
    from pyspark.sql import functions as F
    from pyspark.sql.window import Window

    df_long = spark.read.parquet(str(ndvi_parquet))

    geometry_priority = (
        F.when(F.col("geometry_source") == "tiger_2024_county_bbox", F.lit(0))
        .when(F.col("geometry_source") == "tiger_2024_county_polygon", F.lit(1))
        .when(F.col("geometry_source") == "built_in_bbox", F.lit(2))
        .otherwise(F.lit(3))
    )
    dedup_window = Window.partitionBy("county_name", "season", "year", "resolution_m").orderBy(
        geometry_priority
    )
    df_long = (
        df_long.withColumn("_geom_rank", F.row_number().over(dedup_window))
        .filter(F.col("_geom_rank") == 1)
        .drop("_geom_rank")
    )

    completeness_rows = (
        df_long.select("county_name", "year", "season", "mean_ndvi")
        .toPandas()
        .to_dict("records")
    )
    issues = find_incomplete_county_years(
        completeness_rows,
        required_seasons=REQUIRED_SEASONS,
        required_years=required_years,
    )
    if issues:
        report_completeness_error(issues)
        raise ValueError("incomplete NDVI seasons")

    df_by_season = df_long.groupBy("county_name", "season").agg(
        F.mean("mean_ndvi").alias("mean_ndvi"),
        F.countDistinct("year").alias("year_count"),
        F.array_sort(F.collect_set("year")).alias("years_used"),
        F.stddev_samp("mean_ndvi").alias("seasonal_std_ndvi"),
    )

    df_ndvi_wide = (
        df_by_season.groupBy("county_name")
        .pivot("season", ["spring", "summer", "fall"])
        .agg(F.first("mean_ndvi"))
        .withColumnRenamed("spring", "mean_ndvi_spring")
        .withColumnRenamed("summer", "mean_ndvi_summer")
        .withColumnRenamed("fall", "mean_ndvi_fall")
    )
    df_std_wide = (
        df_by_season.groupBy("county_name")
        .pivot("season", ["spring", "summer", "fall"])
        .agg(F.first("seasonal_std_ndvi"))
        .withColumnRenamed("spring", "seasonal_std_spring")
        .withColumnRenamed("summer", "seasonal_std_summer")
        .withColumnRenamed("fall", "seasonal_std_fall")
    )
    df_year_meta = df_by_season.groupBy("county_name").agg(
        F.max("year_count").alias("year_count"),
        F.first("years_used").alias("years_used"),
    )
    df_wide = (
        df_ndvi_wide.join(df_std_wide, on="county_name", how="inner")
        .join(df_year_meta, on="county_name", how="inner")
        .withColumn(
            "baseline_ndvi",
            (F.col("mean_ndvi_spring") + F.col("mean_ndvi_summer") + F.col("mean_ndvi_fall"))
            / F.lit(3.0),
        )
    )

    missing_seasons = [col for col in feature_cols if col not in df_wide.columns]
    if missing_seasons:
        raise ValueError(f"missing season columns after pivot: {missing_seasons}")

    return df_wide, df_wide.count()


def fit_kmeans(
    df_wide,
    *,
    k: int,
    feature_cols: Iterable[str],
    seed: int,
):
    from pyspark.ml import Pipeline
    from pyspark.ml.clustering import KMeans
    from pyspark.ml.feature import StandardScaler, VectorAssembler
    from pyspark.sql import functions as F

    feature_list = list(feature_cols)
    assembler = VectorAssembler(inputCols=feature_list, outputCol="features_raw")
    scaler = StandardScaler(
        inputCol="features_raw",
        outputCol="features",
        withMean=True,
        withStd=True,
    )
    kmeans = KMeans(featuresCol="features", predictionCol="cluster", k=k, seed=seed)
    model = Pipeline(stages=[assembler, scaler, kmeans]).fit(df_wide)
    preds = (
        model.transform(df_wide)
        .withColumn("years_used", F.concat_ws(",", F.col("years_used").cast("array<string>")))
        .select(
            "county_name",
            *feature_list,
            "seasonal_std_spring",
            "seasonal_std_summer",
            "seasonal_std_fall",
            "year_count",
            "years_used",
            "baseline_ndvi",
            "cluster",
        )
    )
    wcss = float(model.stages[-1].summary.trainingCost)
    return preds.toPandas(), wcss
