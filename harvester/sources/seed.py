"""The spine: load the discovered node set (seed.json).

This is not an enricher — it is the canonical list every enricher decorates.
The orchestrator calls `load()` first; the result is the ordered set of nodes
(innovations + minds) as discover.py found them on Wikidata. See
../discover.py for how seed.json is produced.
"""

import json
from pathlib import Path

SEED_PATH = Path(__file__).resolve().parent.parent / "data" / "seed.json"


def load():
    raw = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    nodes = []
    for e in raw:
        n = dict(e)
        n["sources"] = {}
        nodes.append(n)
    return nodes
