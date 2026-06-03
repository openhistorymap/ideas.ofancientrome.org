"""Build the vendored node set (the spine) for ideas.ofancientrome.org.

Unlike the sibling rulers site — whose spine is a hand-mirrored roster — this
site's spine is **discovered from Wikidata**. Two registers:

  - MINDS  : the great thinkers, scientists, engineers, jurists and writers of
             Rome. Humans (P31=Q5) whose citizenship (P27) is an ancient-Roman
             polity and whose occupation (P106) is one we care about, ranked by
             notability (Wikidata sitelink count) and capped at MIND_LIMIT.
  - INNOVATIONS : the inventions, ideas and institutions of Rome. Things whose
             country of origin (P495) is an ancient-Roman polity (this yields
             works, ideas and institutions well, but is thin on engineering),
             UNIONed with a curated set of technology/engineering ANCHORS —
             canonical Roman inventions, given as en.wikipedia titles and
             resolved to QIDs. The anchors are the one editorial layer: SPARQL
             drives breadth, the anchors guarantee the engineering canon that
             Wikidata's P495 misses (the arch's vault, the aqueduct, the road).

Output: harvester/data/seed.json — one record per node:
  { id, kind, qid, name, sitelinks, source, domain? }

This script is reproducible documentation of how seed.json was produced. The
harvester (`python -m harvester`) only reads seed.json; re-run this when you
want to refresh *which* nodes exist (the Harvest workflow runs it first).

Run:  python -m harvester.discover
Env:  IDEAS_MIND_LIMIT, IDEAS_INNOV_LIMIT override the caps.
"""

import json
import os
import re
import sys
from pathlib import Path

from . import wikidata as wd
from . import wikipedia as wp

DATA = Path(__file__).resolve().parent / "data"

MIND_LIMIT = int(os.environ.get("IDEAS_MIND_LIMIT", "150"))
INNOV_LIMIT = int(os.environ.get("IDEAS_INNOV_LIMIT", "140"))
# P495 sweeps in single museum artifacts; a notability floor (Wikidata sitelink
# count) keeps the ideas and drops the catalogue objects.
INNOV_MIN_SITELINKS = int(os.environ.get("IDEAS_INNOV_MIN_SITELINKS", "7"))

# Occupations that make someone a "mind" of Rome (a thinker or maker, not a
# mere office-holder). Ranked notability does the rest.
MIND_OCCUPATIONS = [
    "Q4964182",   # philosopher
    "Q81096",     # engineer
    "Q39631",     # physician
    "Q185351",    # jurist
    "Q205375",    # inventor
    "Q170790",    # mathematician
    "Q42973",     # architect
    "Q11063",     # astronomer
    "Q18805",     # naturalist
    "Q201788",    # historian
    "Q66556",     # polymath
    "Q901",       # scientist
    "Q36180",     # writer
    "Q49757",     # poet
    "Q3621491",   # rhetorician
    "Q15980158",  # geographer (ancient)
]

# P31 classes we never want among the innovations (P495 sweeps in foods, animal
# breeds and taxa originating "in Rome" — not what this gallery is about).
INNOV_TYPE_EXCLUDE = [
    "Q2095",       # food
    "Q746549",     # dish
    "Q39367",      # dog breed
    "Q16521",      # taxon
    "Q55983715",   # group of organisms known by one common name
    "Q502895",     # common name
]

# Curated technology / institution anchors: en.wikipedia titles + a domain.
# These are resolved to QIDs and merged with the SPARQL innovations (dedup by
# QID; the anchor's domain wins). Domains: engineering | military | law |
# science | daily | letters.
TECH_ANCHORS = [
    # Engineering & construction
    ("Roman aqueduct", "engineering"),
    ("Roman roads", "engineering"),
    ("Roman concrete", "engineering"),
    ("Roman bridge", "engineering"),
    ("Hypocaust", "engineering"),
    ("Cloaca Maxima", "engineering"),
    ("Segmental arch", "engineering"),
    ("Groma (surveying)", "engineering"),
    ("Treadwheel crane", "engineering"),
    ("Insula (building)", "engineering"),
    ("Thermae", "engineering"),
    ("Roman amphitheatre", "engineering"),
    ("Glassblowing", "engineering"),
    ("Pantheon, Rome", "engineering"),
    # Law & government
    ("Twelve Tables", "law"),
    ("Corpus Juris Civilis", "law"),
    ("Roman law", "law"),
    ("Roman citizenship", "law"),
    ("Roman census", "law"),
    ("Roman Senate", "law"),
    ("Cursus honorum", "law"),
    # Daily life, knowledge & communication
    ("Codex", "daily"),
    ("Roman calendar", "daily"),
    ("Julian calendar", "daily"),
    ("Roman numerals", "daily"),
    ("Cursus publicus", "daily"),
    ("Acta Diurna", "daily"),
    ("Latin alphabet", "daily"),
    # Science & medicine
    ("Medicine in ancient Rome", "science"),
    # Military
    ("Pilum", "military"),
    ("Gladius", "military"),
    ("Lorica segmentata", "military"),
    ("Testudo formation", "military"),
    ("Ballista", "military"),
    ("Onager (weapon)", "military"),
    ("Scorpio (weapon)", "military"),
    ("Roman military engineering", "military"),
]


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-") or "item"


def _minds_query():
    occ = " ".join(f"wd:{q}" for q in MIND_OCCUPATIONS)
    cit = " ".join(f"wd:{q}" for q in wd.ROMAN_POLITIES)
    return f"""SELECT DISTINCT ?p ?pLabel ?sitelinks WHERE {{
  ?p wdt:P31 wd:Q5 ;
     wdt:P27 ?cit ;
     wdt:P106 ?occ ;
     wikibase:sitelinks ?sitelinks .
  VALUES ?cit {{ {cit} }}
  VALUES ?occ {{ {occ} }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
}}
ORDER BY DESC(?sitelinks)
LIMIT {MIND_LIMIT}"""


def _innovations_query():
    """Things whose country of origin is a Roman polity, restricted to entries
    that (a) have an English Wikipedia article and (b) clear a notability floor.
    Both filters matter: P495 otherwise sweeps in single museum artifacts
    (oil lamps, frescoes, inscriptions, individual coins) that are objects from
    Rome, not ideas of Rome."""
    origin = " ".join(f"wd:{q}" for q in wd.ROMAN_POLITIES)
    bad = " ".join(f"wd:{q}" for q in INNOV_TYPE_EXCLUDE)
    return f"""SELECT DISTINCT ?item ?itemLabel ?sitelinks WHERE {{
  VALUES ?origin {{ {origin} }}
  ?item wdt:P495 ?origin ;
        wikibase:sitelinks ?sitelinks .
  ?article schema:about ?item ;
           schema:isPartOf <https://en.wikipedia.org/> .
  FILTER(?sitelinks >= {INNOV_MIN_SITELINKS})
  FILTER NOT EXISTS {{ ?item wdt:P31 ?bad . VALUES ?bad {{ {bad} }} }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
}}
ORDER BY DESC(?sitelinks)
LIMIT {INNOV_LIMIT}"""


def discover_minds():
    rows = wd.rows(wd.query(_minds_query()))
    out = []
    for r in rows:
        qid = r.get("p")
        if not qid:
            continue
        out.append({
            "kind": "mind",
            "qid": qid,
            "name": r.get("pLabel") or qid,
            "sitelinks": int(r.get("sitelinks") or 0),
            "source": "sparql-minds",
        })
    return out


def discover_innovations():
    rows = wd.rows(wd.query(_innovations_query()))
    out = {}
    for r in rows:
        qid = r.get("item")
        if not qid:
            continue
        out[qid] = {
            "kind": "innovation",
            "qid": qid,
            "name": r.get("itemLabel") or qid,
            "sitelinks": int(r.get("sitelinks") or 0),
            "source": "sparql-origin",
            "domain": None,
        }

    # Resolve curated anchors (title -> QID) and merge.
    titles = [t for t, _ in TECH_ANCHORS]
    resolved = wp.resolve(titles)
    anchor_domain = {t: d for t, d in TECH_ANCHORS}
    missing = []
    for t in titles:
        info = resolved.get(t, {})
        qid = info.get("qid")
        if not qid or info.get("missing"):
            missing.append(t)
            continue
        dom = anchor_domain[t]
        if qid in out:
            out[qid]["domain"] = dom              # promote the curated domain
            out[qid]["source"] = "sparql+anchor"
        else:
            out[qid] = {
                "kind": "innovation",
                "qid": qid,
                "name": info.get("title") or t,
                "sitelinks": 0,
                "source": "anchor",
                "domain": dom,
            }
    if missing:
        print(f"  !! {len(missing)} anchors did not resolve: {missing}", file=sys.stderr)
    return list(out.values())


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    print("ideas.ofancientrome.org discovery", flush=True)

    print("  querying minds…", flush=True)
    minds = discover_minds()
    print(f"  -> {len(minds)} minds", flush=True)

    print("  querying innovations (P495 + anchors)…", flush=True)
    innovations = discover_innovations()
    print(f"  -> {len(innovations)} innovations", flush=True)

    nodes = minds + innovations

    # Stable, unique slug ids. Rank (order) within each kind by notability, so
    # the gallery can show the best-attested first inside a group.
    minds.sort(key=lambda n: -n["sitelinks"])
    innovations.sort(key=lambda n: -n["sitelinks"])
    seen = {}
    for group in (minds, innovations):
        for i, n in enumerate(group, 1):
            base = _slug(n["name"])
            slug = base
            k = seen.get(base, 0)
            if k:
                slug = f"{base}-{k + 1}"
            seen[base] = k + 1
            n["id"] = slug
            n["order"] = i

    nodes = minds + innovations
    (DATA / "seed.json").write_text(
        json.dumps(nodes, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"\nwrote seed.json: {len(nodes)} nodes "
          f"({len(minds)} minds, {len(innovations)} innovations)", flush=True)
    print("top minds:       " + ", ".join(n["name"] for n in minds[:8]), flush=True)
    print("top innovations: " + ", ".join(n["name"] for n in innovations[:8]), flush=True)


if __name__ == "__main__":
    main()
