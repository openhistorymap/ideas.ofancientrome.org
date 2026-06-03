"""Cross-linking + classification pass (runs last).

By now Wikidata has resolved every node's QIDs and Wikipedia has filled the
prose. This pass turns the loose graph into the linked one the frontend reads:

  - INNOVATION -> its maker(s): `inventor_qids` are matched to our own minds,
    giving `inventor_ids` (clickable in the panel).
  - MIND -> what they made: the reverse of the above (`invented_ids`) plus
    `notable_work_qids` matched to our own innovations (`work_ids`).
  - Each innovation gets a `domain` (anchors carry a curated one; the rest are
    classified from their Wikidata types + label/description keywords).
  - Each node gets a `period` (kingdom/republic/empire) from its best year, so
    the timeline and the period filters work for both registers.

Pure derivation over already-fetched data — no network — but kept as an
isolated enricher so a classification bug can go `stale` without losing facts.
"""

import re

from .base import Enricher

# 27 BC: Octavian becomes Augustus — the Republic gives way to the Principate.
REPUBLIC_START = -509
EMPIRE_START = -27

# Years outside this window are spurious for a Roman idea (a modern P571 date on
# the article's subject, a mis-stamped artifact). We ignore them for placement.
WINDOW_MIN = -900
WINDOW_MAX = 540


def _in_window(y):
    return y is not None and WINDOW_MIN <= y <= WINDOW_MAX

# Wikidata type QIDs -> domain (high-precision; checked before keywords).
TYPE_DOMAIN = {
    "Q7725634": "letters",     # literary work
    "Q47461344": "letters",    # written work
    "Q5185279": "letters",     # poem
    "Q482": "letters",         # poetry
    "Q571": "letters",         # book
    "Q25379": "letters",       # play (drama)
    "Q1166770": "letters",     # treatise
    "Q49447": "letters",       # religious movement / web of ideas
    "Q2198855": "letters",     # cultural movement
    "Q34178": "letters",       # theology
    "Q728": "military",        # weapon
    "Q12791": "military",      # sword
    "Q207318": "military",     # ranged weapon (siege)
    "Q7748": "law",            # law
    "Q3673001": "law",         # legal code
    "Q49371": "law",           # constitution
    "Q41176": "engineering",   # building
    "Q811979": "engineering",  # architectural structure
    "Q12280": "engineering",   # bridge
    "Q474": "engineering",     # aqueduct
    "Q174782": "engineering",  # square / public space
    "Q1248784": "engineering", # construction
    "Q11629": "science",       # field of science (rare)
}

DOMAIN_KEYWORDS = [
    ("military", ["weapon", "sword", "armour", "armor", "legion", "siege",
                  "javelin", "spear", "shield", "military", "warfare", "tactic",
                  "catapult", "ballista", "dagger", "helmet"]),
    ("law", ["law", "legal", "code of", "edict", "statute", "constitution",
             "senate", "magistrate", "citizenship", "census", "tribune",
             "jurisprudence", "decree", "office", "consul"]),
    ("engineering", ["aqueduct", "road", "bridge", "concrete", "arch", "dome",
                     "building", "structure", "architecture", "amphitheatre",
                     "amphitheater", "bath", "crane", "mill", "sewer", "vault",
                     "temple", "engineering", "construction", "heating",
                     "surveying", "glass", "insula", "pavement", "cement"]),
    ("science", ["medicine", "medical", "surgery", "surgical", "astronomy",
                 "astronomical", "mathemat", "anatomy", "geography", "calendar",
                 "geometry", "physician", "pharmac", "scientific"]),
    ("daily", ["calendar", "book", "codex", "numeral", "alphabet", "postal",
               "newspaper", "game", "cuisine", "clothing", "currency", "coin",
               "writing", "shorthand", "tablet"]),
    ("letters", ["poem", "poetry", "epic", "treatise", "philosoph", "rhetoric",
                 "oration", "history", "letter", "essay", "novel", "play",
                 "tragedy", "comedy", "satire", "gospel", "epistle", "doctrine",
                 "theology", "religion", "myth", "movement", "school of",
                 "elegy", "fable", "biography", "encyclopedia", "literature"]),
]


def _period(year):
    if year is None:
        return None
    if year < REPUBLIC_START:
        return "kingdom"
    if year < EMPIRE_START:
        return "republic"
    return "empire"


def _mind_year(n):
    if n.get("birth_year") is not None:
        return n["birth_year"]
    if n.get("death_year") is not None:
        return n["death_year"]
    fl = n.get("floruit") or []
    return fl[0] if fl else None


def _classify_domain(n):
    if n.get("domain"):
        return n["domain"]
    for q in (n.get("type_qids") or []):
        if q in TYPE_DOMAIN:
            return TYPE_DOMAIN[q]
    hay = " ".join([
        (n.get("name") or ""),
        (n.get("wp_description") or n.get("wd_description") or ""),
        " ".join(n.get("types") or []),
    ]).lower()
    # Word-boundary prefix match: \barch hits "arch/arches" but not "monarchy",
    # \bphilosoph hits "philosophy/philosopher". Substring matching mis-files.
    for domain, words in DOMAIN_KEYWORDS:
        if any(re.search(r"\b" + re.escape(w), hay) for w in words):
            return domain
    return "letters"   # most undated P495 origin-items are works or ideas


def run(nodes, ctx):
    minds = [n for n in nodes if n["kind"] == "mind"]
    innovations = [n for n in nodes if n["kind"] == "innovation"]
    qid_to_mind = {n["qid"]: n for n in minds if n.get("qid")}
    qid_to_innov = {n["qid"]: n for n in innovations if n.get("qid")}

    # Link a mind to an innovation if EITHER the innovation names the mind as its
    # inventor (P61) OR the mind names the innovation as a notable work (P800).
    # `innovation.inventor_ids` and `mind.invented_ids` are the two directions of
    # the same edge — the panel walks either way.
    for m in minds:
        m["invented_ids"] = []
    for inv in innovations:
        inv["inventor_ids"] = []

    def _link(mind, inv):
        if inv["id"] not in mind["invented_ids"]:
            mind["invented_ids"].append(inv["id"])
        if mind["id"] not in inv["inventor_ids"]:
            inv["inventor_ids"].append(mind["id"])

    for inv in innovations:
        for q in (inv.get("inventor_qids") or []):
            m = qid_to_mind.get(q)
            if m:
                _link(m, inv)
    for m in minds:
        for q in (m.get("notable_work_qids") or []):
            inv = qid_to_innov.get(q)
            if inv:
                _link(m, inv)

    domains = {}
    for inv in innovations:
        inv["domain"] = _classify_domain(inv)
        domains[inv["domain"]] = domains.get(inv["domain"], 0) + 1
        y = inv.get("inception_year")
        inv["period"] = _period(y) if _in_window(y) else None

    for m in minds:
        y = _mind_year(m)
        m["period"] = _period(y) if _in_window(y) else None

    fields = {}
    for m in minds:
        fields[m.get("field") or "?"] = fields.get(m.get("field") or "?", 0) + 1

    return {
        "status": "ok",
        "linked_innovations": sum(1 for i in innovations if i.get("inventor_ids")),
        "linked_minds": sum(1 for m in minds if m.get("invented_ids")),
        "edges": sum(len(i.get("inventor_ids") or []) for i in innovations),
        "domains": domains,
        "mind_fields": fields,
    }


SOURCE = Enricher(name="links", title="Cross-link minds ↔ innovations + classify", run=run)
