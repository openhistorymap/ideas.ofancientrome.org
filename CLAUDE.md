# ideas.ofancientrome.org

A timeline of the **inventions, ideas and institutions of Rome** — concrete and
the aqueduct, Roman law and the Julian calendar, the codex and the arch — and of
the **great minds** who devised them, from the Kingdom through the Republic to
the fall of the Western Empire in **AD 476**. Built on Wikidata + Wikipedia, and
able to let you **speak with an avatar** of the thinkers whose lives are recorded
fully enough to ground one.

Sibling, in machinery and in stone, to [`rulers.ofancientrome.org`](https://github.com/openhistorymap/rulers.ofancientrome.org):
same *spine → enrich → static-data → GitHub-Pages* shape, same lapidary aesthetic.
But where rulers has one kind of node (a ruler), this site has **two**:

- **innovations** — the inventions, ideas, works and institutions. Carved relief
  plaques, grouped by **domain**.
- **minds** — the philosophers, engineers, jurists, physicians and poets behind
  them. Busts in arched niches, grouped by **period**. Only the minds speak — an
  invention does not have a voice; its maker does.

The two are one graph: an idea's panel links to whoever devised it; a mind's
panel lists what they made, and (where recorded fully enough) opens a chat.

## Scope (decided up front)

- **Two registers, one timeline.** Inventions & ideas + the minds, both hung on
  one Kingdom → Republic → Empire frieze (753 BC → AD 476).
- **The spine is *discovered*, not hand-curated** (this is the key difference
  from rulers). `harvester/discover.py` runs Wikidata SPARQL to find the nodes.
  The one editorial layer is a curated set of technology **anchors** (canonical
  Roman inventions given as Wikipedia titles) merged into the innovations query,
  because Wikidata's `country of origin` (P495) is rich on works and ideas but
  thin on engineering.
- **Ends at 476.** The roster hands off to the (notional) sibling
  **`ideas.ofthepast.org`** — same system, carried forward. The handoff is data
  (`manifest.handoff`), rendered as the porphyry slab at the end of the wall.
- **Avatar chat is served by the shared API, for minds only.** `web/chat.js`
  POSTs to `chat.people.ofthepast.org` (repo `openfantasymap/avatars`) with site
  key **`rome-ideas`**. It grounds the persona on this site's published per-mind
  JSON and answers via an OpenAI-compatible model. If the backend is unreachable
  the avatar stays in character with a holding reply. It must never fabricate
  history.

## Layout

```
harvester/        Python pipeline (no map deps).
  discover.py     THE SPINE BUILDER. SPARQL: minds (humans, Roman citizenship,
                  thinker/maker occupations, ranked by sitelinks) + innovations
                  (P495 = Roman polity, notability-floored, English-article-only)
                  + curated TECH_ANCHORS. Writes harvester/data/seed.json.
                  Run: python -m harvester.discover
  wikidata.py     wbgetentities + WDQS SPARQL client (+ claim helpers)
  wikipedia.py    MediaWiki API: title->QID resolve, lead extracts + images
  sources/
    base.py       the Enricher contract (a node has kind in {innovation, mind})
    seed.py       loads the discovered spine (not an enricher)
    wikidata_enrich.py   facts, branching on kind (inception/inventor/types for
                         innovations; birth/death/occupation/field/works for minds)
    wikipedia_enrich.py  lead extract + image; chat_ready set for minds only
    link_enrich.py       cross-link minds <-> innovations (P61 + P800), classify
                         each innovation's domain, derive each node's period
  harvest.py      orchestrator -> data/
web/              static frontend (no build step, relative paths only)
  index.html  style.css  app.js  chat.js
data/             GENERATED, machine-owned. Committed; published by Deploy.
  innovations.json / minds.json        compact indexes for the two registers
  innovations/<id>.json / minds/<id>.json   full per-node detail
  manifest.json                        totals, domains, fields, bounds, handoff
.github/workflows/  harvest.yml (discover+enrich) + deploy.yml (Pages)
CNAME             ideas.ofancientrome.org
```

## The harvester

Spine-then-enrich, like rulers — but the spine is built by a SPARQL sweep, not a
vendored roster. The orchestrator loads `seed.json` and runs each **Enricher** in
`sources.REGISTRY` over the shared node list, in isolation: a failing enricher is
marked `stale` in the manifest and the spine + other enrichers survive.

- **Discovery** (`discover.py`) is the analog of rulers' `build_seed.py`: a
  one-off that produces the vendored `seed.json`. The Harvest workflow runs it
  first; re-run it only when you want to refresh *which* nodes exist. Each node
  is `{ id, kind, qid, name, sitelinks, source, domain? }`.
- **Enrichment** keys on the QID discovery already resolved — `wikidata.entities`
  pulls facts, `wikipedia.extracts` pulls prose, `link_enrich` derives the graph.
- **Run it**: `python -m harvester.discover && python -m harvester` (≈ 90 s total,
  ~25 batched API calls). Disable an enricher with `IDEAS_DISABLE=wikipedia`.
  Tune discovery breadth with `IDEAS_MIND_LIMIT` / `IDEAS_INNOV_LIMIT` /
  `IDEAS_INNOV_MIN_SITELINKS`.

Editing what gets discovered = edit the occupation set, the polity list, the
notability floor, or the `TECH_ANCHORS` in `discover.py`, then re-discover and
re-harvest. The classifier (domain buckets, occupation→field map) lives in
`link_enrich.py` — best-effort and keyword-assisted; tune the maps there.

## Frontend

Plain HTML/CSS/JS, **no build step**, **relative paths only** (custom domain +
any `/staging/` subpath both work). Loads `data/manifest.json` +
`data/innovations.json` + `data/minds.json`, lazy-loads `data/<kind>/<id>.json`
on card click. A segmented control switches **register** (Inventions & Ideas /
The Minds); both share the proportional timeline frieze. Theme persists in
localStorage. Design is **lapidary epigraphic** — see `.impeccable.md`. Deep
links are `#minds/<id>` and `#innovations/<id>`.

The avatar (`chat.js`, minds only) greets in-character and shows a live "how this
avatar is grounded" preview built from the harvested facts; sending a message
POSTs to the shared avatars API, which rebuilds the same grounding from this
site's published JSON. If the backend is unreachable the reply is a self-aware
holding message — never invented history.

## Deploy

**GitHub Pages**, custom domain via `CNAME`, repo `openhistorymap/ideas.ofancientrome.org`.
Two independent manual workflows (same discipline as the siblings):

- **Harvest** — *discover* the spine, *enrich* it, commit `data/` +
  `harvester/data/seed.json` to `main`. Does *not* publish.
- **Deploy** — stage `web/` + `data/` + `CNAME` → Pages (`actions/deploy-pages`).
  Does *not* harvest. Pages source = "GitHub Actions".

Typical: *frontend change → push → Deploy*; *data refresh → Harvest → eyeball the
manifest → Deploy*.

## House rules

- `data/` is machine-owned harvester output — never hand-edit it. `seed.json` is
  machine-owned too (discover.py output), but it IS committed (the vendored spine).
- No hard-coded credentials. This repo holds no chat key — the model key lives
  only in the shared avatars service (`openfantasymap/avatars`).
- No tests. Don't claim a change is "tested" because nothing broke at import.
  (A jsdom smoke test of the frontend is easy to stand up — see git history.)
- Images/biographies are hot-linked from Wikimedia/Wikipedia; keep the credit
  line in the detail panel and footer.
- Discovery is noisy by nature: P495 sweeps in museum artifacts and foods. The
  query filters them (English-article-required + a sitelink floor + a type
  blacklist) and the orchestrator drops unrenderable tail entries. If you loosen
  the floor, eyeball `data/innovations.json` for junk afterward.
- Host runtime is old — run one-off tooling under Docker if the host Python
  chokes (`docker run --rm -v "$PWD":/w -w /w python:3-slim …`).
