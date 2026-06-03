"""Enricher-plugin contract.

Shaped like the sibling rulers site: there is a single ordered **spine** — the
nodes discovered from Wikidata and vendored to `seed.json` — and each plugin
*enriches every node in place* from a different upstream (Wikidata facts,
Wikipedia biography, then a final cross-linking pass).

A plugin is an `Enricher`: `run(nodes, ctx)` walks the shared `nodes` list,
fills fields, and returns a status dict. Per-plugin failure is isolated by the
orchestrator: an exception in one enricher is caught and recorded as `stale` in
the manifest; the spine and every other enricher's output survive. Old
enrichers cannot break because of new ones.

A `node` is one dict with `kind` in {"innovation", "mind"}. Enrichers branch on
`kind` where the two differ (a mind has a biography and a lifespan; an
innovation has an inception and an inventor).

`ctx` is a plain dict the orchestrator threads through every enricher, for
sharing cheap derived state (e.g. the resolved entity map) between stages.
"""

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Enricher:
    name: str                                   # stable id: "wikidata", "wikipedia", "links"
    title: str                                  # human description (logs/manifest)
    run: Callable[[list, dict], dict]           # (nodes, ctx) -> status dict
