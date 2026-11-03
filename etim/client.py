"""R1: bSDD client for ETIM with a disk cache (SQLite, keyed by URL, zlib-compressed).

ETIM 10.0 is static, so responses never expire; once warmed the client works offline.
Polite defaults: descriptive User-Agent, 15 s timeout, exponential backoff on 429/5xx (max 3
retries), at most 4 concurrent requests.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import zlib
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlencode

import httpx

from etim import config

_sem = threading.BoundedSemaphore(config.CONCURRENCY)
_lock = threading.RLock()


@dataclass
class EtimClassSummary:
    code: str
    name: str
    uri: str
    parent: str | None = None
    description: str = ""
    ifc: list[str] = field(default_factory=list)


@dataclass
class EtimFeature:
    code: str
    name: str
    data_type: str                 # String | Real | Integer | Boolean | ...
    value_kind: str = "Single"     # Single | Range
    units: list[str] = field(default_factory=list)
    allowed_values: list[str] = field(default_factory=list)
    property_set: str = ""


@dataclass
class EtimClass:
    code: str
    name: str
    uri: str
    dictionary: str
    description: str = ""
    parent_code: str | None = None
    parent: str | None = None
    synonyms: list[str] = field(default_factory=list)
    ifc: list[str] = field(default_factory=list)
    features: list[EtimFeature] = field(default_factory=list)

    def to_json(self) -> dict:
        d = dict(self.__dict__)
        d["features"] = [f.__dict__ for f in self.features]
        return d

    @classmethod
    def from_json(cls, d: dict) -> "EtimClass":
        d = dict(d)
        d["features"] = [EtimFeature(**f) for f in d.get("features", [])]
        return cls(**d)


class Cache:
    def __init__(self, path=config.CACHE_DB):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("create table if not exists r (url text primary key, body blob)")

    def get(self, url: str) -> Any | None:
        with _lock:
            row = self.db.execute("select body from r where url=?", (url,)).fetchone()
        return json.loads(zlib.decompress(row[0])) if row else None

    def put(self, url: str, body: Any):
        with _lock:
            self.db.execute("insert or replace into r values (?,?)", (url, zlib.compress(json.dumps(body).encode())))
            self.db.commit()


class BsddClient:
    def __init__(self, cache: Cache | None = None, offline: bool = False):
        self.cache = cache or Cache()
        self.offline = offline
        self.http = httpx.Client(timeout=config.TIMEOUT_S, headers={"User-Agent": config.USER_AGENT})

    def cached(self, path: str, params: dict) -> Any | None:
        return self.cache.get(f"{config.BSDD}/{path}?{urlencode(params)}")

    def get_json(self, path: str, params: dict, retries: int = config.MAX_RETRIES) -> Any:
        url = f"{config.BSDD}/{path}?{urlencode(params)}"
        hit = self.cache.get(url)
        if hit is not None:
            return hit
        if self.offline:
            raise LookupError(f"offline and not cached: {url}")
        for attempt in range(retries + 1):
            with _sem:
                r = self.http.get(url)
            if r.status_code == 429 or r.status_code >= 500:
                if attempt == retries:
                    r.raise_for_status()
                ra = r.headers.get("Retry-After")
                time.sleep(float(ra) if ra and ra.replace(".", "").isdigit() else 2 ** (attempt + 1))
                continue
            r.raise_for_status()
            body = r.json()
            self.cache.put(url, body)
            return body

    # -- public API -----------------------------------------------------------------
    def search_classes(self, text: str, limit: int = 10, dictionary: str = config.ETIM_URI) -> list[EtimClassSummary]:
        d = self.get_json("TextSearch/v1", {"SearchText": text, "DictionaryUris": dictionary, "Limit": limit})
        return [EtimClassSummary(code=c["referenceCode"], name=c["name"], uri=c["uri"], parent=c.get("parentClassName"),
                                 description=c.get("description") or "", ifc=c.get("relatedIfcEntityNames") or [])
                for c in d.get("classes", [])]

    def get_class(self, uri_or_code: str, dictionary: str = config.ETIM_URI, retries: int = config.MAX_RETRIES) -> EtimClass:
        uri = uri_or_code if uri_or_code.startswith("http") else f"{dictionary}/class/{uri_or_code}"
        d = self.get_json("Class/v1", {"Uri": uri, "IncludeClassProperties": "true"}, retries=retries)
        return parse_class(d)

    def cached_class(self, uri: str) -> EtimClass | None:
        d = self.cached("Class/v1", {"Uri": uri, "IncludeClassProperties": "true"})
        return parse_class(d) if d else None

    def list_classes(self, dictionary: str, page: int = 1000) -> list[dict]:
        out, offset = [], 0
        while True:
            d = self.get_json("Dictionary/v1/Classes", {"Uri": dictionary, "Limit": page, "Offset": offset})
            out += d.get("classes", [])
            offset += d.get("classesCount", 0)
            if not d.get("classesCount") or offset >= d.get("classesTotalCount", 0):
                return out


def _clean(v):
    return None if v in (None, "None", "") else v


def parse_class(d: dict) -> EtimClass:
    feats = []
    for p in d.get("classProperties") or []:
        feats.append(EtimFeature(
            code=p.get("propertyCode") or p.get("code") or "", name=p.get("name", ""), data_type=p.get("dataType") or "",
            value_kind=p.get("propertyValueKind") or "Single", units=p.get("units") or [],
            allowed_values=[a.get("value") for a in (p.get("allowedValues") or []) if a.get("value")],
            property_set=p.get("propertySet") or ""))
    parent = d.get("parentClassReference") or {}
    return EtimClass(code=d.get("referenceCode") or d.get("code"), name=d.get("name", ""), uri=d.get("uri", ""),
                     dictionary=d.get("dictionaryUri", ""), description=_clean(d.get("definition")) or _clean(d.get("description")) or "",
                     parent_code=parent.get("code"), parent=parent.get("name"), synonyms=d.get("synonyms") or [],
                     ifc=d.get("relatedIfcEntityNames") or [], features=feats)
