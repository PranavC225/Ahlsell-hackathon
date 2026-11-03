"""R2: local ETIM index.

  python -m etim.index            listing + embeddings (fast, ~6 listing calls), then class details
  python -m etim.index --details  only (re)fetch class details with features (slow, resumable)

bSDD rate-limits hard (429 after a few dozen quick calls), so the build is two-phase:
1. the paged class listing (ETIM 10.0: 5,799 classes; ETIM Modelling Classes 2025: 586) gives code,
   name, parent and description, which is all the embedding needs -> index usable at once;
2. full class details (synonyms, IFC links, features) are fetched slowly (2 in flight, backoff,
   Retry-After honoured) and cached; reruns resume. Until a class is fetched, the matcher fetches its
   details lazily when it becomes a candidate (also cached), so the index works offline once warmed.
"""
from __future__ import annotations

import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from etim import config
from etim.client import BsddClient, EtimClass

CLASSES = config.INDEX_DIR / "classes.jsonl"
EMB = config.INDEX_DIR / "class_emb.npy"


def embed_text(c: EtimClass) -> str:
    syn = ", ".join(s for s in c.synonyms if s and s != c.name)
    return " | ".join(x for x in [c.name, syn, c.parent or "", c.description] if x)


def listing_classes(cl: BsddClient) -> list[EtimClass]:
    out = []
    for dic in config.DICTIONARIES:
        rows = cl.list_classes(dic)
        names = {r["code"]: r["name"] for r in rows}
        for r in rows:
            if r.get("classType", "Class") != "Class" or r["code"].startswith(("EG", "MG")):
                continue
            out.append(EtimClass(code=r["code"], name=r["name"], uri=r["uri"], dictionary=dic,
                                 description=r.get("descriptionPart") or "", parent_code=r.get("parentClassCode"),
                                 parent=names.get(r.get("parentClassCode"))))
        print(dic, sum(1 for c in out if c.dictionary == dic), "classes", flush=True)
    return out


def merge_details(cl: BsddClient, base: list[EtimClass]) -> tuple[list[EtimClass], int]:
    out, n = [], 0
    for c in base:
        d = cl.cached_class(c.uri)
        if d:
            d.dictionary = d.dictionary or c.dictionary
            d.parent = d.parent or c.parent
            d.description = d.description or c.description
            out.append(d)
            n += 1
        else:
            out.append(c)
    return out, n


def write(classes: list[EtimClass], embed_too: bool = True):
    config.INDEX_DIR.mkdir(parents=True, exist_ok=True)
    with open(CLASSES, "w", encoding="utf-8") as f:
        for c in classes:
            f.write(json.dumps(c.to_json(), ensure_ascii=False) + "\n")
    if embed_too:
        from glassmap.llm import embed
        E = embed(config.EMBED_MODEL, [embed_text(c) for c in classes])
        np.save(EMB, E.astype(np.float16))


def fetch_details(cl: BsddClient, classes: list[EtimClass], workers: int = 2, pause: float = 0.25):
    todo = [c for c in classes if cl.cached_class(c.uri) is None]
    print("details to fetch:", len(todo), flush=True)
    done, lock = [0], threading.Lock()

    def one(c):
        try:
            cl.get_class(c.uri, retries=8)
        except Exception as e:  # noqa: BLE001
            print("FAIL", c.code, str(e)[:80], flush=True)
        time.sleep(pause)
        with lock:
            done[0] += 1
            if done[0] % 250 == 0:
                print(" ", done[0], flush=True)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, todo))


def build(details: bool = True, details_only: bool = False):
    cl = BsddClient()
    base = listing_classes(cl)
    if not details_only:
        merged, n = merge_details(cl, base)
        write(merged)
        print("index written:", len(merged), "classes,", n, "with details", flush=True)
    if details or details_only:
        fetch_details(cl, base)
        merged, n = merge_details(cl, base)
        write(merged)
        print("index rewritten:", len(merged), "classes,", n, "with details", flush=True)


class EtimIndex:
    def __init__(self):
        self.classes = [EtimClass.from_json(json.loads(l)) for l in open(CLASSES, encoding="utf-8")]
        self.E = np.load(EMB).astype(np.float32)
        self.by_code = {c.code: i for i, c in enumerate(self.classes)}
        self._cl = None

    def __len__(self):
        return len(self.classes)

    def nearest(self, qvec: np.ndarray, k: int = 20) -> list[tuple[int, float]]:
        s = self.E @ qvec
        order = np.argsort(-s)[:k]
        return [(int(i), float(s[i])) for i in order]

    def full(self, i: int) -> EtimClass:
        """Class with features from the local cache only (no network on the hot path). If the detail
        pass has not reached this class yet, it has no features and every attribute is `unknown`."""
        c = self.classes[i]
        if c.features or c.synonyms:
            return c
        if self._cl is None:
            self._cl = BsddClient(offline=True)
        d = self._cl.cached_class(c.uri)
        if d:
            d.parent = d.parent or c.parent
            d.dictionary = d.dictionary or c.dictionary
            self.classes[i] = d
            return d
        return c


if __name__ == "__main__":
    build(details="--no-details" not in sys.argv, details_only="--details" in sys.argv)
