"""Catalog layer: the shared Azure AI Search index plus a local catalog (the union).

* `AzureSearch`: Entra bearer token (DefaultAzureCredential / az login), cached responses.
  The shared index `articles` holds only 41 documents and no vector field (S0).
* `LocalCatalog`: ARTIKELLISTA (7,831 articles from the school's packing protocol) union the
  41 index docs. Keyword search = char n-gram TF-IDF (handles Swedish compounds such as
  TOALETTPAPPERSHÅLLARE vs "toapappershållare") plus exact token/number hits; semantic search
  = text-embedding-3-large over "name | description", computed once and cached.
"""
from __future__ import annotations

import csv
import functools
import hashlib
import json
import re
import time

import numpy as np
import requests

from glassmap import config
from glassmap.config import CACHE, DATA, EMBED_MODEL

OWN_BRAND_RE = re.compile(r"A-COLLECTION|A-COLL\b|\bBASIC\b|A-COLL\.", re.I)


def is_own_brand(doc: dict) -> bool:
    return bool(OWN_BRAND_RE.search(f"{doc.get('name', '')} {doc.get('description', '')}"))


def doc_text(doc: dict) -> str:
    return f"{doc['name']} | {doc.get('description', '')}".strip(" |")


# --------------------------------------------------------------------------- Azure AI Search
class AzureSearch:
    def __init__(self):
        self._tok, self._exp = None, 0
        self.cache_dir = CACHE / "search"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _token(self) -> str:
        if time.time() > self._exp - 120:
            from azure.identity import DefaultAzureCredential
            t = DefaultAzureCredential(exclude_interactive_browser_credential=True).get_token(
                f"{config.SEARCH_RESOURCE}/.default")
            self._tok, self._exp = t.token, t.expires_on
        return self._tok

    def search(self, body: dict) -> dict:
        key = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        p = self.cache_dir / f"{key}.json"
        if p.exists():
            return json.loads(p.read_text())
        url = f"{config.SEARCH_ENDPOINT}/indexes/{config.SEARCH_INDEX}/docs/search?api-version={config.SEARCH_API_VERSION}"
        r = requests.post(url, json=body, headers={"Authorization": f"Bearer {self._token()}"}, timeout=30)
        r.raise_for_status()
        d = r.json()
        p.write_text(json.dumps(d, ensure_ascii=False))
        return d

    def keyword(self, q: str, top: int = 10, filter: str | None = None) -> list[dict]:
        body = {"search": q, "top": top, "count": True}
        if filter:
            body["filter"] = filter
        return self.search(body)["value"]

    def get_by_article_no(self, no: str) -> list[dict]:
        esc = no.replace("'", "''")
        try:
            return self.search({"search": "*", "filter": f"article_number eq '{esc}'", "top": 5})["value"]
        except requests.HTTPError:  # field not filterable: fall back to keyword + exact check
            return [d for d in self.keyword(f'"{no}"', top=10) if d["article_number"] == no]

    def all_docs(self) -> list[dict]:
        return self.search({"search": "*", "top": 1000, "count": True})["value"]


# --------------------------------------------------------------------------- local catalog
TOKEN_RE = re.compile(r"[0-9A-ZÅÄÖ][0-9A-ZÅÄÖ\-\.]*", re.I)


def tokens(s: str) -> list[str]:
    return [t.strip(".-").upper() for t in TOKEN_RE.findall(s) if t.strip(".-")]


class LocalCatalog:
    def __init__(self, include_index: bool = True):
        docs: list[dict] = []
        with open(DATA / "catalog" / "ahlsell-articles.csv", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                docs.append({"article_no": r["article_no"], "name": r["name"], "description": r["description"],
                             "unit": r["unit"], "source": "artikellista"})
        if include_index:
            idx = json.load(open(DATA / "catalog" / "ai-search-articles.json", encoding="utf-8"))["articles"]
            have = {(d["article_no"], d["name"]) for d in docs}
            for a in idx:
                if (a["article_number"], a["name"]) not in have:
                    docs.append({"article_no": a["article_number"], "name": a["name"],
                                 "description": a.get("description", ""), "unit": a.get("unit", ""),
                                 "source": "ai_search_index"})
        for i, d in enumerate(docs):
            d["idx"] = i
            d["own_brand"] = is_own_brand(d)
        self.docs = docs
        self.by_no: dict[str, list[int]] = {}
        self.tok_index: dict[str, set[int]] = {}
        for d in docs:
            self.by_no.setdefault(d["article_no"].upper(), []).append(d["idx"])
            for t in set(tokens(doc_text(d))):
                self.tok_index.setdefault(t, set()).add(d["idx"])
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True, sublinear_tf=True)
        self.X = self.vec.fit_transform([doc_text(d) for d in docs])
        self._emb = None

    def __len__(self):
        return len(self.docs)

    # exact lookups -----------------------------------------------------------------
    def get_by_article_no(self, no: str) -> list[dict]:
        return [self.docs[i] for i in self.by_no.get(no.upper(), [])]

    def token_hits(self, tok: str) -> list[dict]:
        """Docs whose name/description contains this token (e.g. a supplier designation 988113)."""
        return [self.docs[i] for i in sorted(self.tok_index.get(tok.upper(), set()))]

    # keyword ------------------------------------------------------------------------
    def keyword(self, q: str, top: int = 20, own_brand_only: bool = False) -> list[tuple[dict, float]]:
        if not q.strip():
            return []
        s = (self.X @ self.vec.transform([q]).T).toarray().ravel()
        if own_brand_only:
            mask = np.array([d["own_brand"] for d in self.docs])
            s = np.where(mask, s, -1)
        order = np.argsort(-s)[:top]
        return [(self.docs[i], float(s[i])) for i in order if s[i] > 0]

    # semantic -----------------------------------------------------------------------
    @property
    def emb(self) -> np.ndarray:
        if self._emb is None:
            from glassmap.llm import embed
            self._emb = embed(EMBED_MODEL, [doc_text(d) for d in self.docs])
        return self._emb

    def semantic(self, qvec: np.ndarray, top: int = 20, own_brand_only: bool = False) -> list[tuple[dict, float]]:
        s = self.emb @ qvec
        if own_brand_only:
            mask = np.array([d["own_brand"] for d in self.docs])
            s = np.where(mask, s, -1)
        order = np.argsort(-s)[:top]
        return [(self.docs[i], float(s[i])) for i in order]


@functools.lru_cache(maxsize=2)
def local(include_index: bool = True) -> LocalCatalog:
    return LocalCatalog(include_index)
