"""Pydantic response models for the My Bharat API.

Every observation-bearing response includes source_name, source_url,
and retrieved_at to satisfy the source-attribution requirement.
"""
from typing import Optional
from pydantic import BaseModel


class ObservationOut(BaseModel):
    indicator_id: str
    country_iso3: str
    year: int
    value: Optional[float]
    source_name: str
    source_url: str
    source_last_updated: Optional[str]
    retrieved_at: str


class IndicatorMeta(BaseModel):
    id: str
    label: str
    category: str
    unit: str
    source: str
    higher_is_better: Optional[bool]


class CountryLatest(BaseModel):
    iso3: str
    observations: list[ObservationOut]


class HistorySeries(BaseModel):
    indicator_id: str
    iso3: str
    series: list[ObservationOut]


class CompareRow(BaseModel):
    country_iso3: str
    year: int
    value: Optional[float]
    source_name: str
    source_url: str
    retrieved_at: str


class CompareResponse(BaseModel):
    indicator_id: str
    rows: list[CompareRow]


class CategoryResponse(BaseModel):
    category: str
    iso3: str
    observations: list[ObservationOut]


class SourceInfo(BaseModel):
    source_name: str
    source_url: str


class SourcesResponse(BaseModel):
    sources: list[SourceInfo]


class RefreshSummary(BaseModel):
    worldbank: int
    who_gho: int
    owid: int
    total: int
    started_at: str
    finished_at: str
