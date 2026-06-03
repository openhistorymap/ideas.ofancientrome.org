"""Minimal Wikidata client for ideas.ofancientrome.org.

Sibling to rulers.ofancientrome.org's client, but here SPARQL is *central*: the
spine of this site is **discovered** from Wikidata (see discover.py), not loaded
from a vendored roster. So both ways in matter:

  - `query(sparql)`   — the WDQS SPARQL client (cloned from the OHM atlases and
    kept in sync). discover.py uses it to find the innovations and the minds.
  - `entities(qids)`  — batched `wbgetentities` (50 ids/call) returning full
    entity JSON (claims with qualifiers, sitelinks, labels). The enrichers use
    it to pull structured facts per node.

Claim helpers (`first_qid`, `all_qids`, `year_of`, `enwiki_title`, …) keep the
source modules free of Wikidata's nested snak structure.
"""

import time
import urllib.parse

import requests

WB_API = "https://www.wikidata.org/w/api.php"
SPARQL_ENDPOINT = "https://query.wikidata.org/sparql"
UA = "ideas.ofancientrome.org/1.0 (https://github.com/openhistorymap/ideas.ofancientrome.org; OpenHistoryMap)"

COMMONS_FILEPATH = "https://commons.wikimedia.org/wiki/Special:FilePath/"


# --- Property ids we care about ---------------------------------------------
P_INSTANCE_OF = "P31"
P_SUBCLASS_OF = "P279"
P_IMAGE = "P18"
P_BIRTH = "P569"
P_DEATH = "P570"
P_INCEPTION = "P571"          # when the thing came into being
P_DISCOVERY_TIME = "P575"     # time of discovery or invention
P_INVENTOR = "P61"            # discoverer or inventor (-> person)
P_ORIGIN = "P495"             # country of origin
P_OCCUPATION = "P106"         # (minds)
P_FIELD_OF_WORK = "P101"
P_NOTABLE_WORK = "P800"       # (minds -> works)
P_FOLLOWS = "P155"
P_FOLLOWED_BY = "P156"
P_PART_OF = "P361"
P_BIRTHPLACE = "P19"
P_DEATHPLACE = "P20"
P_FLORUIT = "P1317"           # active period (when birth/death unknown)
P_WORK_LOCATION = "P937"
P_COORDS = "P625"

Q_HUMAN = "Q5"

# Ancient-Roman polities, the "origin / citizenship" anchors for discovery.
ROMAN_POLITIES = [
    "Q1747689",   # Ancient Rome (the civilisation)
    "Q2277",      # Roman Empire
    "Q17167",     # Roman Republic
    "Q201038",    # Roman Kingdom
]


class WdqsTimeout(Exception):
    pass


def _get(url, params, attempts=4, http_timeout=120):
    last = None
    for i in range(attempts):
        try:
            r = requests.get(
                url,
                params=params,
                headers={"User-Agent": UA, "Accept": "application/json"},
                timeout=http_timeout,
            )
            if r.status_code in (429, 502, 503, 504):
                last = f"HTTP {r.status_code}"
                time.sleep(10 + 10 * i)
                continue
            r.raise_for_status()
            return r.json()
        except requests.RequestException as e:
            last = repr(e)
            time.sleep(5 + 5 * i)
    raise RuntimeError(f"wikidata request failed: {last}")


# --- wbgetentities ----------------------------------------------------------
def entities(qids, chunk=50):
    """Return {qid: entity_dict} for the given QIDs, batched."""
    out = {}
    ids = [q for q in dict.fromkeys(qids) if q]
    for i in range(0, len(ids), chunk):
        batch = ids[i : i + chunk]
        data = _get(
            WB_API,
            {
                "action": "wbgetentities",
                "ids": "|".join(batch),
                "props": "claims|labels|descriptions|sitelinks",
                "languages": "en",
                "sitefilter": "enwiki",
                "format": "json",
            },
        )
        out.update(data.get("entities", {}))
        time.sleep(1)
    return out


# --- claim accessors --------------------------------------------------------
def claims(entity, pid):
    return (entity.get("claims") or {}).get(pid, []) or []


def _mainsnak(stmt):
    return (stmt.get("mainsnak") or {}) if stmt else {}


def _dv(snak):
    return (snak.get("datavalue") or {}).get("value")


def first_qid(entity, pid):
    for st in claims(entity, pid):
        v = _dv(_mainsnak(st))
        if isinstance(v, dict) and v.get("id"):
            return v["id"]
    return None


def all_qids(entity, pid):
    out = []
    for st in claims(entity, pid):
        v = _dv(_mainsnak(st))
        if isinstance(v, dict) and v.get("id"):
            out.append(v["id"])
    return out


def first_string(entity, pid):
    for st in claims(entity, pid):
        v = _dv(_mainsnak(st))
        if isinstance(v, str):
            return v
    return None


def label(entity):
    return ((entity.get("labels") or {}).get("en") or {}).get("value")


def description(entity):
    return ((entity.get("descriptions") or {}).get("en") or {}).get("value")


def enwiki_title(entity):
    return ((entity.get("sitelinks") or {}).get("enwiki") or {}).get("title")


def sitelink_count(entity):
    return len(entity.get("sitelinks") or {})


def parse_time_year(timeval):
    """Wikidata time value -> signed int year (negative = BC), or None.
    timeval looks like {'time': '+0014-00-00T00:00:00Z', 'precision': 9}."""
    if not timeval:
        return None
    t = timeval.get("time") if isinstance(timeval, dict) else timeval
    if not t:
        return None
    sign = -1 if t.startswith("-") else 1
    body = t[1:] if t[0] in "+-" else t
    try:
        year = int(body.split("-", 1)[0])
    except (ValueError, IndexError):
        return None
    return sign * year


def year_of(entity, pid):
    """Year (signed int) of the first time-valued claim for pid."""
    for st in claims(entity, pid):
        v = _dv(_mainsnak(st))
        if isinstance(v, dict) and v.get("time"):
            y = parse_time_year(v)
            if y is not None:
                return y
    return None


def years_of(entity, pid):
    """All signed years across time-valued claims for pid (e.g. several
    inception statements). First-seen order, deduplicated."""
    out = []
    for st in claims(entity, pid):
        v = _dv(_mainsnak(st))
        if isinstance(v, dict) and v.get("time"):
            y = parse_time_year(v)
            if y is not None and y not in out:
                out.append(y)
    return out


def image_url(entity, width=800):
    fn = first_string(entity, P_IMAGE)
    if not fn:
        return None
    return COMMONS_FILEPATH + urllib.parse.quote(fn.replace(" ", "_")) + f"?width={width}"


def is_human(entity):
    return Q_HUMAN in all_qids(entity, P_INSTANCE_OF)


def types(entity):
    """instance-of + subclass-of QIDs (first-seen order), for classifying an
    innovation's domain."""
    return list(dict.fromkeys(all_qids(entity, P_INSTANCE_OF) + all_qids(entity, P_SUBCLASS_OF)))


# --- SPARQL (cloned from map.ofww1.org, kept in sync) -----------------------
_TIMEOUT_BODY_MARKERS = (
    "TimeoutException",
    "QueryTimeoutException",
    "java.util.concurrent.ExecutionException",
)


def query(sparql, attempts=3, http_timeout=180):
    last = None
    for i in range(attempts):
        try:
            r = requests.get(
                SPARQL_ENDPOINT,
                params={"query": sparql, "format": "json"},
                headers={"User-Agent": UA, "Accept": "application/sparql-results+json"},
                timeout=http_timeout,
            )
            if r.status_code in (429, 502, 503, 504):
                last = f"HTTP {r.status_code}"
                time.sleep(30 + 20 * i)
                continue
            if r.status_code == 500 and any(m in (r.text or "") for m in _TIMEOUT_BODY_MARKERS):
                raise WdqsTimeout("WDQS server-side timeout")
            r.raise_for_status()
            return r.json()
        except WdqsTimeout:
            raise
        except requests.RequestException as e:
            last = repr(e)
            time.sleep(15 + 15 * i)
    raise RuntimeError(f"WDQS failed: {last}")


def rows(result):
    """Flatten a WDQS json result into a list of {var: value} dicts (values are
    the raw 'value' strings; QIDs are returned bare, e.g. 'Q42')."""
    out = []
    for b in (result.get("results") or {}).get("bindings", []):
        row = {}
        for k, cell in b.items():
            v = cell.get("value", "")
            if cell.get("type") == "uri" and "/entity/Q" in v:
                v = v.rsplit("/", 1)[-1]
            row[k] = v
        out.append(row)
    return out
