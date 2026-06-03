"""Wikipedia enricher.

Pulls the lead-section plain-text extract, a one-line description, the lead
image, and the canonical article URL for every node, keyed on the en.wikipedia
title the Wikidata stage resolved (`wp`). For an innovation the extract is the
explanatory blurb shown in the detail panel; for a mind it is the biography
that both fills the panel and grounds the avatar.

`chat_ready` is set only for **minds**: an innovation does not speak — its
maker does. A mind with a substantial lead section can host a grounded persona;
a one-line stub cannot.
"""

from .. import wikipedia as wp
from .base import Enricher

CHAT_MIN_EXTRACT = 600   # chars of lead extract needed to ground an avatar


def run(nodes, ctx):
    titles = [n["wp"] for n in nodes if n.get("wp")]
    data = wp.extracts(titles)
    filled = 0
    for n in nodes:
        d = data.get(n.get("wp"))
        if not d or not (d.get("extract") or d.get("url")):
            n["sources"]["wikipedia"] = "no-match"
            n["chat_ready"] = False
            continue
        n["extract"] = (d.get("extract") or "").strip() or None
        n["wp_description"] = d.get("description")
        n["wikipedia_url"] = d.get("url")
        # Prefer Wikipedia's lead image only if Wikidata gave us none.
        n["image_lead"] = d.get("original") or d.get("thumbnail")
        if not n.get("image"):
            n["image"] = n["image_lead"]
        n["thumbnail"] = d.get("thumbnail") or n.get("image")
        n["chat_ready"] = bool(
            n["kind"] == "mind" and n["extract"] and len(n["extract"]) >= CHAT_MIN_EXTRACT
        )
        if n["extract"]:
            filled += 1
        n["sources"]["wikipedia"] = "ok"
    return {
        "status": "ok",
        "extracts": filled,
        "total": len(nodes),
        "chat_ready": sum(1 for n in nodes if n.get("chat_ready")),
        "no_match": [n["id"] for n in nodes if n["sources"].get("wikipedia") == "no-match"],
    }


SOURCE = Enricher(name="wikipedia", title="Wikipedia · biography / blurb + lead image", run=run)
