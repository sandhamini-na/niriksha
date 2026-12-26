"""
SQLAlchemy ORM models matching Section 8:
SOURCE, SEGMENT, FEATURE, ASSESSMENT, plus DATA_QUALITY_ISSUE.
"""
from __future__ import annotations

from sqlalchemy import Boolean, Column, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from api.database import Base


class Source(Base):
    __tablename__ = "sources"

    id = Column(String, primary_key=True, index=True)
    name = Column(String, nullable=False)
    licence = Column(String, nullable=False)
    url = Column(String, nullable=False)
    download_date = Column(String, nullable=True)
    precision = Column(String, nullable=False)
    coverage = Column(String, nullable=False)
    status = Column(String, nullable=False, default="UNKNOWN")
    known_limitations = Column(Text, nullable=True)


class Segment(Base):
    __tablename__ = "segments"

    id = Column(String, primary_key=True, index=True)
    road = Column(String, nullable=False, index=True)
    road_section = Column(String, nullable=False, index=True)  # e.g. "NH 516E" or "Maredumilli Road (SH 41)"
    geometry = Column(Text, nullable=False)  # GeoJSON LineString in EPSG:4326
    version = Column(String, nullable=False)
    zone = Column(String, nullable=False, index=True)
    length_m = Column(Float, nullable=False)
    is_divided_carriageway = Column(Boolean, nullable=False, default=False)
    start_lat = Column(Float, nullable=False)
    start_lon = Column(Float, nullable=False)
    end_lat = Column(Float, nullable=False)
    end_lon = Column(Float, nullable=False)

    features = relationship("Feature", back_populates="segment", cascade="all, delete-orphan")
    assessments = relationship("Assessment", back_populates="segment", cascade="all, delete-orphan")


class Feature(Base):
    __tablename__ = "features"

    id = Column(String, primary_key=True, index=True)
    segment_id = Column(String, ForeignKey("segments.id", ondelete="CASCADE"), nullable=False, index=True)
    type = Column(String, nullable=False, index=True)
    value = Column(Text, nullable=True)  # JSON-encoded or scalar string
    state = Column(String, nullable=False, index=True)  # PRESENT | CONFIRMED_ABSENT | UNKNOWN
    source_id = Column(String, ForeignKey("sources.id"), nullable=True)

    segment = relationship("Segment", back_populates="features")


class Assessment(Base):
    __tablename__ = "assessments"

    id = Column(String, primary_key=True, index=True)
    segment_id = Column(String, ForeignKey("segments.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String, nullable=False, index=True)  # ELEVATED RISK | NO ELEVATED RISK IDENTIFIED | INSUFFICIENT DATA
    rank = Column(Integer, nullable=False, index=True)
    confidence = Column(String, nullable=False)  # HIGH | MEDIUM | LOW
    triggered_count = Column(Integer, nullable=False, default=0)
    exposure_count = Column(Integer, nullable=False, default=0)
    reasons = Column(Text, nullable=False)  # JSON list of triggered reasons
    unknowns = Column(Text, nullable=False)  # JSON list of unknown attributes
    evidence = Column(Text, nullable=False)  # JSON dict of confirmed vs inferred vs context
    recommended_inspections = Column(Text, nullable=False)  # JSON list of inspection actions
    rules_version = Column(String, nullable=False)
    assessment_date = Column(String, nullable=False)

    segment = relationship("Segment", back_populates="assessments")


class DataQualityIssue(Base):
    __tablename__ = "data_quality_issues"

    id = Column(String, primary_key=True, index=True)
    source_id = Column(String, nullable=True)
    category = Column(String, nullable=False, index=True)  # INVALID_COORDINATES | DUPLICATE_FEATURE | MISSING_GEOMETRY | INCOMPLETE_ATTRIBUTES | OUTDATED_DATASET
    severity = Column(String, nullable=False)  # QUARANTINED | WARNING
    record_ref = Column(String, nullable=True)
    detail = Column(Text, nullable=False)
    detected_at = Column(String, nullable=False)
