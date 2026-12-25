"""models.py - plain dataclasses that mirror the SQLite tables (CropSage, Twinkle)."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, asdict, field
from typing import Optional


@dataclass
class User:
    id: int
    google_sub: str            # Google's stable user id
    email: str
    name: str
    picture: Optional[str]
    preferred_language: str    # "en" or "hi"
    created_at: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "User":
        names = cls.__dataclass_fields__.keys()        # ignores any extra columns
        return cls(**{k: row[k] for k in row.keys() if k in names})

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Detection:
    id: int
    user_id: int
    image_path: str
    crop: Optional[str]
    disease: Optional[str]
    confidence: Optional[float]
    low_confidence: bool  # True when confidence < 0.70
    created_at: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Detection":
        data = {k: row[k] for k in row.keys()}
        data["low_confidence"] = bool(data["low_confidence"])
        return cls(**data)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Recommendation:
    id: int
    user_id: int
    detection_id: Optional[int]
    query: str
    response: str
    language: str
    sources: list = field(default_factory=list)  # [{"title": ..., "url": ...}]
    created_at: str = ""

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Recommendation":
        data = {k: row[k] for k in row.keys()}
        data["sources"] = json.loads(data.pop("sources_json") or "[]")
        return cls(**data)

    def to_dict(self) -> dict:
        return asdict(self)
