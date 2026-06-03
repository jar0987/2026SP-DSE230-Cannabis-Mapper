# Software Requirements

## Runtime

| Component | Version | Required for |
|-----------|---------|--------------|
| Python | 3.10+ (3.11 recommended) | All scripts |
| Bash | Git Bash (Windows) or native bash | `scripts/*.sh` |
| Java JDK | 17+ | PySpark clustering only |
| Git | any recent | clone / export |

## Optional

| Component | When needed |
|-----------|-------------|
| Internet | Not required for grading |
| Node.js 18+ | Optional local report/presentation tooling (not required for grading) |

## Python packages

Installed by `bash scripts/setup_local_env.sh` from [`requirements.txt`](../requirements.txt):

pandas, numpy, pydantic, pyarrow, sentinelhub, shapely, python-dotenv, rasterio, matplotlib, pyspark, geopandas, scikit-learn

## Setup

```bash
bash scripts/setup_local_env.sh
bash scripts/run_all.sh
```

Raw data: included in the combined submission ZIP under `data/raw/`. See [how_to_load_raw_data.md](./how_to_load_raw_data.md).

## Java (PySpark)

```bash
java -version   # must report 17 or higher
```

Install Temurin 17: [adoptium.net](https://adoptium.net/temurin/releases/?version=17) or `winget install EclipseAdoptium.Temurin.17.JDK`.

If `java` is not on PATH after install, use **forward slashes only** in Git Bash:

```bash
export JAVA_HOME="$(ls -d "$HOME/AppData/Local/Programs/Eclipse Adoptium"/jdk-17* | head -1)"
export PATH="$JAVA_HOME/bin:$PATH"
java -version
```

Or set the exact folder explicitly (Git Bash; replace `$USERNAME` with your Windows login if needed):

```bash
export JAVA_HOME="/c/Users/$USERNAME/AppData/Local/Programs/Eclipse Adoptium/jdk-17.0.19.10-hotspot"
export PATH="$JAVA_HOME/bin:$PATH"
```

PowerShell equivalent: `$env:JAVA_HOME = "C:\Users\$env:USERNAME\AppData\Local\Programs\Eclipse Adoptium\jdk-17.0.19.10-hotspot"`

Do not mix `\` and `/`, and do not copy placeholder names like `jdk-17.0.x.y-hotspot`.

`run_all.sh` auto-detects Temurin 17 when `java` is missing or `JAVA_HOME` is wrong.

Benign PySpark warnings on Windows (`winutils.exe`, native-hadoop) are safe to ignore at this scale.

## Windows notes

Primary test environment: **Windows + Git Bash**. Run shell scripts from Git Bash, not CMD. If Python opens the Microsoft Store, install from [python.org](https://www.python.org/downloads/) with **Add to PATH**, or disable App execution aliases for `python.exe`.

## More

[pipeline_overview.md](./pipeline_overview.md) · [cdse_sentinel2_setup.md](./cdse_sentinel2_setup.md)
