"""Rooms for the Review tab: which room needs what, how many, and where the room is on the plan.

Health centre (project 4) only, for now: its room description lists the fittings per room under
"Ö" (övrigt), often with a count ("Kroklist, 3 krokar, KL2, 2 st"), and its floor plans carry the
room numbers as text with positions.

Rules (team decisions, 2026-11-03):
- A stated count ("2 st") is used as is. No count: 1 per room, marked `assumed`.
- Items marked "(Vb)" are supplied by the client's own operations (verksamhet), shown but flagged.
- An item is linked to a tender line (and so to the suggested article) only on an explicit cue:
  a KL code, a hook count that names a KL type, or the item noun of a P4 gold line.

  python -m glassmap.rooms        # prints a summary
"""
from __future__ import annotations

import re
import subprocess
from collections import defaultdict
from pathlib import Path

from glassmap.config import ROOT

P4 = ROOT / "project-4-health-centre"
ROOM_RE = re.compile(r"^([A-Z]\d-\d{3}|[A-Z]\d{3}[a-z]?)\s+(\S.*?)\s*$")   # A1-020 Undersökning, D004a Entré
FLOOR_RE = re.compile(r"^Plan\s+\d+,\s*våning\s+(\d+)", re.I)
SECTION_RE = re.compile(r"^([GSVTÖ])(\s+|$)(.*)$")
QTY_RE = re.compile(r",?\s*(\d+)\s*st\b\.?", re.I)
KL_RE = re.compile(r"\bKL\s?([1-5])\b", re.I)
HOOKS_RE = re.compile(r"(\d+)\s*krokar", re.I)
KL_BY_HOOKS = {2: 1, 3: 2, 4: 3, 6: 4, 12: 5}      # room description p.10: KL1 2 hooks ... KL5 12 hooks
TYPE_LINES = [                                     # (pattern, gold line id)
    (re.compile(r"gardinskena", re.I), "p4-gardinskena"),
    (re.compile(r"väggfäste\s+för\s+handdesinfektion", re.I), "p4-vaggfaste-handdesinfektion"),
    (re.compile(r"skrivtavla", re.I), "p4-skrivtavla"),
    (re.compile(r"^spegel\b", re.I), "p4-spegel-omkladning"),
]


def _layout(pdf: Path) -> str:
    return subprocess.run(["pdftotext", "-layout", str(pdf), "-"], check=True, capture_output=True, text=True).stdout


def parse_room_description(pdf: Path = P4 / "rumsbeskrivning.pdf") -> list[dict]:
    text = _layout(pdf)
    rooms: list[dict] = []
    cur, section, floor, in_header = None, None, None, False
    page = 1
    for raw in text.split("\n"):
        page += raw.count("\f")
        line = raw.replace("\f", "")
        if "Dokumentnamn:" in line:          # page footer/header block until the column header row
            in_header = True
            continue
        if in_header:
            if line.startswith("Del "):
                in_header = False
            continue
        m = FLOOR_RE.match(line.strip())
        if m:
            floor = int(m.group(1))
            continue
        m = ROOM_RE.match(line)
        if m:
            cur = {"code": m.group(1), "name": m.group(2), "floor": floor, "page": page, "items_raw": []}
            rooms.append(cur)
            section = None
            continue
        if cur is None:
            continue
        m = SECTION_RE.match(line)
        if m and line[:1] in "GSVTÖ":
            section = m.group(1)
            rest = m.group(3).strip()
            if section == "Ö" and rest and rest != "-":
                cur["items_raw"].append(rest)
            continue
        if line[:1] not in (" ", "\t", ""):     # a sub-heading such as "Rivning, demontering"
            section = None
            continue
        if section == "Ö":
            t = line.strip()
            if not t or t == "-":
                continue
            prev = cur["items_raw"][-1] if cur["items_raw"] else ""
            if prev and (t[0].islower() or t[0] in "-(," or prev.rstrip().endswith((":", ","))):
                cur["items_raw"][-1] += " " + t            # wrapped line
            else:
                cur["items_raw"].append(t)
    for r in rooms:
        r["items"] = [item(t) for t in r.pop("items_raw")]
    return rooms


def item(text: str) -> dict:
    t = re.sub(r"\s{2,}.*$", "", text).strip()     # drop right-hand columns (AMA code, colour) if any
    m = QTY_RE.search(t)
    qty, assumed = (int(m.group(1)), False) if m else (1, True)
    line_id = None
    k = KL_RE.search(t)
    if k:
        line_id = f"p4-kl{k.group(1)}"
    elif re.search(r"kroklist", t, re.I) and HOOKS_RE.search(t):
        n = int(HOOKS_RE.search(t).group(1))
        if n in KL_BY_HOOKS:
            line_id = f"p4-kl{KL_BY_HOOKS[n]}"
    else:
        for rx, lid in TYPE_LINES:
            if rx.search(t):
                line_id = lid
                break
    return {"text": t, "qty": qty, "assumed": assumed, "by_client": "(vb)" in t.lower(), "line_id": line_id}


def locate_rooms(codes: set[str]) -> dict[str, list[dict]]:
    """Room number positions on the floor plans (A-40-1-*): page size and the label's bbox."""
    out: dict[str, list[dict]] = defaultdict(list)
    for pdf in sorted((P4 / "drawings").glob("A-40-1-*.pdf")):
        xml = subprocess.run(["pdftotext", "-bbox", str(pdf), "-"], check=True, capture_output=True, text=True).stdout
        page_no, pw, ph = 0, None, None
        for line in xml.split("\n"):
            pm = re.search(r'<page width="([\d.]+)" height="([\d.]+)"', line)
            if pm:
                page_no += 1
                pw, ph = float(pm.group(1)), float(pm.group(2))
                continue
            wm = re.search(r'xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]+)</word>', line)
            if wm and wm.group(5).strip(".,") in codes:
                x0, y0, x1, y1 = map(float, wm.groups()[:4])
                out[wm.group(5).strip(".,")].append({"drawing": str(pdf.relative_to(ROOT)), "page": page_no,
                                         "x": (x0 + x1) / 2 / pw, "y": (y0 + y1) / 2 / ph})
    return out


def build() -> dict:
    rooms = parse_room_description()
    where = locate_rooms({r["code"] for r in rooms})
    for r in rooms:
        r["plans"] = where.get(r["code"], [])
    return {"p4": rooms}


if __name__ == "__main__":
    rooms = build()["p4"]
    with_items = [r for r in rooms if r["items"]]
    print(len(rooms), "rooms;", len(with_items), "with items;", sum(1 for r in rooms if r["plans"]), "located on a plan")
    tot = defaultdict(int)
    for r in rooms:
        for it in r["items"]:
            if it["line_id"]:
                tot[it["line_id"]] += it["qty"]
    print(dict(tot))
    for r in with_items[:12]:
        print(r["code"], r["name"], "| p", r["page"], "| plans", [(p["drawing"].split("/")[-1], round(p["x"], 2), round(p["y"], 2)) for p in r["plans"]])
        for it in r["items"]:
            print("    ", it["qty"], "assumed" if it["assumed"] else "", "Vb" if it["by_client"] else "", it["line_id"] or "", "|", it["text"])
