"""Catalog layer: the shared Azure AI Search index plus a local catalog (the union).

* `AzureSearch`: Entra bearer token (DefaultAzureCredential / az login), cached responses.
  The shared index `articles` holds only 41 documents and no vector field (S0).
* `LocalCatalog`: ARTIKELLISTA (7,831 articles from the school's packing protocol) union the
  index docs union Ahlsell's product exports in `data/catalog/products/` (every `*.jsonl` and
  `*.jsonl.gz` there: construction incl. hardware and fittings, and bathroom/kitchen plumbing;
  brand, E-nummer, RSK-nummer, ETIM features, measures and links; see its README). The exports
  are not in git: `az storage blob download-batch --account-name ahlhandout -s handout
  -d data/catalog --pattern 'products/*' --auth-mode login`. Keyword search = char n-gram TF-IDF (handles Swedish compounds such as
  TOALETTPAPPERSHÅLLARE vs "toapappershållare") plus exact token/number hits (article, E, RSK,
  GTIN, brand); semantic search = text-embedding-3-large over "name | description", computed
  once and cached.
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
OWN_BRANDS = {"a-collection", "basic"}
PRODUCTS_DIR = DATA / "catalog" / "products"
# Export file code -> what Ahlsell says it covers (products/README.md); anything else shows its file name.
PRODUCT_FILE_LABELS = {"c": "Construction: hardware and fittings, steel, timber, plasterboard, doors",
                       "c60": "Hardware and fittings (beslag och inredning)",
                       "p05": "Bathroom and kitchen plumbing (VVS)"}


def product_files() -> list:
    """Ahlsell export files present locally, oldest/smallest code first (later files win on duplicates)."""
    if not PRODUCTS_DIR.exists():
        return []
    return sorted([p for p in PRODUCTS_DIR.iterdir() if p.name.endswith((".jsonl", ".jsonl.gz"))], key=lambda p: p.name)


def product_file_code(path) -> str:
    """ahlsell-se-<code>-products-<date>.jsonl[.gz] -> <code>."""
    m = re.match(r"ahlsell-se-(.+?)-products-", path.name)
    return m.group(1) if m else path.name


def product_file_date(path) -> str:
    m = re.search(r"(\d{4}-\d{2}-\d{2})", path.name)
    return m.group(1) if m else ""


def is_own_brand(doc: dict) -> bool:
    if (doc.get("brand") or "").strip().lower() in OWN_BRANDS:
        return True
    return bool(OWN_BRAND_RE.search(f"{doc.get('name', '')} {doc.get('description', '')}"))


def load_products(files=None) -> list[dict]:
    """Ahlsell's own exports, every file in data/catalog/products/ (gzipped or not), one dict per article.
    Duplicates across files keep the last file's record; each record carries `_file` (the export code)."""
    import gzip
    by_no: dict[str, dict] = {}
    for path in (files if files is not None else product_files()):
        opener = gzip.open if path.name.endswith(".gz") else open
        code = product_file_code(path)
        with opener(path, "rt", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    rec["_file"] = code
                    by_no[rec["article_number"]] = rec
    return list(by_no.values())


def product_fields(p: dict) -> dict:
    """The slice of an export record we keep on a catalog doc (the rest stays in the JSONL)."""
    etim = p.get("etim") or {}
    return {"brand": (p.get("brand") or "").strip(), "e_number": p.get("e_number") or "", "rsk_number": p.get("rsk_number") or "",
            "gtin": p.get("gtin") or "", "category": p.get("category") or "", "dimensions": p.get("dimensions") or "",
            "product_url": p.get("product_url") or "", "image": (p.get("images") or [""])[0],
            "etim_features": etim.get("features") or [], "attributes": p.get("attributes") or [],
            "measures": p.get("measures") or {}, "pack_sizes": p.get("pack_sizes") or [],
            "industry_numbers": p.get("industry_numbers") or [], "unspsc": p.get("unspsc") or "",
            "export": p.get("_file", "")}


def doc_text(doc: dict) -> str:
    return f"{doc['name']} | {doc.get('description', '')}".strip(" |")


def search_text(doc: dict) -> str:
    """doc_text plus the export's brand and category, for keyword (TF-IDF) search only."""
    extra = " ".join(x for x in (doc.get("brand"), doc.get("category")) if x)
    return f"{doc_text(doc)} | {extra}".strip(" |") if extra else doc_text(doc)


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
        # Ahlsell's product export: enrich articles we already have (name/description unchanged, so
        # earlier runs stay comparable) and add the ones we did not.
        self.products = {p["article_number"]: p for p in load_products()}
        seen = {d["article_no"] for d in docs}
        for d in docs:
            p = self.products.get(d["article_no"])
            d["in_products"] = p is not None
            if p:
                d.update(product_fields(p))
        for no, p in self.products.items():
            if no in seen:
                continue
            desc = p.get("short_description") or ""
            if desc.strip().upper() == (p.get("name") or "").strip().upper():
                desc = p.get("dimensions") or ""
            docs.append({"article_no": no, "name": p["name"], "description": desc, "unit": p.get("unit", ""),
                         "source": "products", "in_products": True, **product_fields(p)})
        for i, d in enumerate(docs):
            d["idx"] = i
            d["own_brand"] = is_own_brand(d)
        self.docs = docs
        self.by_no: dict[str, list[int]] = {}
        self.tok_index: dict[str, set[int]] = {}
        for d in docs:
            self.by_no.setdefault(d["article_no"].upper(), []).append(d["idx"])
            extra = " ".join(str(d.get(k) or "") for k in ("brand", "e_number", "rsk_number", "gtin", "category"))
            extra += " " + " ".join(n.get("number", "") for n in d.get("industry_numbers") or [])
            for t in set(tokens(doc_text(d) + " " + extra)):
                self.tok_index.setdefault(t, set()).add(d["idx"])
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True, sublinear_tf=True)
        self.X = self.vec.fit_transform([search_text(d) for d in docs])
        self._emb = None

    def __len__(self):
        return len(self.docs)

    # exact lookups -----------------------------------------------------------------
    def get_by_article_no(self, no: str) -> list[dict]:
        return [self.docs[i] for i in self.by_no.get(no.upper(), [])]

    def get_by_number(self, no: str) -> list[dict]:
        """Article number first, then E-nummer, RSK-nummer, GTIN or another industry number."""
        hits = self.get_by_article_no(no)
        if hits:
            return hits
        key = no.strip().upper()
        return [d for d in self.token_hits(key) if key in {str(d.get(k) or "").upper() for k in ("e_number", "rsk_number", "gtin")}
                or key in {n.get("number", "").upper() for n in d.get("industry_numbers") or []}]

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
