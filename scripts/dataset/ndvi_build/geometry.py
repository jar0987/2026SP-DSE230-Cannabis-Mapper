# County geometry loading (TIGER bbox or TIGER polygon).

from __future__ import annotations

import struct
import zipfile
from pathlib import Path
from typing import Iterable

from ndvi_build.constants import DEFAULT_SEASONS
from ndvi_build.models import CountyGeometry, SeasonWindow


# Build CDSE date windows from season names and a calendar year.
def season_windows(year: int, season_names: Iterable[str]) -> list[SeasonWindow]:
    return [
        SeasonWindow(name=name, start_date=f"{year}-{start}", end_date=f"{year}-{end}")
        for name in season_names
        for start, end in [DEFAULT_SEASONS[name]]
    ]


def _zip_member_bytes(zip_path: Path, suffix: str) -> bytes:
    with zipfile.ZipFile(zip_path) as archive:
        matches = [name for name in archive.namelist() if name.lower().endswith(suffix)]
        if not matches:
            raise FileNotFoundError(f"No {suffix} member found in {zip_path}")
        return archive.read(matches[0])


# Parse TIGER county attributes from the shapefile DBF sidecar (no geopandas).
def _parse_dbf_records(dbf_bytes: bytes) -> list[dict[str, str]]:
    record_count = struct.unpack("<I", dbf_bytes[4:8])[0]
    header_length = struct.unpack("<H", dbf_bytes[8:10])[0]
    record_length = struct.unpack("<H", dbf_bytes[10:12])[0]

    fields: list[tuple[str, int, int]] = []
    offset = 1
    position = 32
    while position < header_length and dbf_bytes[position] != 0x0D:
        descriptor = dbf_bytes[position : position + 32]
        name = descriptor[:11].split(b"\x00", 1)[0].decode("ascii").strip()
        length = descriptor[16]
        fields.append((name, offset, length))
        offset += length
        position += 32

    records: list[dict[str, str]] = []
    for index in range(record_count):
        start = header_length + index * record_length
        raw_record = dbf_bytes[start : start + record_length]
        if not raw_record or raw_record[0:1] == b"*":
            continue
        record: dict[str, str] = {}
        for name, field_offset, length in fields:
            value = raw_record[field_offset : field_offset + length]
            record[name] = value.decode("latin1").strip()
        records.append(record)
    return records


# Read bounding boxes from the shapefile SHP binary (polygon records only).
def _parse_shp_bboxes(shp_bytes: bytes) -> list[tuple[float, float, float, float] | None]:
    bboxes: list[tuple[float, float, float, float] | None] = []
    position = 100
    while position + 8 <= len(shp_bytes):
        content_length_words = struct.unpack(">i", shp_bytes[position + 4 : position + 8])[0]
        content_start = position + 8
        content_end = content_start + content_length_words * 2
        content = shp_bytes[content_start:content_end]
        if len(content) < 4:
            break
        shape_type = struct.unpack("<i", content[:4])[0]
        if shape_type in {3, 5, 8, 13, 15, 18, 23, 25, 28, 31} and len(content) >= 36:
            bboxes.append(struct.unpack("<4d", content[4:36]))
        else:
            bboxes.append(None)
        position = content_end
    return bboxes


# Default path: TIGER 2024 county zip, bbox per county (no geopandas).
def load_tiger_bbox_geometries(
    county_zip: Path, county_names: Iterable[str]
) -> list[CountyGeometry]:
    if not county_zip.exists():
        raise FileNotFoundError(
            f"Missing TIGER county ZIP at {county_zip}. "
            "Place tl_2024_us_county.zip under data/raw/us_federal_census/county/."
        )

    dbf_records = _parse_dbf_records(_zip_member_bytes(county_zip, ".dbf"))
    shp_bboxes = _parse_shp_bboxes(_zip_member_bytes(county_zip, ".shp"))
    requested = {name.upper() for name in county_names}
    include_all = "ALL" in requested

    geometries: list[CountyGeometry] = []
    for record, bbox in zip(dbf_records, shp_bboxes, strict=False):
        if record.get("STATEFP") != "06" or bbox is None:
            continue
        name = record.get("NAME", "")
        if not include_all and name.upper() not in requested:
            continue
        geometries.append(
            CountyGeometry(
                name=name,
                county_fips=f"{record.get('STATEFP')}{record.get('COUNTYFP')}",
                bbox=tuple(float(value) for value in bbox),
                geometry=None,
                geometry_source="tiger_2024_county_bbox",
            )
        )

    if not include_all:
        found = {county.name.upper() for county in geometries}
        missing = sorted(requested - found)
        if missing:
            raise ValueError(f"Requested counties not found in TIGER file: {', '.join(missing)}")

    return sorted(geometries, key=lambda county: county.name)


# Optional: full county polygons via geopandas (heavier dependency).
def load_tiger_geometries(county_zip: Path, county_names: Iterable[str]) -> list[CountyGeometry]:
    try:
        import geopandas as gpd
    except ImportError as exc:
        raise RuntimeError(
            "TIGER geometry mode requires geopandas. Use --geometry-source tiger-bbox instead."
        ) from exc

    if not county_zip.exists():
        raise FileNotFoundError(
            f"Missing TIGER county ZIP at {county_zip}. "
            "Place tl_2024_us_county.zip under data/raw/us_federal_census/county/."
        )

    counties = gpd.read_file(f"zip://{county_zip}")
    counties = counties[counties["STATEFP"] == "06"].copy().to_crs("EPSG:4326")
    requested = {name.upper() for name in county_names}
    selected = counties[counties["NAME"].str.upper().isin(requested)].copy()

    found = {name.upper() for name in selected["NAME"]}
    missing = sorted(requested - found)
    if missing:
        raise ValueError(f"Requested counties not found in TIGER file: {', '.join(missing)}")

    geometries: list[CountyGeometry] = []
    for _, row in selected.sort_values("NAME").iterrows():
        geometries.append(
            CountyGeometry(
                name=row["NAME"],
                county_fips=f"{row['STATEFP']}{row['COUNTYFP']}",
                bbox=tuple(row.geometry.bounds),
                geometry=row.geometry,
                geometry_source="tiger_2024_county_polygon",
            )
        )
    return geometries


def load_county_geometries(
    county_names: list[str],
    geometry_source: str,
    county_zip: Path,
) -> list[CountyGeometry]:
    requested = {name.upper() for name in county_names}
    if geometry_source == "tiger-bbox" or "ALL" in requested:
        return load_tiger_bbox_geometries(county_zip, county_names)
    if geometry_source == "tiger":
        return load_tiger_geometries(county_zip, county_names)
    raise ValueError(
        f"Unsupported geometry_source {geometry_source!r}. Use tiger-bbox or tiger."
    )
