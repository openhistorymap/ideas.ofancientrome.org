"""Orchestrator for ideas.ofancientrome.org.

Loads the spine (the nodes discover.py found on Wikidata, vendored to
seed.json), runs each enricher in `sources.REGISTRY` in isolation (a failing
enricher is marked `stale`; the spine and the other enrichers survive), derives
timeline years, then writes:

  - data/innovations.json       compact index of the innovations register
  - data/minds.json             compact index of the minds register
  - data/innovations/<id>.json  full per-innovation detail
  - data/minds/<id>.json        full per-mind detail
  - data/manifest.json          generated_at, totals, per-source status,
                                bounds, domain/field counts, and the handoff

Two registers (innovations + minds) share one Kingdom -> Republic -> Empire
timeline. The story ends at the fall of the West (476); after that it hands off
to the sibling ideas.ofthepast.org (mirroring rulers.ofancientrome.org).

Environment:
  IDEAS_DISABLE=wikipedia,links   skip these enrichers (comma-separated)
"""

import datetime
import json
import os
import sys
import time
import traceback
from pathlib import Path

from . import sources
from .sources import seed

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

# Placement years outside this window are spurious for a Roman idea (a modern
# rediscovery date on the article's subject, a mis-stamped artifact).
WINDOW_MIN = -900
WINDOW_MAX = 540

HANDOFF = {
    "year": 476,
    "site": "ideas.ofthepast.org",
    "url": "https://ideas.ofthepast.org",
    "label": "The ideas of the past",
    "note": "When Rome falls in 476, invention does not stop — the same system, "
            "carried forward through the ideas of the centuries that follow.",
}

# Fields promoted into the compact indexes. Everything else stays in detail.
INNOVATION_INDEX = [
    "id", "kind", "order", "name", "domain", "period",
    "wp_description", "thumbnail", "display_year", "inception_year",
    "inventor_ids",
]
MIND_INDEX = [
    "id", "kind", "order", "name", "field", "period",
    "wp_description", "thumbnail", "display_from", "display_to",
    "birth_year", "death_year", "chat_ready", "invented_ids",
]


def _disabled():
    raw = os.environ.get("IDEAS_DISABLE", "").strip()
    return {s.strip() for s in raw.split(",") if s.strip()}


def _pick(*vals):
    for v in vals:
        if v is not None:
            return v
    return None


def _clamp(y):
    return y if (y is not None and WINDOW_MIN <= y <= WINDOW_MAX) else None


def _derive_timeline(n):
    """A single placement year for an innovation; a (from, to) span for a mind.
    Out-of-window years are dropped so one bad date can't break the scale."""
    if n["kind"] == "mind":
        fl = n.get("floruit") or []
        n["display_from"] = _clamp(_pick(n.get("birth_year"), fl[0] if fl else None, n.get("death_year")))
        n["display_to"] = _clamp(_pick(n.get("death_year"), fl[-1] if fl else None, n.get("birth_year")))
    else:
        n["display_year"] = _clamp(n.get("inception_year"))


def _write_json(path, obj, pretty=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        if pretty:
            json.dump(obj, fh, ensure_ascii=False, indent=2)
        else:
            json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"))


def _sync_detail_dir(dirpath, ids, nodes):
    dirpath.mkdir(parents=True, exist_ok=True)
    keep = set(ids)
    for f in dirpath.glob("*.json"):
        if f.stem not in keep:
            f.unlink()
    for n in nodes:
        _write_json(dirpath / f"{n['id']}.json", n)


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    nodes = seed.load()
    n_minds = sum(1 for n in nodes if n["kind"] == "mind")
    n_innov = sum(1 for n in nodes if n["kind"] == "innovation")
    print(f"ideas.ofancientrome.org harvest · spine: {len(nodes)} nodes "
          f"({n_minds} minds, {n_innov} innovations)", flush=True)

    disabled = _disabled()
    enabled = [s for s in sources.REGISTRY if s.name not in disabled]
    ctx = {}
    source_status = {}
    started = datetime.datetime.now(datetime.timezone.utc)

    for src in enabled:
        print(f"\n[{src.name}] {src.title}", flush=True)
        t0 = time.monotonic()
        try:
            status = src.run(nodes, ctx)
        except Exception as e:
            elapsed = time.monotonic() - t0
            print(f"  !! failed after {elapsed:.1f}s: {e!r}", flush=True)
            traceback.print_exc()
            source_status[src.name] = {"status": "stale", "error": repr(e)}
            continue
        elapsed = time.monotonic() - t0
        status = {**status, "elapsed_seconds": round(elapsed, 1)}
        source_status[src.name] = status
        print(f"  -> {status}", flush=True)
        time.sleep(1)

    for src in sources.REGISTRY:
        if src.name not in source_status:
            source_status[src.name] = {"status": "disabled"}

    for n in nodes:
        _derive_timeline(n)

    # Drop innovations we cannot render (no extract and no description): these are
    # the obscure tail P495 leaves behind even after the discovery filters.
    dropped = [n["id"] for n in nodes
               if n["kind"] == "innovation" and not n.get("extract") and not n.get("wp_description")]
    if dropped:
        drop = set(dropped)
        nodes = [n for n in nodes if n["id"] not in drop]
        print(f"  dropped {len(dropped)} unrenderable innovations", flush=True)

    minds = sorted((n for n in nodes if n["kind"] == "mind"), key=lambda n: n.get("order", 0))
    innovations = sorted((n for n in nodes if n["kind"] == "innovation"), key=lambda n: n.get("order", 0))

    _sync_detail_dir(DATA_DIR / "minds", [n["id"] for n in minds], minds)
    _sync_detail_dir(DATA_DIR / "innovations", [n["id"] for n in innovations], innovations)

    _write_json(DATA_DIR / "minds.json", [{k: n.get(k) for k in MIND_INDEX} for n in minds])
    _write_json(DATA_DIR / "innovations.json", [{k: n.get(k) for k in INNOVATION_INDEX} for n in innovations])

    # timeline bounds from every dated node, ignoring out-of-window years
    years = []
    for n in minds:
        years += [n.get("display_from"), n.get("display_to")]
    for n in innovations:
        years.append(n.get("display_year"))
    years = [y for y in years if y is not None and WINDOW_MIN <= y <= WINDOW_MAX]
    bounds = {"min_year": min(years), "max_year": max(years)} if years else {}

    def _count(seq, key):
        c = {}
        for n in seq:
            c[n.get(key) or "unknown"] = c.get(n.get(key) or "unknown", 0) + 1
        return c

    finished = datetime.datetime.now(datetime.timezone.utc)
    manifest = {
        "generated_at": finished.isoformat(timespec="seconds"),
        "title": "Ideas of Ancient Rome",
        "totals": {
            "innovations": len(innovations),
            "minds": len(minds),
            "with_image": sum(1 for n in nodes if n.get("thumbnail") or n.get("image")),
            "with_extract": sum(1 for n in nodes if n.get("extract")),
            "chat_ready": sum(1 for n in minds if n.get("chat_ready")),
            "linked_pairs": sum(len(i.get("inventor_ids") or []) for i in innovations),
        },
        "domains": _count(innovations, "domain"),
        "fields": _count(minds, "field"),
        "periods": {
            "innovations": _count(innovations, "period"),
            "minds": _count(minds, "period"),
        },
        "bounds": bounds,
        "handoff": HANDOFF,
        "sources": source_status,
    }
    _write_json(DATA_DIR / "manifest.json", manifest, pretty=True)

    elapsed = (finished - started).total_seconds()
    print(f"\ndone in {elapsed:.0f}s. totals: {manifest['totals']}", flush=True)
    stale = [n for n, s in source_status.items() if s.get("status") == "stale"]
    if stale:
        print(f"  stale sources: {stale}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
