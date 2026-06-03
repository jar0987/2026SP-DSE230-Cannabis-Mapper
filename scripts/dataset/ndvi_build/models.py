# Data models for county-season NDVI build.

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CountyGeometry:
    name: str
    county_fips: str | None
    bbox: tuple[float, float, float, float]
    geometry: object | None
    geometry_source: str


@dataclass(frozen=True)
class SeasonWindow:
    name: str
    start_date: str
    end_date: str
