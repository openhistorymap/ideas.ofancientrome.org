"""Wikidata enricher.

Pulls each node's entity (one batched `wbgetentities` pass over all QIDs) and
fills structured facts, branching on kind:

  MINDS       birth/death years (or floruit), occupations + a derived primary
              field, lead image, notable works (P800), field of work, birth/
              death place, and the canonical en.wikipedia title used by the
              Wikipedia stage.
  INNOVATIONS inception (P571) / time of invention (P575) year, inventor(s)
              (P61 -> persons), country of origin label, instance/subclass types
              (for domain classification), lead image, and the en.wikipedia
              title.

Referenced QIDs (inventors, fields, places, origins, occupations, works) are
resolved to English labels in one extra batched pass. Everything is
best-effort: an unmatched node keeps its seed fields. A hard failure of the
whole stage is caught by the orchestrator and recorded as `stale`.
"""

from .. import wikidata as wd
from .base import Enricher

# occupation QID -> field bucket, in priority order (first match wins, so a
# polymath who is also an engineer reads as "Engineering").
FIELD_BY_OCCUPATION = [
    ("Q81096", "engineering"),    # engineer
    ("Q42973", "engineering"),    # architect
    ("Q205375", "engineering"),   # inventor
    ("Q39631", "medicine"),       # physician
    ("Q170790", "mathematics"),   # mathematician
    ("Q11063", "mathematics"),    # astronomer
    ("Q15980158", "mathematics"), # geographer
    ("Q18805", "natural"),        # naturalist
    ("Q901", "natural"),          # scientist
    ("Q185351", "law"),           # jurist
    ("Q4964182", "philosophy"),   # philosopher
    ("Q201788", "history"),       # historian
    ("Q3621491", "letters"),      # rhetorician
    ("Q36180", "letters"),        # writer
    ("Q49757", "letters"),        # poet
    ("Q66556", "natural"),        # polymath (fallback)
]


def _primary_field(occ_qids):
    occ = set(occ_qids or [])
    for qid, field in FIELD_BY_OCCUPATION:
        if qid in occ:
            return field
    return None


def run(nodes, ctx):
    qids = [n["qid"] for n in nodes if n.get("qid")]
    ents = wd.entities(qids)
    qid_to_id = {n["qid"]: n["id"] for n in nodes if n.get("qid")}

    refs = set()
    matched = 0
    for n in nodes:
        e = ents.get(n.get("qid"))
        if not e or "missing" in e:
            n["sources"]["wikidata"] = "no-match"
            continue
        matched += 1
        # Canonical identity (overrides the SPARQL label, which can be a
        # non-English fallback like "arma de ponce" for the gladius).
        n["wd_label"] = wd.label(e)
        n["wd_description"] = wd.description(e)
        n["wikidata_url"] = f"https://www.wikidata.org/wiki/{n['qid']}" if n.get("qid") else None
        n["wp"] = wd.enwiki_title(e)
        if n.get("wd_label"):
            n["name"] = n["wd_label"]
        n["image"] = wd.image_url(e)
        n["sitelinks"] = wd.sitelink_count(e) or n.get("sitelinks")

        if n["kind"] == "mind":
            n["birth_year"] = wd.year_of(e, wd.P_BIRTH)
            n["death_year"] = wd.year_of(e, wd.P_DEATH)
            n["floruit"] = wd.years_of(e, wd.P_FLORUIT)
            n["occupation_qids"] = wd.all_qids(e, wd.P_OCCUPATION)
            n["field"] = _primary_field(n["occupation_qids"])
            n["field_of_work_qids"] = wd.all_qids(e, wd.P_FIELD_OF_WORK)
            n["notable_work_qids"] = wd.all_qids(e, wd.P_NOTABLE_WORK)
            n["birthplace_qid"] = wd.first_qid(e, wd.P_BIRTHPLACE)
            n["deathplace_qid"] = wd.first_qid(e, wd.P_DEATHPLACE)
            refs.update(n["occupation_qids"])
            refs.update(n["field_of_work_qids"])
            refs.update(n["notable_work_qids"])
            refs.update(q for q in (n["birthplace_qid"], n["deathplace_qid"]) if q)
        else:  # innovation
            yrs = wd.years_of(e, wd.P_INCEPTION) or wd.years_of(e, wd.P_DISCOVERY_TIME)
            n["inception_year"] = yrs[0] if yrs else None
            n["inventor_qids"] = wd.all_qids(e, wd.P_INVENTOR)
            n["origin_qid"] = wd.first_qid(e, wd.P_ORIGIN)
            n["field_of_work_qids"] = wd.all_qids(e, wd.P_FIELD_OF_WORK)
            n["type_qids"] = wd.types(e)
            refs.update(n["inventor_qids"])
            refs.update(n["field_of_work_qids"])
            refs.update(q for q in (n["origin_qid"],) if q)
            refs.update(n["type_qids"])
        n["sources"]["wikidata"] = "ok"

    # Resolve referenced QIDs -> labels in one more batched pass.
    refents = wd.entities(sorted(q for q in refs if q))
    labels = {q: wd.label(e) for q, e in refents.items() if "missing" not in e}

    def lbl(q):
        return labels.get(q) if q else None

    for n in nodes:
        if n["sources"].get("wikidata") != "ok":
            continue
        n["field_of_work"] = [lbl(q) for q in (n.get("field_of_work_qids") or []) if lbl(q)]
        if n["kind"] == "mind":
            n["occupations"] = [lbl(q) for q in (n.get("occupation_qids") or []) if lbl(q)]
            n["notable_works"] = [lbl(q) for q in (n.get("notable_work_qids") or []) if lbl(q)]
            n["birthplace"] = lbl(n.get("birthplace_qid"))
            n["deathplace"] = lbl(n.get("deathplace_qid"))
        else:
            n["inventors"] = [lbl(q) for q in (n.get("inventor_qids") or []) if lbl(q)]
            n["origin"] = lbl(n.get("origin_qid"))
            n["types"] = [lbl(q) for q in (n.get("type_qids") or []) if lbl(q)]

    ctx["qid_to_id"] = qid_to_id
    ctx["entities"] = ents
    return {
        "status": "ok",
        "matched": matched,
        "total": len(nodes),
        "no_match": [n["id"] for n in nodes if n["sources"].get("wikidata") == "no-match"],
        "referenced_labels": len(labels),
    }


SOURCE = Enricher(name="wikidata", title="Wikidata · structured facts", run=run)
